"""V1.3 bounded interprocedural crypto-context propagation."""

from __future__ import annotations

import textwrap
from pathlib import Path

from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry
from cryptaloom.rules.registry import build_builtin_registry


def _scan(root: Path, source: str, scan_id: str = "s"):
    (root / "app.py").write_text(textwrap.dedent(source), encoding="utf-8")
    entry = ScanEntry(path="app.py", entry_type="source", language="python", size_bytes=1)
    return DetectionEngine(build_builtin_registry(), version="test").run(
        root, [entry], scan_id=scan_id
    )


def _scan_java(root: Path, source: str, scan_id: str = "s"):
    (root / "App.java").write_text(textwrap.dedent(source), encoding="utf-8")
    entry = ScanEntry(path="App.java", entry_type=ENTRY_SOURCE, language="java", size_bytes=1)
    return DetectionEngine(build_builtin_registry(), version="test").run(
        root, [entry], scan_id=scan_id
    )


def _java_digest_finding(report):
    return next(
        finding
        for finding in report.findings
        if finding.rule_id == "crypto.api.java.jca.message_digest.get_instance"
    )


def _digest_finding(report):
    return next(
        finding for finding in report.findings if finding.rule_id == "crypto.api.python.hashlib.new"
    )


SINGLE_CALLER = """
import hashlib

def hash_it(data, algorithm="sha256"):
    return hashlib.new(algorithm, data)

def caller(data):
    return hash_it(data, "md5")
"""


def test_single_literal_caller_updates_finding_without_changing_id(
    tmp_path: Path,
) -> None:
    baseline_root = tmp_path / "baseline"
    baseline_root.mkdir()
    baseline = _scan(
        baseline_root,
        SINGLE_CALLER.replace('hash_it(data, "md5")', "hash_it(data, data)"),
    )
    baseline_finding = _digest_finding(baseline)

    root = tmp_path / "project"
    root.mkdir()
    report = _scan(root, SINGLE_CALLER)
    finding = _digest_finding(report)

    assert finding.finding_id == baseline_finding.finding_id
    assert finding.algorithm == "md5"
    assert finding.unknown_fields == ()
    assert any("跨函数传播" in item for item in finding.semantic_basis)
    assert any(item.value == "DATA_FLOW" for item in finding.evidence_types)
    assert finding.confidence_level is baseline_finding.confidence_level
    assert finding.finding_status is baseline_finding.finding_status
    assert report.propagation_edges
    assert report.flow_facts_unique == 1


def test_conflicting_callers_keep_algorithm_unknown(tmp_path: Path) -> None:
    report = _scan(
        tmp_path,
        """
        import hashlib

        def hash_it(data, algorithm="sha256"):
            return hashlib.new(algorithm, data)

        def first(data):
            return hash_it(data, "md5")

        def second(data):
            return hash_it(data, "sha1")
        """,
    )
    finding = _digest_finding(report)
    assert finding.algorithm == "unknown"
    assert "algorithm" in finding.unknown_fields
    assert any("多个不同值" in item for item in finding.semantic_basis)
    assert report.flow_facts_conflict == 1
    assert report.propagation_edges == []


def test_three_layer_chain_propagates(tmp_path: Path) -> None:
    report = _scan(
        tmp_path,
        """
        import hashlib

        def hash_it(data, algorithm):
            return hashlib.new(algorithm, data)

        def middle(data, algorithm):
            return hash_it(data, algorithm)

        def outer(data):
            return middle(data, "sha256")

        def top(data):
            return outer(data)
        """,
    )
    finding = _digest_finding(report)
    assert finding.algorithm == "sha256"
    assert "algorithm" not in finding.unknown_fields
    assert "深度 2" in " ".join(finding.semantic_basis)


def test_four_layer_chain_is_truncated_and_stays_unknown(tmp_path: Path) -> None:
    report = _scan(
        tmp_path,
        """
        import hashlib

        def api(data, algorithm):
            return hashlib.new(algorithm, data)

        def l3(data, algorithm):
            return api(data, algorithm)

        def l2(data, algorithm):
            return l3(data, algorithm)

        def l1(data, algorithm):
            return l2(data, algorithm)

        def top(data):
            return l1(data, "md5")
        """,
    )
    finding = _digest_finding(report)
    assert finding.algorithm == "unknown"
    assert report.truncated is True


