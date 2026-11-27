"""Detection engine: file selection, confidence policy and report counters.

The policy under test is the one that keeps the product honest:

* a parsed call may reach ``confirmed_static`` only if the rule allows C2;
* a rule capped at C1 yields a candidate even when the call is unambiguous;
* a file with syntax errors downgrades every hit to ``candidate``/``C1``;
* a file that did not parse at all yields ``candidate``/``C0``/``SOURCE_TEXT``.

The last two are the difference between "we saw a call" and "we saw text that
looks like a call", and the whole detection acceptance criterion rests on it.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.errors import ScanCancelledError
from cryptaloom.core.models import Finding, RulePack
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import RuleRegistry, build_builtin_registry


def _rule(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "rule_id": "crypto.api.python.demo.digest",
        "rule_version": 1,
        "rule_type": "api_detection",
        "language": "python",
        "library": "demo",
        "symbols": ["demo.digest"],
        "match_kind": "qualified_call",
        "semantic": {"algorithm": "demo", "usage": "message_digest"},
        "confidence_requirement": "C2",
        "evidence_requirements": ["AST_CALL"],
        "limitations": ["demo limitation"],
        "references": [{"identifier": "DEMO-1", "title": "demo"}],
        "tests": {"positive": ["p.py"], "negative": ["n.py"], "boundary": ["b.py"]},
    }
    payload.update(overrides)
    return payload


def _registry(*rules: dict[str, object]) -> RuleRegistry:
    pack = RulePack.model_validate(
        {
            "rule_pack_id": "crypto.api.demo",
            "rule_pack_version": "9.9.9",
            "rules": list(rules) or [_rule()],
        }
    )
    return RuleRegistry([pack])


def _engine(registry: RuleRegistry, **kwargs: object) -> DetectionEngine:
    return DetectionEngine(registry, version="0.2.0-test", **kwargs)  # type: ignore[arg-type]


def _entry(path: str, language: SourceLanguage = SourceLanguage.PYTHON) -> ScanEntry:
    return ScanEntry(
        path=path,
        entry_type="source",
        language=language.value,
        size_bytes=10,
    )


SAMPLE = "import demo\ndemo.digest(b'x')\n"

_OPENSSL_MAC_RULE: dict[str, object] = {
    "rule_id": "crypto.api.c.openssl.mac",
    "language": "c",
    "library": "openssl",
    "symbols": ["HMAC", "HMAC_Update"],
    "match_kind": "call",
    "semantic": {"algorithm": "unknown", "usage": "mac"},
}


class TestFindingShape:
    def test_confirmed_call_records_every_traceability_field(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        engine = _engine(_registry())

        report = engine.run(tmp_path, [_entry("app.py")], scan_id="scn_test")
        finding = report.findings[0]

        assert finding.rule_id == "crypto.api.python.demo.digest"
        assert finding.rule_pack_id == "crypto.api.demo"
        assert finding.rule_version == 1
        assert finding.library == "demo"
        assert finding.algorithm == "demo"
        assert finding.usage is UsageType.MESSAGE_DIGEST
        assert finding.location.path == "app.py"
        assert finding.location.line_start == 2
        assert finding.excerpt_digest.startswith("sha256:")
        assert finding.excerpt_length > 0
        assert finding.scan_id == "scn_test"

    def test_limitations_are_carried_onto_the_finding(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        report = _engine(_registry()).run(tmp_path, [_entry("app.py")], scan_id="scn")
        assert report.findings[0].limitations == (
            "demo limitation",
            "静态分析无法证明代码在运行时实际执行",
        )

    def test_excerpt_digest_is_stable_across_platforms(self, tmp_path: Path) -> None:
        (tmp_path / "crlf.py").write_bytes(b"import demo\r\ndemo.digest(b'x')\r\n")
        (tmp_path / "lf.py").write_bytes(b"import demo\ndemo.digest(b'x')\n")
        engine = _engine(_registry())

        crlf = engine.run(tmp_path, [_entry("crlf.py")], scan_id="scn_a").findings[0]
        lf = engine.run(tmp_path, [_entry("lf.py")], scan_id="scn_a").findings[0]
        assert crlf.excerpt_digest == lf.excerpt_digest


class TestConfidencePolicy:
    def test_parsed_call_reaches_confirmed_static(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        finding = _engine(_registry()).run(tmp_path, [_entry("app.py")], scan_id="s").findings[0]

        assert finding.finding_status is FindingStatus.CONFIRMED_STATIC
        assert finding.confidence_level is ConfidenceLevel.C2
        assert finding.evidence_type is EvidenceType.AST_CALL
        assert finding.degraded is False

    def test_rule_capped_at_c1_stays_a_candidate(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        registry = _registry(_rule(confidence_requirement="C1"))
        finding = engine_finding(registry, tmp_path, "app.py")

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1

    def test_parsed_call_in_a_broken_file_is_downgraded(self, tmp_path: Path) -> None:
        # A complete call followed by an unterminated definition: the call node
        # survives, the file still reports a syntax error.
        (tmp_path / "broken.c").write_text(
            "void f(void) { Demo_Sign(ctx); }\nint broken( {\n", encoding="utf-8"
        )
        registry = _registry(
            _rule(
                rule_id="crypto.api.c.demo.sign",
                language="c",
                match_kind="call",
                symbols=["Demo_Sign"],
                library="demo",
            )
        )
        finding = engine_finding(registry, tmp_path, "broken.c", SourceLanguage.C)

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert any("语法错误" in text for text in finding.limitations)

    def test_relaxed_preprocessor_parse_is_candidate_only(self, tmp_path: Path) -> None:
        """A recovered conditional tree contains both branches, so it is not proof."""
        (tmp_path / "cipher.c").write_text(
            "#include <gmssl/block_cipher.h>\n"
            "const BLOCK_CIPHER *pick(const char *name) {\n"
            '    if (!strcmp(name, "sm4")) {\n'
            "        return BLOCK_CIPHER_sm4();\n"
            "#ifdef ENABLE_AES\n"
            '    } else if (!strcmp(name, "aes")) {\n'
            "        return BLOCK_CIPHER_sm4();\n"
            "#endif\n"
            "    }\n"
            "    return NULL;\n"
            "}\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(
                _rule(
                    rule_id="crypto.api.c.gmssl.sm4",
                    language="c",
                    library="gmssl",
                    symbols=["BLOCK_CIPHER_sm4"],
                    match_kind="call",
                    semantic={"algorithm": "sm4", "usage": "symmetric_encryption"},
                )
            ),
            tmp_path,
            "cipher.c",
            SourceLanguage.C,
        )

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert any("条件编译" in text for text in finding.limitations)

    def test_unparsable_file_yields_only_source_text_candidates(self, tmp_path: Path) -> None:
        (tmp_path / "legacy.py").write_text(
            'import demo\nprint "x", demo.digest(b"x")\n', encoding="utf-8"
        )
        report = _engine(_registry()).run(tmp_path, [_entry("legacy.py")], scan_id="s")
        finding = report.findings[0]

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C0
        assert finding.evidence_type is EvidenceType.SOURCE_TEXT
        assert finding.degraded is True
        assert report.degraded_findings == 1

    def test_degraded_cannot_be_upgraded_by_a_c2_rule(self, tmp_path: Path) -> None:
        """The rule's ceiling does not override the evidence it actually has."""
        (tmp_path / "legacy.py").write_text(
            'import demo\nprint "x", demo.digest(b"x")\n', encoding="utf-8"
        )
        finding = (
            _engine(_registry(_rule(confidence_requirement="C4")))
            .run(tmp_path, [_entry("legacy.py")], scan_id="s")
            .findings[0]
        )
        assert finding.confidence_level is ConfidenceLevel.C0


