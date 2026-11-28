"""Conservative project-level call resolution.

A call is ``resolved`` only when module, class/namespace and argument shape
leave exactly one project declaration. Everything else is recorded as
ambiguous, unresolved or external; in particular a bare name match never links
two files for C/C++.
"""

from __future__ import annotations

import builtins
import re
from dataclasses import replace

from cryptaloom.core.enums import ArgumentKind, SourceLanguage
from cryptaloom.detection.clang_index import ClangCrossTUIndex
from cryptaloom.detection.symbols import (
    CallSiteRecord,
    FileSymbols,
    ResolutionStatus,
    SymbolIndex,
    SymbolRecord,
)

__all__ = ["CallResolution", "resolve_calls"]

_MAX_CANDIDATES = 8
_DYNAMIC_MARKERS = re.compile(r"[()\[\]{}]")


class CallResolution:
    def __init__(self, callsites: list[CallSiteRecord]) -> None:
        self.callsites = callsites
        self.resolved = sum(
            1 for call in callsites if call.resolution_status is ResolutionStatus.RESOLVED
        )
        self.ambiguous = sum(
            1 for call in callsites if call.resolution_status is ResolutionStatus.AMBIGUOUS
        )
        self.unresolved = sum(
            1 for call in callsites if call.resolution_status is ResolutionStatus.UNRESOLVED
        )
        self.external = sum(
            1 for call in callsites if call.resolution_status is ResolutionStatus.EXTERNAL
        )
        self.edges = {
            (call.caller_symbol_key, call.target_symbol_key)
            for call in callsites
            if call.resolution_status is ResolutionStatus.RESOLVED
            and call.caller_symbol_key is not None
            and call.target_symbol_key is not None
        }


def _bounded(candidates: list[SymbolRecord]) -> list[SymbolRecord]:
    unique = {candidate.symbol_key: candidate for candidate in candidates}
    return [unique[key] for key in sorted(unique)][:_MAX_CANDIDATES]


def _with(
    call: CallSiteRecord,
    status: ResolutionStatus,
    *,
    target: str | None = None,
    candidates: list[SymbolRecord] | None = None,
    reason: str,
) -> CallSiteRecord:
    return replace(
        call,
        resolution_status=status,
        target_symbol_key=target,
        candidate_symbol_keys=tuple(candidate.symbol_key for candidate in candidates or []),
        resolution_reason=reason,
    )


def _call_argument_count(call: CallSiteRecord) -> int:
    return sum(1 for argument in call.arguments if argument.kind is not ArgumentKind.OMITTED)


def _arg_count_compatible(call: CallSiteRecord, symbol: SymbolRecord) -> bool:
    supplied = _call_argument_count(call)
    variadic = any(parameter.kind in {"varargs", "kwargs"} for parameter in symbol.parameters)
    total = sum(1 for parameter in symbol.parameters if parameter.kind not in {"varargs", "kwargs"})
    required = sum(
        1
        for parameter in symbol.parameters
        if parameter.kind not in {"varargs", "kwargs"} and parameter.default_kind is None
    )
    maximum = total if not variadic else 10**6
    return required <= supplied <= maximum


def _pick(
    call: CallSiteRecord, candidates: list[SymbolRecord]
) -> tuple[SymbolRecord | None, list[SymbolRecord]]:
    bounded = _bounded(candidates)
    compatible = [candidate for candidate in bounded if _arg_count_compatible(call, candidate)]
    if len(compatible) == 1:
        return compatible[0], compatible
    if len(compatible) > 1:
        return None, compatible
    if len(bounded) == 1:
        return bounded[0], bounded
    return None, bounded