def test_java_parameter_alias_propagates_algorithm(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            static byte[] hash(byte[] data, String alg) throws Exception {
                return MessageDigest.getInstance(alg).digest(data);
            }

            static byte[] caller(byte[] data) throws Exception {
                return hash(data, "SHA-256");
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert finding.algorithm == "sha256"
    assert "algorithm" not in finding.unknown_fields
    assert report.flow_facts_unique == 1
    assert report.propagation_edges


def test_java_instance_final_field_is_a_local_constant(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            private final String HASH = "SHA-256";

            byte[] hash(byte[] data) throws Exception {
                return MessageDigest.getInstance(this.HASH).digest(data);
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert finding.algorithm == "sha256"
    assert "algorithm" not in finding.unknown_fields


def test_java_constructor_assigned_final_field_is_a_local_constant(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            private final String hash;

            App() {
                this.hash = "SHA-1";
            }

            byte[] digest(byte[] data) throws Exception {
                return MessageDigest.getInstance(hash).digest(data);
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert finding.algorithm == "sha1"
    assert "algorithm" not in finding.unknown_fields


def _java_cipher_do_final(report):
    return next(
        finding
        for finding in report.findings
        if finding.rule_id == "crypto.api.java.jca.cipher.do_final"
    )


def test_java_project_factory_receiver_context(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import javax.crypto.Cipher;

        public class App {
            static byte[] enc(byte[] data) throws Exception {
                Cipher cipher = Helper.getInstance("AES/CBC/PKCS5Padding");
                return cipher.doFinal(data);
            }
        }
        """,
    )
    finding = _java_cipher_do_final(report)

    assert finding.algorithm == "aes"
    assert "algorithm" not in finding.unknown_fields


def test_java_delegate_factory_receiver_context(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import javax.crypto.Cipher;

        public class App {
            static Cipher create() throws Exception {
                Cipher c = Helper.getInstance("AES/CBC/PKCS5Padding");
                return c;
            }

            static byte[] enc(byte[] data) throws Exception {
                Cipher cipher = create();
                return cipher.doFinal(data);
            }
        }
        """,
    )
    finding = _java_cipher_do_final(report)

    assert finding.algorithm == "aes"
    assert "algorithm" not in finding.unknown_fields


def test_java_type_narrowed_overload_propagates_algorithm(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            static byte[] compute(String alg, byte[] data) throws Exception {
                return MessageDigest.getInstance(alg).digest(data);
            }

            static byte[] compute(int x, byte[] data) {
                return data;
            }

            static byte[] caller(byte[] data) throws Exception {
                return compute("SHA-256", data);
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert finding.algorithm == "sha256"
    assert "algorithm" not in finding.unknown_fields


def test_java_constructor_field_bridge_propagates_algorithm(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            private final String alg;

            App(String alg) {
                this.alg = alg;
            }

            byte[] digest(byte[] data) throws Exception {
                return MessageDigest.getInstance(alg).digest(data);
            }

            static App create() {
                return new App("SHA-256");
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert finding.algorithm == "sha256"
    assert "algorithm" not in finding.unknown_fields


def test_java_constructor_field_bridge_conflict_stays_unknown(tmp_path: Path) -> None:
    report = _scan_java(
        tmp_path,
        """
        import java.security.MessageDigest;

        public class App {
            private final String alg;

            App(String alg) {
                this.alg = alg;
            }

            byte[] digest(byte[] data) throws Exception {
                return MessageDigest.getInstance(alg).digest(data);
            }

            static App createStrong() {
                return new App("SHA-256");
            }

            static App createWeak() {
                return new App("SHA-1");
            }
        }
        """,
    )
    finding = _java_digest_finding(report)

    assert "algorithm" in finding.unknown_fields


def test_pure_forwarding_does_not_create_a_propagation_edge(tmp_path: Path) -> None:
    report = _scan(
        tmp_path,
        """
        def inner(algo):
            return algo

        def outer(data):
            return inner("sha1")
        """,
    )
    assert report.propagation_edges == []
    assert report.flow_facts_unique == 1