class TestLibraryAttribution:
    """A symbol name is not library provenance.

    Independent C++ crypto libraries use names such as ``HMAC`` and
    ``HMAC_Update`` for their own classes and methods. The same text matched
    against an OpenSSL rule must not become a confirmed OpenSSL finding.
    """

    def test_foreign_crypto_header_downgrades_library_attribution(self, tmp_path: Path) -> None:
        (tmp_path / "tls.cpp").write_text(
            "#include <botan/internal/hmac.h>\n"
            "void f() { HMAC(nullptr, nullptr, 0, nullptr, 0, nullptr); }\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(_rule(**_OPENSSL_MAC_RULE)),
            tmp_path,
            "tls.cpp",
            SourceLanguage.CPP,
        )

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert any("botan" in text for text in finding.limitations)
        assert "attribution:openssl:symbol_only" in finding.semantic_basis

    def test_ambiguous_hmac_without_openssl_header_is_not_confirmed(self, tmp_path: Path) -> None:
        (tmp_path / "drbg.cpp").write_text(
            '#include "hmac.h"\nvoid f() { HMAC_Update(nullptr, 0, 0); }\n',
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(_rule(**_OPENSSL_MAC_RULE)),
            tmp_path,
            "drbg.cpp",
            SourceLanguage.CPP,
        )

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert any("同名" in text for text in finding.limitations)
        assert "attribution:openssl:symbol_only" in finding.semantic_basis

    def test_non_ambiguous_openssl_symbol_needs_positive_header_evidence(
        self, tmp_path: Path
    ) -> None:
        """The gate covers the whole OpenSSL pack, not only HMAC-family names."""
        (tmp_path / "demo.c").write_text(
            "void f(void) { EVP_EncryptInit(ctx, cipher, key, iv); }\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(
                _rule(
                    rule_id="crypto.api.c.openssl.evp",
                    language="c",
                    library="openssl",
                    symbols=["EVP_EncryptInit"],
                    match_kind="call",
                    semantic={"algorithm": "unknown", "usage": "symmetric_encryption"},
                )
            ),
            tmp_path,
            "demo.c",
            SourceLanguage.C,
        )

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert any("裸符号" in text for text in finding.limitations)
        assert "attribution:openssl:symbol_only" in finding.semantic_basis

    def test_openssl_header_keeps_hmac_confirmed(self, tmp_path: Path) -> None:
        (tmp_path / "hmac.cpp").write_text(
            "#include <openssl/hmac.h>\n"
            "void f() { HMAC(nullptr, nullptr, 0, nullptr, 0, nullptr); }\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(_rule(**_OPENSSL_MAC_RULE)),
            tmp_path,
            "hmac.cpp",
            SourceLanguage.CPP,
        )

        assert finding.finding_status is FindingStatus.CONFIRMED_STATIC
        assert finding.confidence_level is ConfidenceLevel.C2
        assert "attribution:openssl:public_header" in finding.semantic_basis

    def test_openssl_internal_header_is_local_evidence(self, tmp_path: Path) -> None:
        (tmp_path / "tls_depr.c").write_text(
            '#include "ssl_local.h"\nvoid f() { HMAC_Update(nullptr, 0, 0); }\n',
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(_rule(**_OPENSSL_MAC_RULE)),
            tmp_path,
            "tls_depr.c",
            SourceLanguage.C,
        )

        assert finding.finding_status is FindingStatus.CONFIRMED_STATIC
        assert finding.confidence_level is ConfidenceLevel.C2
        assert "attribution:openssl:project_internal_header" in finding.semantic_basis

    def test_libsodium_name_in_a_foreign_compat_header_is_not_confirmed(
        self, tmp_path: Path
    ) -> None:
        """Botan implements a sodium-compatible namespace; the name is not origin."""
        (tmp_path / "sodium.h").write_text(
            "#include <botan/types.h>\n"
            "void f() { crypto_sign_ed25519_detached(sig, &len, msg, len, sk); }\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(
                _rule(
                    rule_id="crypto.api.c.libsodium.ed25519_sign",
                    language="c",
                    library="libsodium",
                    symbols=["crypto_sign_ed25519_detached"],
                    match_kind="call",
                    semantic={"algorithm": "ed25519", "usage": "digital_signature"},
                )
            ),
            tmp_path,
            "sodium.h",
            SourceLanguage.CPP,
        )

        assert finding.finding_status is FindingStatus.CANDIDATE
        assert finding.confidence_level is ConfidenceLevel.C1
        assert "attribution:libsodium:symbol_only" in finding.semantic_basis
        assert any("botan" in text for text in finding.limitations)

    def test_library_own_source_tree_is_project_internal_evidence(self, tmp_path: Path) -> None:
        """libsodium implementation files include local headers, not ``sodium/``."""
        (tmp_path / "src" / "libsodium").mkdir(parents=True)
        (tmp_path / "src" / "libsodium" / "aead.c").write_text(
            '#include "crypto_aead.h"\n'
            "int f(void) { return crypto_aead_chacha20poly1305_encrypt("
            "c, &clen, m, mlen, ad, adlen, NULL, n, k); }\n",
            encoding="utf-8",
        )
        finding = engine_finding(
            _registry(
                _rule(
                    rule_id="crypto.api.c.libsodium.chacha20poly1305_encrypt",
                    language="c",
                    library="libsodium",
                    symbols=["crypto_aead_chacha20poly1305_encrypt"],
                    match_kind="call",
                    semantic={"algorithm": "chacha20", "usage": "aead"},
                )
            ),
            tmp_path,
            "src/libsodium/aead.c",
            SourceLanguage.C,
        )

        assert finding.finding_status is FindingStatus.CONFIRMED_STATIC
        assert "attribution:libsodium:project_internal_header" in finding.semantic_basis

    def test_project_harness_transitive_include_is_public_header_evidence(
        self, tmp_path: Path
    ) -> None:
        """A test file that includes ``cmptest.h`` still names the real header."""
        (tmp_path / "include").mkdir()
        (tmp_path / "include" / "sodium.h").write_text("#define SODIUM 1\n", encoding="utf-8")
        (tmp_path / "test" / "default").mkdir(parents=True)
        (tmp_path / "test" / "default" / "cmptest.h").write_text(
            '#include "sodium.h"\n', encoding="utf-8"
        )
        (tmp_path / "test" / "default" / "demo.c").write_text(
            '#include "cmptest.h"\n'
            "int f(void) { return crypto_aead_chacha20poly1305_encrypt("
            "c, &clen, m, mlen, ad, adlen, NULL, n, k); }\n",
            encoding="utf-8",
        )

        finding = engine_finding(
            _registry(
                _rule(
                    rule_id="crypto.api.c.libsodium.chacha20poly1305_encrypt",
                    language="c",
                    library="libsodium",
                    symbols=["crypto_aead_chacha20poly1305_encrypt"],
                    match_kind="call",
                    semantic={"algorithm": "chacha20", "usage": "aead"},
                )
            ),
            tmp_path,
            "test/default/demo.c",
            SourceLanguage.C,
        )

        assert finding.finding_status is FindingStatus.CONFIRMED_STATIC
        assert "attribution:libsodium:public_header" in finding.semantic_basis