class _PythonScope:
    def __init__(self, index: SymbolIndex, file: FileSymbols) -> None:
        self.index = index
        self.file = file
        self.module = file.module_name
        self.imports = file.imports

    def resolve_relative(self, record_module: str, level: int) -> str:
        if level <= 0:
            return record_module
        package_parts = self.file.package.split(".") if self.file.package else []
        keep = max(0, len(package_parts) - (level - 1))
        base = package_parts[:keep]
        if record_module:
            base.extend(record_module.split("."))
        return ".".join(base)

    def imported_modules(self) -> dict[str, str]:
        """Local binding to the project module it names."""
        mapping: dict[str, str] = {}
        for record in self.imports:
            full = self.resolve_relative(record.module, record.level)
            if record.name is None and record.alias:
                mapping[record.alias] = full
            elif record.name:
                local = record.alias or record.name
                mapping[local] = f"{full}.{record.name}" if full else record.name
        return mapping

    def imported_symbols(self) -> dict[str, list[tuple[str, str]]]:
        mapping: dict[str, list[tuple[str, str]]] = {}
        for record in self.imports:
            if not record.name or record.wildcard or record.static:
                continue
            full = self.resolve_relative(record.module, record.level)
            local = record.alias or record.name
            mapping.setdefault(local, []).append((full, record.name))
        return mapping

    def star_modules(self) -> list[str]:
        return [
            self.resolve_relative(record.module, record.level)
            for record in self.imports
            if record.wildcard
        ]

    def all_imported_modules(self) -> set[str]:
        modules = set()
        for record in self.imports:
            full = self.resolve_relative(record.module, record.level)
            modules.add(full)
            if record.name:
                modules.add(f"{full}.{record.name}" if full else record.name)
        return modules

    def top_level(self, module: str, name: str) -> list[SymbolRecord]:
        qualified = f"{module}.{name}" if module else name
        return [
            symbol
            for symbol in self.index.qualified(SourceLanguage.PYTHON, qualified)
            if symbol.parent_symbol_key is None
        ]

    def class_qualified(self, simple: str, module: str) -> list[str]:
        prefix = f"{module}.{simple}" if module else simple
        found: set[str] = set()
        for (language, owner, _name), methods in self.index.by_owner.items():
            if language is not SourceLanguage.PYTHON or owner != simple:
                continue
            for symbol in methods:
                if symbol.qualified_name.rsplit(".", 1)[0] == prefix:
                    found.add(prefix)
        return sorted(found)

    def methods_of_class(self, class_qualified: str, name: str) -> list[SymbolRecord]:
        simple = class_qualified.rsplit(".", 1)[-1]
        return [
            method
            for method in self.index.methods(SourceLanguage.PYTHON, simple, name)
            if method.qualified_name.rsplit(".", 1)[0] == class_qualified
        ]

    def imported_class(self, simple: str) -> list[str]:
        modules: list[str] = []
        for module, name in self.imported_symbols().get(simple, ()):
            candidate = f"{module}.{name}" if module else name
            if self.index.by_qualified.get((SourceLanguage.PYTHON, candidate)):
                modules.append(candidate)
            if self._class_exists(candidate):
                modules.append(candidate)
        return _dedupe(modules)

    def _class_exists(self, qualified: str) -> bool:
        if self.index.by_qualified.get((SourceLanguage.PYTHON, qualified)):
            return True
        return any(
            symbol.qualified_name.startswith(f"{qualified}.")
            for symbol in self.index.by_name.get(
                (SourceLanguage.PYTHON, qualified.rsplit(".", 1)[-1]), ()
            )
        )


def _dedupe(values: list[str]) -> list[str]:
    return sorted(dict.fromkeys(values))


