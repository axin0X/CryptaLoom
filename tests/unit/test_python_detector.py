"""Python detector: call matching with import-alias resolution.

The tests are written as source snippets rather than fixture files so each
behaviour is visible next to its assertion. Whole-file behaviour lives in
``test_rule_coverage.py``; this file pins the mechanics.
"""

from __future__ import annotations

import textwrap

import pytest

from cryptaloom.core.enums import MatchKind, SourceLanguage
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.python_detector import _token_qualified_names, detect_python


def _rule(symbols: tuple[str, ...], rule_id: str = "crypto.api.demo.check") -> RuleDefinition:
    return RuleDefinition.model_validate(
        {
            "rule_id": rule_id,
            "rule_version": 1,
            "rule_type": "api_detection",
            "language": SourceLanguage.PYTHON,
            "symbols": list(symbols),
            "match_kind": MatchKind.QUALIFIED_CALL,
            "evidence_requirements": ["AST_CALL"],
            "limitations": ["demo only"],
            "references": [{"identifier": "DEMO-1", "title": "demo"}],
            "tests": {"positive": ["p"], "negative": ["n"], "boundary": ["b"]},
        }
    )


def _detect(source: str, *symbols: str):
    return detect_python(textwrap.dedent(source), [_rule(tuple(symbols))])


class TestCallMatching:
    def test_qualified_call_is_found(self) -> None:
        result = _detect("import hashlib\nhashlib.md5(b'x')\n", "hashlib.md5")
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]
        assert result.parse_ok

    def test_every_call_site_is_reported(self) -> None:
        result = _detect("import hashlib\nhashlib.md5(b'a')\nhashlib.md5(b'b')\n", "hashlib.md5")
        assert len(result.hits) == 2
        assert [hit.line_start for hit in result.hits] == [2, 3]

    def test_line_numbers_are_one_based(self) -> None:
        result = _detect("import hashlib\n\nhashlib.md5(b'x')\n", "hashlib.md5")
        assert result.hits[0].line_start == 3

    def test_import_alone_is_not_a_call(self) -> None:
        result = _detect("import hashlib\n", "hashlib.md5")
        assert result.hits == []

    def test_empty_file_parses_to_nothing(self) -> None:
        result = detect_python("", [_rule(("hashlib.md5",))])
        assert result.parse_ok
        assert result.hits == []