def engine_finding(
    registry: RuleRegistry,
    root: Path,
    relative: str,
    language: SourceLanguage = SourceLanguage.PYTHON,
) -> Finding:
    report = _engine(registry).run(root, [_entry(relative, language)], scan_id="scn")
    assert report.findings, f"no finding for {relative}"
    return report.findings[0]


class TestFileSelection:
    def test_manifest_entries_are_not_analysed(self, tmp_path: Path) -> None:
        (tmp_path / "requirements.txt").write_text("demo==1\n", encoding="utf-8")
        report = _engine(_registry()).run(
            tmp_path,
            [ScanEntry(path="requirements.txt", entry_type="manifest", language=None)],
            scan_id="s",
        )
        assert report.files_analyzed == 0
        assert report.findings == []

    def test_languages_without_rules_are_skipped(self, tmp_path: Path) -> None:
        (tmp_path / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
        report = _engine(_registry()).run(
            tmp_path, [_entry("main.rs", SourceLanguage.RUST)], scan_id="s"
        )
        assert report.files_analyzed == 0

    def test_enabled_languages_config_is_respected(self, tmp_path: Path) -> None:
        from cryptaloom.core.models import ScanConfig

        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        report = _engine(_registry()).run(
            tmp_path,
            [_entry("app.py")],
            scan_id="s",
            config=ScanConfig(enabled_languages=(SourceLanguage.C,)),
        )
        assert report.files_analyzed == 0

    def test_cpp_files_are_analysed_with_c_rules(self, tmp_path: Path) -> None:
        (tmp_path / "app.cpp").write_text("void f() { Demo_Sign(ctx); }\n", encoding="utf-8")
        registry = _registry(
            _rule(
                rule_id="crypto.api.c.demo.sign",
                language="c",
                match_kind="call",
                symbols=["Demo_Sign"],
            )
        )
        report = _engine(registry).run(
            tmp_path, [_entry("app.cpp", SourceLanguage.CPP)], scan_id="s"
        )
        assert len(report.findings) == 1
        assert report.findings[0].language is SourceLanguage.CPP


class TestReading:
    def test_missing_file_is_recorded_not_raised(self, tmp_path: Path) -> None:
        report = _engine(_registry()).run(tmp_path, [_entry("absent.py")], scan_id="s")
        assert report.findings == []
        assert any("cannot read file" in message for message in report.errors)

    def test_non_utf8_bytes_are_replaced_and_reported(self, tmp_path: Path) -> None:
        (tmp_path / "gbk.py").write_bytes(b"import demo\n# \xd6\xd0\xce\xc4\ndemo.digest(b'x')\n")
        report = _engine(_registry()).run(tmp_path, [_entry("gbk.py")], scan_id="s")
        assert any("not valid UTF-8" in message for message in report.warnings)
        assert len(report.findings) == 1

    def test_bom_is_stripped_before_parsing(self, tmp_path: Path) -> None:
        (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbfimport demo\ndemo.digest(b'x')\n")
        report = _engine(_registry()).run(tmp_path, [_entry("bom.py")], scan_id="s")
        assert report.files_parsed == 1
        assert len(report.findings) == 1


class TestCounters:
    def test_parse_failures_are_counted(self, tmp_path: Path) -> None:
        (tmp_path / "ok.py").write_text(SAMPLE, encoding="utf-8")
        (tmp_path / "bad.py").write_text('print "x"\n', encoding="utf-8")
        report = _engine(_registry()).run(
            tmp_path, [_entry("ok.py"), _entry("bad.py")], scan_id="s"
        )
        assert report.files_analyzed == 2
        assert report.files_parsed == 1
        assert report.files_parse_failed == 1

    def test_counts_by_status_matches_the_findings(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        report = _engine(_registry()).run(tmp_path, [_entry("app.py")], scan_id="s")
        assert report.counts_by_status() == {"confirmed_static": 1}

    def test_rules_evaluated_counts_distinct_rules_across_languages(self) -> None:
        registry = build_builtin_registry()
        engine = _engine(registry)
        per_language = [
            registry.detection_rules(language)
            for language in (
                SourceLanguage.PYTHON,
                SourceLanguage.C,
                SourceLanguage.CPP,
                SourceLanguage.JAVA,
            )
        ]
        # C++ inherits the C rules. Counting both language lists would report
        # the same OpenSSL rule twice, so the engine counts unique rule ids.
        distinct = {rule.rule_id for rules in per_language for rule in rules}
        assert engine.rules_evaluated == len(distinct)
        assert engine.rules_evaluated < sum(len(rules) for rules in per_language)


class TestLimits:
    def test_finding_cap_is_enforced_with_a_warning(self, tmp_path: Path) -> None:
        body = "import demo\n" + "demo.digest(b'x')\n" * 10
        (tmp_path / "many.py").write_text(body, encoding="utf-8")

        report = _engine(_registry(), max_findings=3).run(
            tmp_path, [_entry("many.py")], scan_id="s"
        )

        assert len(report.findings) == 3
        assert any("finding limit" in message for message in report.warnings)

    def test_identical_hits_on_one_line_get_distinct_ids(self, tmp_path: Path) -> None:
        (tmp_path / "twice.py").write_text(
            "import demo\ndemo.digest(b'x'); demo.digest(b'y')\n", encoding="utf-8"
        )
        report = _engine(_registry()).run(tmp_path, [_entry("twice.py")], scan_id="s")
        ids = [finding.finding_id for finding in report.findings]
        assert len(ids) == 2
        assert len(set(ids)) == 2


class TestCancellation:
    def test_cancelled_engine_stops_before_reading(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text(SAMPLE, encoding="utf-8")
        event = threading.Event()
        event.set()

        with pytest.raises(ScanCancelledError):
            _engine(_registry()).run(tmp_path, [_entry("app.py")], scan_id="s", cancel_event=event)