def _resolve_python(index: SymbolIndex, file: FileSymbols, call: CallSiteRecord) -> CallSiteRecord:
    expression = call.callee_expression
    if _DYNAMIC_MARKERS.search(expression):
        return _with(call, ResolutionStatus.UNRESOLVED, reason="dynamic_receiver")
    scope = _PythonScope(index, file)
    parts = [part for part in expression.split(".") if part]
    if not parts:
        return _with(call, ResolutionStatus.UNRESOLVED, reason="empty_callee")
    caller = index.get(call.caller_symbol_key) if call.caller_symbol_key else None

    imported = scope.imported_symbols()
    imported_modules = scope.imported_modules()
    all_modules = scope.all_imported_modules()

    # self.method()
    if len(parts) == 2 and parts[0] == "self" and caller and caller.owner_name:
        candidates = scope.methods_of_class(caller.qualified_name.rsplit(".", 1)[0], parts[1])
        return _python_pick(call, candidates, "self_method")

    # module alias or imported module prefix.
    module_candidates: list[str] = []
    rest: list[str] = []
    external_module = False
    if len(parts) > 1:
        if parts[0] in imported_modules:
            module_candidates = [imported_modules[parts[0]]]
            rest = parts[1:]
        else:
            for size in range(len(parts) - 1, 0, -1):
                prefix = ".".join(parts[:size])
                if prefix in all_modules and prefix in index.modules:
                    module_candidates = [prefix]
                    rest = parts[size:]
                    break
    if module_candidates:
        project_modules = [module for module in module_candidates if module in index.modules]
        if not project_modules:
            external_module = True
        module_symbols: list[SymbolRecord] = []
        for module in sorted(set(project_modules)):
            if len(rest) == 1:
                module_symbols.extend(scope.top_level(module, rest[0]))
                symbol_qual = f"{module}.{rest[0]}"
                module_symbols.extend(
                    symbol
                    for symbol in index.by_qualified.get((SourceLanguage.PYTHON, symbol_qual), ())
                    if symbol.parent_symbol_key is None
                )
            elif len(rest) >= 2:
                qualified = f"{module}.{'.'.join(rest)}"
                module_symbols.extend(
                    index.by_qualified.get((SourceLanguage.PYTHON, qualified), ())
                )
                owner_qualified = f"{module}.{'.'.join(rest[:-1])}"
                module_symbols.extend(scope.methods_of_class(owner_qualified, rest[-1]))
        if module_symbols:
            return _python_pick(call, module_symbols, "imported_module")

    # Class.method() or local receiver type.
    class_candidates: list[str] = []
    if len(parts) >= 2:
        first = parts[0]
        same_class = scope.class_qualified(first, scope.module)
        class_candidates.extend(same_class)
        class_candidates.extend(scope.imported_class(first))
        if call.receiver_type_hint and len(parts) == 2:
            receiver = call.receiver_type_hint
            class_candidates.extend(scope.class_qualified(receiver, scope.module))
            class_candidates.extend(scope.imported_class(receiver))
        class_candidates = _dedupe(class_candidates)
        methods: list[SymbolRecord] = []
        for owner in class_candidates:
            methods.extend(scope.methods_of_class(owner, parts[-1]))
        if methods:
            return _python_pick(call, methods, "class_method")
        if class_candidates:
            # A known project class with no such method is unresolved, not external.
            return _with(call, ResolutionStatus.UNRESOLVED, reason="no_such_method")
        if external_module:
            return _with(call, ResolutionStatus.EXTERNAL, reason="external_import")

    # Bare name.
    if len(parts) == 1:
        name = parts[0]
        external_module = True
        bare_candidates: list[SymbolRecord] = scope.top_level(scope.module, name)
        for module, imported_name in imported.get(name, ()):
            qualified = f"{module}.{imported_name}" if module else imported_name
            bare_candidates.extend(
                symbol
                for symbol in index.by_qualified.get((SourceLanguage.PYTHON, qualified), ())
                if symbol.parent_symbol_key is None
            )
            bare_candidates.extend(scope.top_level(module, imported_name))
        for module in scope.star_modules():
            bare_candidates.extend(scope.top_level(module, name))
        if not bare_candidates:
            if hasattr(builtins, name):
                return _with(call, ResolutionStatus.EXTERNAL, reason="python_builtin")
            if any(name == alias for alias in imported):
                return _with(call, ResolutionStatus.EXTERNAL, reason="external_import")
            return _with(call, ResolutionStatus.UNRESOLVED, reason="no_project_symbol")
        return _python_pick(call, bare_candidates, "module_function")

    return _with(call, ResolutionStatus.UNRESOLVED, reason="dynamic_receiver")


def _python_pick(
    call: CallSiteRecord, candidates: list[SymbolRecord], reason: str
) -> CallSiteRecord:
    target, considered = _pick(call, candidates)
    if target is not None:
        return _with(
            call,
            ResolutionStatus.RESOLVED,
            target=target.symbol_key,
            candidates=considered,
            reason=reason,
        )
    if considered:
        return _with(
            call,
            ResolutionStatus.AMBIGUOUS,
            candidates=considered,
            reason="multiple_candidates",
        )
    return _with(call, ResolutionStatus.UNRESOLVED, reason=reason)


# --------------------------------------------------------------------------- #
# Java
# --------------------------------------------------------------------------- #


