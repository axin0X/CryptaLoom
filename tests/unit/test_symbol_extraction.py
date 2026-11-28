"""V1.3 symbol extraction and direct call resolution boundaries."""

from __future__ import annotations

import pickle
import textwrap
from pathlib import Path

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.detection.call_resolver import resolve_calls
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.detection.project_index import build_symbol_index
from cryptaloom.detection.symbol_extractors import extract_c, extract_java, extract_python
from cryptaloom.detection.symbols import ResolutionStatus
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_builtin_registry


def _python(source: str, path: str = "pkg/main.py"):
    return extract_python(textwrap.dedent(source), path)


def _resolve(*files):
    index = build_symbol_index(list(files))
    return index, resolve_calls(index)


def test_python_symbols_are_deterministic_and_distinguish_duplicates() -> None:
    source = """
        def work(value):
            return value

        def work(value):
            return value
    """
    first = _python(source)
    second = _python(source)
    assert first == second
    assert len(first.symbols) == 2
    assert len({symbol.symbol_key for symbol in first.symbols}) == 2
    assert [symbol.qualified_name for symbol in first.symbols] == [
        "pkg.main.work",
        "pkg.main.work",
    ]


def test_python_nested_function_keeps_parent_and_owner() -> None:
    source = """
        class Hasher:
            def run(self):
                def inner():
                    pass
                inner()
    """
    parsed = _python(source)
    run, inner = parsed.symbols
    assert run.qualified_name == "pkg.main.Hasher.run"
    assert run.owner_name == "Hasher"
    assert run.parameters == ()
    assert inner.parent_symbol_key == run.symbol_key
    assert inner.owner_name is None


def test_python_call_sites_record_module_and_function_callers() -> None:
    source = """
        def one():
            two()

        def two():
            pass

        one()
    """
    parsed = _python(source)
    one = next(symbol for symbol in parsed.symbols if symbol.name == "one")
    two = next(symbol for symbol in parsed.symbols if symbol.name == "two")
    calls = sorted(parsed.calls, key=lambda call: call.line_start)
    assert calls[0].caller_symbol_key == one.symbol_key
    assert calls[0].callee_expression == "two"
    assert calls[1].caller_symbol_key is None
    _index, resolution = _resolve(parsed)
    call = next(item for item in resolution.callsites if item.callee_expression == "two")
    assert call.target_symbol_key == two.symbol_key
    assert call.resolution_status is ResolutionStatus.RESOLVED


def test_python_cross_file_import_resolves_and_aliases_are_honoured() -> None:
    main = _python(
        """
        from pkg.tools import digest as make_digest

        def hash_it(data):
            return make_digest(data)
        """,
        "pkg/main.py",
    )
    tools = _python(
        """
        def digest(data):
            return data
        """,
        "pkg/tools.py",
    )
    index, resolution = _resolve(main, tools)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).qualified_name == "pkg.tools.digest"


def test_python_method_call_resolves_against_same_class() -> None:
    parsed = _python(
        """
        class Hasher:
            def run(self, value):
                return self.digest(value)

            def digest(self, value):
                return value
        """
    )
    index, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).qualified_name == "pkg.main.Hasher.digest"


def test_java_method_and_constructor_symbols() -> None:
    parsed = extract_java(
        textwrap.dedent(
            """
            package com.example;

            public class Util {
                private Util() {}

                public static byte[] encrypt(byte[] value, String algorithm) {
                    return value;
                }

                public byte[] run(byte[] value) {
                    return encrypt(value, "AES");
                }
            }
            """
        ),
        "src/com/example/Util.java",
    )
    names = {(symbol.name, symbol.symbol_kind.value) for symbol in parsed.symbols}
    assert ("Util", "constructor") in names
    assert ("encrypt", "static_method") in names
    assert ("run", "method") in names
    index, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).name == "encrypt"


def test_c_same_translation_unit_resolves() -> None:
    parsed = extract_c(
        textwrap.dedent(
            """
            static int helper(int value) { return value; }
            int public_api(int value) { return helper(value); }
            """
        ),
        "src/a.c",
        SourceLanguage.C,
    )
    index, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).name == "helper"
    assert call.resolution_reason == "same_translation_unit"


def test_c_cross_translation_unit_is_unresolved_even_with_a_match() -> None:
    caller = extract_c(
        "int public_api(int value) { return helper(value); }\n",
        "src/a.c",
        SourceLanguage.C,
    )
    callee = extract_c(
        "int helper(int value) { return value; }\n",
        "src/b.c",
        SourceLanguage.C,
    )
    _, resolution = _resolve(caller, callee)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.UNRESOLVED
    assert call.resolution_reason == "cross_translation_unit_not_supported"
    assert call.target_symbol_key is None
    assert resolution.edges == set()


