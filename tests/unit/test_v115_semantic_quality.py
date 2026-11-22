"""v1.1.5 semantic quality: refinements and dynamic-value counter-examples.

Pins the argument-driven refinements added in v1.1.5 (keyed BLAKE2 -> MAC,
secrets library attribution, EC key generation detection) and, equally important,
the counter-examples proving that dynamic values are never hard-coded into a
definite verdict: a runtime algorithm name, a padding object or a bare Cipher
construction must keep ``unknown`` with a stated reason.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

from cryptaloom.core.enums import OperationType, UsageType
from cryptaloom.core.models import Finding
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_runtime_registry

_ENGINE = DetectionEngine(build_runtime_registry(), version="1.1.5-test")


def _findings(tmp_path: Path, source: str) -> list[Finding]:
    path = tmp_path / "snippet.py"
    text = textwrap.dedent(source)
    path.write_text(text, encoding="utf-8")
    entry = ScanEntry(
        path="snippet.py",
        entry_type="source",
        language="python",
        size_bytes=len(text.encode("utf-8")),
    )
    return _ENGINE.analyze_entry(tmp_path, entry, scan_id="scn_v115").findings


def _by_rule(findings: list[Finding], rule_id: str) -> Finding:
    matches = [f for f in findings if f.rule_id == rule_id]
    assert matches, f"{rule_id} produced no finding"
    return matches[0]


class TestKeyedBlake2:
    def test_keyed_blake2_is_a_mac(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import hashlib\nhashlib.blake2b(b'x', key=b'secret')\n"),
            "crypto.api.python.hashlib.blake2",
        )
        assert finding.usage is UsageType.MAC
        assert finding.operation is OperationType.MAC

    def test_dynamic_key_still_proves_mac_without_inspecting_value(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import hashlib\nhashlib.blake2b(b'x', key=user_key)\n"),
            "crypto.api.python.hashlib.blake2",
        )
        # presence of key= proves keyed mode; the dynamic value is never read
        assert finding.usage is UsageType.MAC

    def test_unkeyed_blake2_stays_a_digest(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import hashlib\nhashlib.blake2b(b'x')\n"),
            "crypto.api.python.hashlib.blake2",
        )
        assert finding.usage is UsageType.MESSAGE_DIGEST


class TestSecretsAttribution:
    def test_secrets_token_bytes_attributes_to_secrets(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import secrets\nsecrets.token_bytes(32)\n"),
            "crypto.api.python.random.secrets",
        )
        assert finding.library == "secrets"
        assert finding.usage is UsageType.RANDOM

    def test_os_urandom_attributes_to_os(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import os\nos.urandom(32)\n"),
            "crypto.api.python.random.source",
        )
        assert finding.library == "os"


class TestEcKeyGeneration:
    def test_ec_keygen_is_detected_with_unknown_usage(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(
                tmp_path,
                "from cryptography.hazmat.primitives.asymmetric import ec\n"
                "ec.generate_private_key(ec.SECP256R1())\n",
            ),
            "crypto.api.python.cryptography.ec_keygen",
        )
        assert finding.algorithm == "ec"
        # key generation is expressed on the operation axis; usage stays unknown
        assert finding.usage is UsageType.UNKNOWN
        assert "usage" in finding.unknown_fields


class TestDynamicValuesStayUnknown:
    def test_runtime_algorithm_name_is_unknown(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(tmp_path, "import hashlib\nhashlib.new(algorithm, b'x')\n"),
            "crypto.api.python.hashlib.new",
        )
        assert finding.algorithm == "unknown"
        assert "algorithm" in finding.unknown_fields

    def test_pkcs1v15_object_does_not_fix_direction(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(
                tmp_path,
                "from cryptography.hazmat.primitives.asymmetric import padding\n"
                "padding.PKCS1v15()\n",
            ),
            "crypto.api.python.cryptography.padding_pkcs1v15",
        )
        assert finding.usage is UsageType.UNKNOWN
        assert "usage" in finding.unknown_fields

    def test_bare_cipher_construction_does_not_fix_direction(self, tmp_path: Path) -> None:
        finding = _by_rule(
            _findings(
                tmp_path,
                "from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes\n"
                "Cipher(algorithms.AES(key), modes.CBC(iv))\n",
            ),
            "crypto.api.python.cryptography.cipher",
        )
        assert finding.usage is UsageType.UNKNOWN
        assert "usage" in finding.unknown_fields