class TestFalsePositives:
    def test_comment_is_not_a_call(self) -> None:
        result = _detect("# hashlib.md5(b'x')\n", "hashlib.md5")
        assert result.hits == []

    def test_string_literal_is_not_a_call(self) -> None:
        result = _detect("TEXT = 'hashlib.md5(b\"x\")'\n", "hashlib.md5")
        assert result.hits == []

    def test_docstring_is_not_a_call(self) -> None:
        result = _detect('"""hashlib.md5 is dangerous."""\n', "hashlib.md5")
        assert result.hits == []

    def test_function_definition_is_not_a_call(self) -> None:
        result = _detect("import hashlib\n\ndef md5(data):\n    return data\n", "hashlib.md5")
        assert result.hits == []

    def test_shadowed_module_name_alone_is_not_a_call(self) -> None:
        source = """
            import hashlib

            def render():
                hashlib = object()
                return hashlib
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_getattr_lookup_is_not_a_static_call(self) -> None:
        result = _detect("import hashlib\ngetattr(hashlib, 'md5')(b'x')\n", "hashlib.md5")
        assert result.hits == []

    def test_substring_of_a_longer_name_does_not_match(self) -> None:
        result = _detect("import hashlib\nhashlib.md5_extra(b'x')\n", "hashlib.md5")
        assert result.hits == []


class TestImportAliases:
    def test_module_alias_is_resolved(self) -> None:
        result = _detect("import hashlib as h\nh.md5(b'x')\n", "hashlib.md5")
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]

    def test_from_import_is_resolved(self) -> None:
        result = _detect("from hashlib import md5\nmd5(b'x')\n", "hashlib.md5")
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]

    def test_from_import_alias_is_resolved(self) -> None:
        result = _detect("from hashlib import md5 as digest\n", "hashlib.md5")
        assert result.hits == []
        result = _detect("from hashlib import md5 as digest\ndigest(b'x')\n", "hashlib.md5")
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]

    def test_dotted_import_binds_the_root_package(self) -> None:
        result = _detect("import cryptography.hazmat.primitives.asymmetric as asym\n", "x.y")
        assert result.hits == []
        result = _detect(
            "import cryptography.hazmat.primitives.asymmetric.padding as p\np.PSS()\n",
            "cryptography.hazmat.primitives.asymmetric.padding.PSS",
        )
        assert len(result.hits) == 1

    def test_module_level_definition_shadows_the_import(self) -> None:
        source = """
            from hashlib import md5

            def md5(data):
                return data

            md5(b'x')
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_local_assignment_shadows_the_import_only_inside_its_function(self) -> None:
        source = """
            import hashlib

            def disguised():
                hashlib = object()
                return hashlib.md5(b'x')

            def honest():
                return hashlib.md5(b'x')
        """
        assert [hit.line_start for hit in _detect(source, "hashlib.md5").hits] == [9]

    def test_parameter_shadows_the_import(self) -> None:
        source = """
            import hashlib

            def digest(hashlib):
                return hashlib.md5(b'x')
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_lambda_assignment_shadows_the_import(self) -> None:
        source = """
            from hashlib import md5
            md5 = lambda data: data
            md5(b'x')
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_module_rebinding_only_shadows_calls_below_it(self) -> None:
        source = """
            import hashlib
            hashlib.md5(b'before')
            hashlib = object()
            hashlib.md5(b'after')
        """
        result = _detect(source, "hashlib.md5")
        assert [hit.line_start for hit in result.hits] == [3]

    def test_module_rebinding_is_visible_inside_a_function(self) -> None:
        source = """
            import hashlib
            hashlib = object()

            def digest():
                return hashlib.md5(b'x')
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_comprehension_target_can_shadow_while_the_body_still_resolves(self) -> None:
        source = """
            import hashlib

            values = [hashlib.md5(b'x') for hashlib in (object(),)]
        """
        assert _detect(source, "hashlib.md5").hits == []

    def test_unimported_name_is_not_assumed_to_be_a_library(self) -> None:
        result = _detect("def f(padding):\n    return padding.PSS()\n", "cryptography.padding.PSS")
        assert result.hits == []

    def test_relative_import_has_no_absolute_target(self) -> None:
        result = _detect("from . import padding\npadding.PSS()\n", "cryptography.padding.PSS")
        assert result.hits == []


class TestReceiverInference:
    def test_method_on_unknown_receiver_is_not_attributed(self) -> None:
        """v0.2 does not infer types; ``key.sign`` matches no library rule."""
        result = _detect("def f(key, data):\n    key.sign(data)\n", "cryptography.rsa.sign")
        assert result.hits == []

    def test_call_result_attribute_is_not_qualified(self) -> None:
        result = _detect("import hashlib\n", "hashlib.md5")
        assert result.hits == []
        source = "import hashlib\nhashlib.md5(b'x').hexdigest()\n"
        result = _detect(source, "hashlib.md5")
        # The inner call is a real call site; the outer attribute chain is not.
        assert len(result.hits) == 1

    def test_parameter_annotation_binds_receiver(self) -> None:
        source = textwrap.dedent(
            """
            from cryptography.hazmat.primitives.asymmetric import rsa

            def sign(key: rsa.RSAPrivateKey, data: bytes) -> bytes:
                return key.sign(data, None, None)
            """
        )
        result = _detect(source, "crypto.rsa.private_key.sign")
        assert [hit.symbol for hit in result.hits] == ["crypto.rsa.private_key.sign"]

    def test_optional_parameter_annotation_binds_receiver(self) -> None:
        source = textwrap.dedent(
            """
            from typing import Optional
            from cryptography.hazmat.primitives.asymmetric import rsa

            def sign(key: Optional[rsa.RSAPrivateKey], data: bytes) -> bytes:
                return key.sign(data, None, None)
            """
        )
        result = _detect(source, "crypto.rsa.private_key.sign")
        assert [hit.symbol for hit in result.hits] == ["crypto.rsa.private_key.sign"]

    def test_union_parameter_annotation_stays_unproven(self) -> None:
        source = textwrap.dedent(
            """
            from cryptography.hazmat.primitives.asymmetric import ec, rsa

            def sign(key: rsa.RSAPrivateKey | ec.EllipticCurvePrivateKey, data: bytes) -> bytes:
                return key.sign(data, None)
            """
        )
        result = _detect(source, "crypto.rsa.private_key.sign")
        assert result.hits == []

    def test_parameter_annotation_is_invalidated_by_reassignment(self) -> None:
        source = textwrap.dedent(
            """
            from cryptography.hazmat.primitives.asymmetric import rsa

            def sign(key: rsa.RSAPrivateKey, data: bytes) -> bytes:
                key = object()
                return key.sign(data, None, None)
            """
        )
        result = _detect(source, "crypto.rsa.private_key.sign")
        assert result.hits == []

    def test_multistage_fluent_builder_receiver(self) -> None:
        source = textwrap.dedent(
            """
            from cryptography import x509

            cert = (
                x509.CertificateBuilder()
                .subject_name(None)
                .issuer_name(None)
                .sign(None, None)
            )
            """
        )
        result = _detect(source, "crypto.x509.certificate_builder.sign")
        assert [hit.symbol for hit in result.hits] == ["crypto.x509.certificate_builder.sign"]


class TestDegradedFallback:
    def test_python2_source_falls_back_to_tokens(self) -> None:
        source = 'import hashlib\nprint "x", hashlib.md5(b"x")\n'
        result = detect_python(source, [_rule(("hashlib.md5",))])
        assert result.parse_ok is False
        assert result.parse_error
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]
        assert result.hits[0].degraded is True
        assert result.hits[0].degraded_reason

    def test_comments_and_strings_stay_silent_in_the_fallback(self) -> None:
        source = textwrap.dedent(
            """
            # hashlib.sha512 is only a comment
            import hashlib
            print "x", hashlib.md5(b"x")
            NOTE = "hashlib.sha3_256 is only a string"
            """
        )
        rules = [_rule(("hashlib.md5", "hashlib.sha512", "hashlib.sha3_256"))]
        result = detect_python(source, rules)
        assert [hit.symbol for hit in result.hits] == ["hashlib.md5"]

    def test_fallback_hits_carry_a_reason(self) -> None:
        result = detect_python("print 'x'\n", [_rule(("hashlib.md5",))])
        assert result.parse_ok is False
        assert result.parse_error
        assert not result.hits


class TestTokenStream:
    def test_dotted_chain_is_extracted(self) -> None:
        assert ("a.b.c", 1) in _token_qualified_names("a.b.c(x)")

    def test_adjacent_names_do_not_form_a_chain(self) -> None:
        """``import os`` must not become the qualified name ``import.os``."""
        assert _token_qualified_names("import os\n") == []

    def test_comment_contributes_no_names(self) -> None:
        assert _token_qualified_names("# a.b.c\n") == []

    def test_string_contributes_no_names(self) -> None:
        names = [name for name, _ in _token_qualified_names("X = 'a.b.c'\n")]
        assert "a.b.c" not in names

    def test_two_chains_on_one_line(self) -> None:
        names = [name for name, _ in _token_qualified_names("f(a.b, c.d)\n")]
        assert names == ["f", "a.b", "c.d"]

    def test_line_numbers_survive_multiline_chains(self) -> None:
        assert ("a.b", 2) in _token_qualified_names("x = 1\ny = a.b\n")


@pytest.mark.parametrize(
    "source",
    [
        "def f(:\n",
        "class :\n",
        "x = (1\n",
        "\x00",
    ],
)
def test_unparsable_sources_are_reported_not_raised(source: str) -> None:
    result = detect_python(source, [_rule(("hashlib.md5",))])
    assert result.parse_ok is False
    assert result.error_count == 1