class _JavaScope:
    def __init__(self, index: SymbolIndex, file: FileSymbols) -> None:
        self.index = index
        self.file = file
        self.package = file.package
        self.by_alias = {
            (record.alias or record.module.rsplit(".", 1)[-1]): record for record in file.imports
        }
        self.wildcard = {
            record.module for record in file.imports if record.wildcard and not record.static
        }
        self.static = {
            (record.name or ""): record for record in file.imports if record.static and record.name
        }

    def class_exists(self, qualified: str) -> bool:
        return any(
            symbol.qualified_name.startswith(f"{qualified}.")
            for symbol in self.index.by_file.get(self.file.path, ())
        ) or any(
            symbol.qualified_name.startswith(f"{qualified}.")
            for symbols in self.index.by_file.values()
            for symbol in symbols
        )

    def class_for(self, simple: str, owner: str | None = None) -> tuple[str | None, bool]:
        """Return (qualified class, is_external_import)."""
        record = self.by_alias.get(simple)
        if record is not None and not record.wildcard:
            if self.class_exists(record.module):
                return record.module, False
            return record.module, True
        if self.package:
            same = f"{self.package}.{simple}"
            if self.class_exists(same):
                return same, False
        for package in sorted(self.wildcard):
            candidate = f"{package}.{simple}"
            if self.class_exists(candidate):
                return candidate, False
        if owner and owner == simple:
            caller = next(
                (
                    symbol
                    for symbol in self.index.by_file.get(self.file.path, ())
                    if symbol.owner_name == simple
                ),
                None,
            )
            if caller is not None:
                return caller.qualified_name.rsplit(".", 1)[0], False
        matches = {
            symbol.qualified_name.rsplit(".", 1)[0]
            for symbols in self.index.by_file.values()
            for symbol in symbols
            if symbol.owner_name == simple
        }
        if len(matches) == 1:
            return next(iter(matches)), False
        return None, False

    def methods(self, class_qualified: str, name: str, call: CallSiteRecord) -> list[SymbolRecord]:
        return [
            symbol
            for symbol in self.index.named(SourceLanguage.JAVA, name)
            if symbol.qualified_name.rsplit(".", 1)[0] == class_qualified
            and _arg_count_compatible(call, symbol)
        ]


def _resolve_java(index: SymbolIndex, file: FileSymbols, call: CallSiteRecord) -> CallSiteRecord:
    expression = call.callee_expression
    if _DYNAMIC_MARKERS.search(expression):
        return _with(call, ResolutionStatus.UNRESOLVED, reason="dynamic_receiver")
    scope = _JavaScope(index, file)
    caller = index.get(call.caller_symbol_key) if call.caller_symbol_key else None
    owner = caller.owner_name if caller else None
    caller_class = caller.qualified_name.rsplit(".", 1)[0] if caller and caller.name else None

    if expression.startswith("new "):
        simple = expression[4:].strip()
        new_class, external = scope.class_for(simple, owner)
        if external:
            return _with(call, ResolutionStatus.EXTERNAL, reason="external_class")
        if new_class:
            candidates = scope.methods(new_class, simple, call)
            if candidates:
                return _java_pick(call, candidates, "constructor")
        return _with(call, ResolutionStatus.UNRESOLVED, reason="no_constructor")

    parts = [part for part in expression.split(".") if part]
    name = parts[-1]
    if len(parts) == 1:
        if name in scope.static:
            record = scope.static[name]
            if scope.class_exists(record.module):
                return _java_pick(call, scope.methods(record.module, name, call), "static_import")
            return _with(call, ResolutionStatus.EXTERNAL, reason="external_static_import")
        if caller_class is None:
            return _with(call, ResolutionStatus.UNRESOLVED, reason="module_level_call")
        candidates = scope.methods(caller_class, name, call)
        if candidates:
            return _java_pick(call, candidates, "same_class")
        return _with(call, ResolutionStatus.UNRESOLVED, reason="no_such_method")

    receiver_simple = parts[-2]
    class_qualified: str | None = None
    external = False
    if (receiver_simple == "this" and caller_class) or (receiver_simple == owner and owner):
        class_qualified = caller_class
    else:
        if call.receiver_type_hint:
            receiver_simple = call.receiver_type_hint.rsplit(".", 1)[-1]
        class_qualified, external = scope.class_for(receiver_simple, owner)
    if external:
        return _with(call, ResolutionStatus.EXTERNAL, reason="external_class")
    if class_qualified:
        candidates = scope.methods(class_qualified, name, call)
        if candidates:
            return _java_pick(call, candidates, "receiver_method")
        return _with(call, ResolutionStatus.UNRESOLVED, reason="no_such_method")
    return _with(call, ResolutionStatus.UNRESOLVED, reason="unknown_receiver")