def test_cpp_cross_file_lookalike_stays_unresolved() -> None:
    header = extract_c(
        "namespace acme { int helper(int value); }\n",
        "include/helper.hpp",
        SourceLanguage.CPP,
    )
    source = extract_c(
        "int caller(int value) { return helper(value); }\n",
        "src/main.cpp",
        SourceLanguage.CPP,
    )
    _, resolution = _resolve(header, source)
    assert resolution.callsites[0].resolution_status is ResolutionStatus.UNRESOLVED
    assert resolution.callsites[0].resolution_reason == "cross_translation_unit_not_supported"


def test_symbols_survive_pickle_for_worker_boundary() -> None:
    parsed = _python("def work(value):\n    return value\n")
    restored = pickle.loads(pickle.dumps(parsed))  # noqa: S301 - round-trip of local data
    assert restored == parsed


def test_python_recursive_call_is_preserved() -> None:
    parsed = _python(
        """
        def walk(value):
            if value:
                walk(value - 1)
        """
    )
    index, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    caller = index.get(call.caller_symbol_key)
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert call.target_symbol_key == caller.symbol_key
    assert resolution.edges == {(caller.symbol_key, caller.symbol_key)}


def test_python_dynamic_getattr_stays_unresolved() -> None:
    parsed = _python(
        """
        def run(obj):
            return getattr(obj, "digest")(b"x")
        """
    )
    _, resolution = _resolve(parsed)
    call = next(item for item in resolution.callsites if "getattr" in item.callee_expression)
    assert call.resolution_status is ResolutionStatus.UNRESOLVED
    assert call.target_symbol_key is None


def test_java_imported_static_method_resolves() -> None:
    util = extract_java(
        textwrap.dedent(
            """
            package com.example;
            public class Util {
                public static byte[] encrypt(byte[] value) { return value; }
            }
            """
        ),
        "src/com/example/Util.java",
    )
    caller = extract_java(
        textwrap.dedent(
            """
            package com.example;
            public class Main {
                public byte[] run(byte[] value) {
                    return Util.encrypt(value);
                }
            }
            """
        ),
        "src/com/example/Main.java",
    )
    index, resolution = _resolve(util, caller)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).qualified_name.endswith("Util.encrypt")


def test_java_constructor_call_resolves_to_constructor() -> None:
    parsed = extract_java(
        textwrap.dedent(
            """
            package com.example;
            public class Util {
                public Util(byte[] value) {}
                public Util create(byte[] value) { return new Util(value); }
            }
            """
        ),
        "src/com/example/Util.java",
    )
    index, resolution = _resolve(parsed)
    call = next(item for item in resolution.callsites if item.callee_expression.startswith("new "))
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).symbol_kind.value == "constructor"


def test_cpp_namespace_qualified_call_resolves_within_same_file() -> None:
    parsed = extract_c(
        textwrap.dedent(
            """
            namespace acme {
            int helper(int value) { return value; }
            int caller(int value) { return acme::helper(value); }
            }
            """
        ),
        "src/main.cpp",
        SourceLanguage.CPP,
    )
    index, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert index.get(call.target_symbol_key).qualified_name == "acme.helper"


def test_c_function_pointer_parameter_stays_unresolved() -> None:
    parsed = extract_c(
        "int apply(int (*fn)(int), int value) { return fn(value); }\n",
        "src/a.c",
        SourceLanguage.C,
    )
    _, resolution = _resolve(parsed)
    call = resolution.callsites[0]
    assert call.resolution_status is ResolutionStatus.UNRESOLVED
    assert call.resolution_reason == "function_pointer_or_macro"


def test_engine_links_symbols_in_serial_and_parallel_modes(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "tools.py").write_text(
        "def digest(data):\n    return data\n", encoding="utf-8"
    )
    (tmp_path / "pkg" / "app.py").write_text(
        "from pkg.tools import digest\n\ndef run(data):\n    return digest(data)\n",
        encoding="utf-8",
    )
    (tmp_path / "pkg" / "other.py").write_text(
        "def unused(value):\n    return value\n", encoding="utf-8"
    )
    entries = [
        ScanEntry(path=path, entry_type="source", language="python", size_bytes=10)
        for path in ("pkg/tools.py", "pkg/app.py", "pkg/other.py", "pkg/__init__.py")
    ]

    registry = build_builtin_registry()
    serial = DetectionEngine(registry, version="test").run(
        tmp_path, entries, scan_id="serial", workers=1
    )
    parallel = DetectionEngine(registry, version="test").run(
        tmp_path, entries, scan_id="parallel", workers=2
    )

    assert serial.symbols_total == parallel.symbols_total == 3
    assert serial.call_sites_total == parallel.call_sites_total == 1
    assert serial.call_sites_resolved == parallel.call_sites_resolved == 1
    assert serial.call_graph_edges == parallel.call_graph_edges == 1
    assert serial.symbols_python == parallel.symbols_python == 3
    assert serial.calls_python_resolved == parallel.calls_python_resolved == 1
    serial_call = serial.callsites[0]
    parallel_call = parallel.callsites[0]
    assert serial_call.target_symbol_key == parallel_call.target_symbol_key
    assert serial_call.resolution_status is ResolutionStatus.RESOLVED