def _java_simple_type(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip().removesuffix("...")
    cleaned = re.sub(r"<.*>$", "", cleaned).strip()
    cleaned = cleaned.split(".")[-1]
    return cleaned or None


_JAVA_PRIMITIVE_GROUPS = {
    "byte": "byte",
    "short": "short",
    "char": "char",
    "int": "int",
    "long": "long",
    "float": "float",
    "double": "double",
    "boolean": "boolean",
    "Byte": "byte",
    "Short": "short",
    "Character": "char",
    "Integer": "int",
    "Long": "long",
    "Float": "float",
    "Double": "double",
    "Boolean": "boolean",
}

_JAVA_WIDENING = {
    "byte": {"short", "int", "long", "float", "double"},
    "short": {"int", "long", "float", "double"},
    "char": {"int", "long", "float", "double"},
    "int": {"long", "float", "double"},
    "long": {"float", "double"},
    "float": {"double"},
}


def _java_type_compatible(argument_type: str | None, parameter_type: str | None) -> bool:
    """Conservative Java assignability used only to narrow overloads.

    Unknown on either side is always compatible, so narrowing can only remove
    candidates whose declared types are provably incompatible. No subtype or
    ``Object`` supertype reasoning is performed.
    """
    if argument_type is None or parameter_type is None:
        return True
    arg = _java_simple_type(argument_type)
    param = _java_simple_type(parameter_type)
    if arg is None or param is None:
        return True
    if arg == param:
        return True
    arg_group = _JAVA_PRIMITIVE_GROUPS.get(arg)
    param_group = _JAVA_PRIMITIVE_GROUPS.get(param)
    if arg_group is not None and param_group is not None:
        return arg_group == param_group or param_group in _JAVA_WIDENING.get(arg_group, set())
    if arg_group is not None or param_group is not None:
        return False
    return False


def _java_type_narrow(call: CallSiteRecord, candidates: list[SymbolRecord]) -> SymbolRecord | None:
    compatible: list[SymbolRecord] = []
    for candidate in candidates:
        if len(call.arguments) > len(candidate.parameters):
            continue
        ok = True
        for argument in call.arguments:
            if argument.position >= len(candidate.parameters):
                ok = False
                break
            if not _java_type_compatible(
                argument.type_hint, candidate.parameters[argument.position].type_hint
            ):
                ok = False
                break
        if ok:
            compatible.append(candidate)
    return compatible[0] if len(compatible) == 1 else None


def _java_pick(call: CallSiteRecord, candidates: list[SymbolRecord], reason: str) -> CallSiteRecord:
    target, considered = _pick(call, candidates)
    if target is None and len(considered) > 1:
        target = _java_type_narrow(call, considered)
        if target is not None:
            return _with(
                call,
                ResolutionStatus.RESOLVED,
                target=target.symbol_key,
                candidates=considered,
                reason="type_narrowed",
            )
    if target is not None:
        return _with(
            call,
            ResolutionStatus.RESOLVED,
            target=target.symbol_key,
            candidates=considered,
            reason=reason,
        )
    if considered:
        return _with(
            call,
            ResolutionStatus.AMBIGUOUS,
            candidates=considered,
            reason="overload_ambiguous"
            if len({candidate.parameter_count for candidate in considered}) > 1
            else "multiple_candidates",
        )
    return _with(call, ResolutionStatus.UNRESOLVED, reason=reason)


# --------------------------------------------------------------------------- #
# C / C++
# --------------------------------------------------------------------------- #


def _c_short_name(expression: str) -> str:
    return expression.replace("::", ".").rsplit(".", 1)[-1]


def _resolve_c(
    index: SymbolIndex,
    file: FileSymbols,
    call: CallSiteRecord,
    clang_index: ClangCrossTUIndex | None = None,
) -> CallSiteRecord:
    expression = call.callee_expression
    if _DYNAMIC_MARKERS.search(expression):
        return _with(call, ResolutionStatus.UNRESOLVED, reason="function_pointer_or_macro")
    short = _c_short_name(expression)
    caller = index.get(call.caller_symbol_key) if call.caller_symbol_key else None
    if caller is not None and any(parameter.name == short for parameter in caller.parameters):
        return _with(call, ResolutionStatus.UNRESOLVED, reason="function_pointer_or_macro")
    target_name = expression.replace("::", ".").strip()
    same_file = [
        symbol
        for symbol in index.symbols_in(file.path)
        if symbol.has_body
        and (symbol.name == short or symbol.qualified_name.endswith(f".{target_name}"))
    ]
    declarations_same_file = [
        symbol
        for symbol in index.symbols_in(file.path)
        if not symbol.has_body
        and (symbol.name == short or symbol.qualified_name.endswith(f".{target_name}"))
    ]
    if call.receiver_type_hint:
        receiver = call.receiver_type_hint.rsplit(".", 1)[-1].replace("*", "").strip()
        same_file = [
            symbol
            for symbol in same_file
            if symbol.owner_name is None or receiver in symbol.qualified_name
        ]
    if same_file:
        target, considered = _pick(call, same_file)
        if target is not None:
            return _with(
                call,
                ResolutionStatus.RESOLVED,
                target=target.symbol_key,
                candidates=considered,
                reason="same_translation_unit",
            )
        return _with(
            call,
            ResolutionStatus.AMBIGUOUS,
            candidates=considered,
            reason="overload_ambiguous",
        )

    if declarations_same_file:
        clang_resolved = _clang_cross_tu(index, call, clang_index)
        if clang_resolved is not None:
            return clang_resolved
        return _with(
            call,
            ResolutionStatus.UNRESOLVED,
            reason="cross_translation_unit_not_supported",
        )
    elsewhere = [symbol for symbol in index.named(file.language, short) if symbol.path != file.path]
    if elsewhere:
        clang_resolved = _clang_cross_tu(index, call, clang_index)
        if clang_resolved is not None:
            return clang_resolved
        return _with(
            call,
            ResolutionStatus.UNRESOLVED,
            reason="cross_translation_unit_not_supported",
        )
    return _with(call, ResolutionStatus.EXTERNAL, reason="outside_project")


def _clang_cross_tu(
    index: SymbolIndex, call: CallSiteRecord, clang_index: ClangCrossTUIndex | None
) -> CallSiteRecord | None:
    """Resolve a cross-file C/C++ call through the optional clang backend.

    Only a clang-proven USR match counts; the definition is mapped back to the
    unique tree-sitter symbol at the proven location. Anything less stays
    unresolved so the conservative ``cross_translation_unit_not_supported``
    behaviour is preserved when no compilation database is available.
    """
    if clang_index is None:
        return None
    short = _c_short_name(call.callee_expression)
    definition = clang_index.resolve(call.path, call.line_start, short)
    if definition is None:
        return None
    matches = [
        symbol
        for symbol in index.symbols_in(definition.path)
        if symbol.has_body and symbol.name == definition.name
    ]
    if len(matches) > 1:
        matches = [symbol for symbol in matches if symbol.line_start == definition.line]
    if len(matches) != 1:
        return None
    target = matches[0]
    return _with(
        call,
        ResolutionStatus.RESOLVED,
        target=target.symbol_key,
        candidates=[target],
        reason="clang_cross_translation_unit",
    )


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def resolve_calls(
    index: SymbolIndex, clang_index: ClangCrossTUIndex | None = None
) -> CallResolution:
    resolved: list[CallSiteRecord] = []
    for file in sorted(index.files.values(), key=lambda item: item.path):
        for call in file.calls:
            if file.language is SourceLanguage.PYTHON:
                resolved.append(_resolve_python(index, file, call))
            elif file.language is SourceLanguage.JAVA:
                resolved.append(_resolve_java(index, file, call))
            elif file.language in {SourceLanguage.C, SourceLanguage.CPP}:
                resolved.append(_resolve_c(index, file, call, clang_index))
            else:
                resolved.append(
                    _with(call, ResolutionStatus.UNRESOLVED, reason="unsupported_language")
                )
    return CallResolution(resolved)
