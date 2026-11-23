"""v1.2 quality hardening: the new engine capabilities, pinned as mechanics.

Covers Python factory/method bindings (including reassignment invalidation),
inline nested receivers, descriptor references, hashlib getattr dispatch, and
the C function-like macro expansion / local function-pointer tracking. Whole
fixture behaviour lives in ``test_rule_coverage.py``; this file pins the
mechanics next to their assertions, plus the CBOM mapping additions.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from cryptaloom.cbom import mapping
from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    OperationType,
    SourceLanguage,
    UsageType,
)
from cryptaloom.detection.c_detector import detect_c
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.detection.python_detector import detect_python
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_builtin_registry

REGISTRY = build_builtin_registry()
ENGINE = DetectionEngine(REGISTRY, version="1.2.0-test")
PY_RULES = REGISTRY.detection_rules(SourceLanguage.PYTHON)
C_RULES = REGISTRY.detection_rules(SourceLanguage.C)


def _py(source: str):
    return detect_python(textwrap.dedent(source), PY_RULES)


def _c(source: str):
    return detect_c(textwrap.dedent(source), C_RULES, SourceLanguage.C)


def _symbols(result) -> list[str]:
    return [hit.symbol for hit in result.hits]


def _findings(tmp_path: Path, source: str, name: str = "snippet.py"):
    (tmp_path / name).write_text(textwrap.dedent(source), encoding="utf-8")
    entry = ScanEntry(
        path=name,
        entry_type="source",
        language=SourceLanguage.PYTHON.value,
        size_bytes=(tmp_path / name).stat().st_size,
    )
    return ENGINE.run(tmp_path, [entry], scan_id="scn_v12h").findings


# ---------------------------------------------------------------------------
# Python: reassignment invalidation (valid_from semantics)
# ---------------------------------------------------------------------------
class TestBindingInvalidation:
    def test_reassignment_to_non_factory_kills_later_methods(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
                cipher = object()
                cipher.encrypt(nonce, data, None)
        """
        hits = _py(source)
        assert _symbols(hits).count("crypto.aesgcm.aead.encrypt") == 1
        assert hits.hits[-1].line_start == 6

    def test_reassignment_to_none_kills_later_methods(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher = None
                cipher.encrypt(nonce, data, None)
        """
        assert "crypto.aesgcm.aead.encrypt" not in _symbols(_py(source))

    def test_invalidation_does_not_kill_earlier_uses(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
                cipher = None
        """
        assert _symbols(_py(source)).count("crypto.aesgcm.aead.encrypt") == 1

    def test_annotation_without_value_does_not_invalidate(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher: object
                cipher.encrypt(nonce, data, None)
        """
        assert "crypto.aesgcm.aead.encrypt" in _symbols(_py(source))

    def test_same_factory_reassignment_keeps_binding(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
        """
        assert _symbols(_py(source)).count("crypto.aesgcm.aead.encrypt") == 2

    def test_different_factory_reassignment_is_ambiguous_and_silent(self) -> None:
        """Two different factory targets for one name in one scope cannot be
        ordered statically: methods stay silent (constructors still hit)."""
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
                cipher = ChaCha20Poly1305(key)
                cipher.encrypt(nonce, data, None)
        """
        symbols = _symbols(_py(source))
        assert "crypto.aesgcm.aead.encrypt" not in symbols
        assert "crypto.chacha20poly1305.aead.encrypt" not in symbols
        assert "cryptography.hazmat.primitives.ciphers.aead.AESGCM" in symbols
        assert "cryptography.hazmat.primitives.ciphers.aead.ChaCha20Poly1305" in symbols

    def test_parameter_receiver_is_never_bound(self) -> None:
        source = """
            def f(cipher, nonce, data):
                cipher.encrypt(nonce, data, None)
        """
        assert _py(source).hits == []

    def test_module_binding_is_shadowed_by_local_def(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            cipher = AESGCM(b'k')

            def f(nonce, data):
                cipher = object()
                cipher.encrypt(nonce, data, None)
        """
        assert "crypto.aesgcm.aead.encrypt" not in _symbols(_py(source))


# ---------------------------------------------------------------------------
# Python: inline nested receivers and two-stage Cipher direction
# ---------------------------------------------------------------------------
class TestInlineReceivers:
    def test_inline_aead_encrypt(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                return AESGCM(key).encrypt(nonce, data, None)
        """
        assert "crypto.aesgcm.aead.encrypt" in _symbols(_py(source))

    def test_inline_hkdf_derive(self) -> None:
        source = """
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.kdf.hkdf import HKDF

            def f(shared):
                return HKDF(hashes.SHA256(), 32, None, b'').derive(shared)
        """
        assert "crypto.hkdf.instance.derive" in _symbols(_py(source))

    def test_inline_cipher_encryptor(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

            def f(key, iv):
                return Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        """
        assert "crypto.cipher.instance.encryptor" in _symbols(_py(source))

    def test_cipher_direction_two_stage(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

            def f(key, iv, data):
                cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
                enc = cipher.encryptor()
                enc.update(data)
                enc.finalize()
                dec = cipher.decryptor()
                dec.update(data)
                dec.finalize()
        """
        symbols = _symbols(_py(source))
        assert "crypto.cipher.instance.encryptor" in symbols
        assert "crypto.cipher.instance.decryptor" in symbols
        assert "crypto.cipher.encryptor.update" in symbols
        assert "crypto.cipher.encryptor.finalize" in symbols
        assert "crypto.cipher.decryptor.update" in symbols
        assert "crypto.cipher.decryptor.finalize" in symbols


# ---------------------------------------------------------------------------
# Python: hashlib getattr dispatch
# ---------------------------------------------------------------------------
class TestGetattrDispatch:
    def test_literal_name_binds_to_the_hashlib_constructor(self) -> None:
        source = """
            import hashlib

            def f(data):
                factory = getattr(hashlib, "sha224")
                return factory(data)
        """
        assert "hashlib.sha224" in _symbols(_py(source))

    def test_dynamic_name_is_a_candidate_dispatch(self) -> None:
        source = """
            import hashlib

            def f(name, data):
                factory = getattr(hashlib, name)
                return factory(data)
        """
        assert "crypto.hashlib.dynamic" in _symbols(_py(source))

    def test_uncalled_getattr_is_silent(self) -> None:
        source = """
            import hashlib

            def f():
                return getattr(hashlib, "sha3_512")
        """
        assert _py(source).hits == []

    def test_other_module_getattr_is_not_hashlib(self) -> None:
        source = """
            import hmac

            def f(name, key, data):
                factory = getattr(hmac, name)
                return factory(key, data)
        """
        assert "crypto.hashlib.dynamic" not in _symbols(_py(source))


# ---------------------------------------------------------------------------
# Python: descriptor references
# ---------------------------------------------------------------------------
class TestDescriptorReferences:
    def test_digestmod_reference_is_marked(self) -> None:
        source = """
            import hashlib
            import hmac

            def f(key, data):
                return hmac.new(key, data, hashlib.sha256)
        """
        hits = _py(source)
        refs = [hit for hit in hits.hits if hit.symbol == "hashlib.sha256"]
        assert len(refs) == 1
        assert refs[0].reference is True
        assert "hmac.new" in _symbols(hits)

    def test_direct_call_is_not_a_reference(self) -> None:
        source = """
            import hashlib

            def f(data):
                return hashlib.sha256(data)
        """
        hits = _py(source)
        assert hits.hits[0].reference is False

    def test_nested_descriptor_call_is_not_a_reference(self) -> None:
        source = """
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

            def f(key, iv):
                return Cipher(algorithms.AES(key), modes.CBC(iv))
        """
        hits = _py(source)
        aes = [hit for hit in hits.hits if hit.symbol.endswith("algorithms.AES")]
        assert aes
        assert aes[0].reference is False


# ---------------------------------------------------------------------------
# Python: Ed448/X448 factories and methods
# ---------------------------------------------------------------------------
class TestEd448X448:
    def test_ed448_sign_verify(self) -> None:
        source = """
            from cryptography.hazmat.primitives.asymmetric.ed448 import Ed448PrivateKey

            def f(data):
                key = Ed448PrivateKey.generate()
                sig = key.sign(data)
                key.public_key().verify(sig, data)
        """
        symbols = _symbols(_py(source))
        assert "crypto.ed448.private_key.sign" in symbols

    def test_x448_exchange_from_private_bytes(self) -> None:
        source = """
            from cryptography.hazmat.primitives.asymmetric.x448 import X448PrivateKey, X448PublicKey

            def f(raw, peer):
                key = X448PrivateKey.from_private_bytes(raw)
                pub = X448PublicKey.from_public_bytes(peer)
                return key.exchange(pub)
        """
        symbols = _symbols(_py(source))
        assert "crypto.x448.private_key.exchange" in symbols


# ---------------------------------------------------------------------------
# C: function-like macro expansion
# ---------------------------------------------------------------------------
class TestCMacroExpansion:
    def test_single_call_macro_expands_with_provenance(self) -> None:
        source = """
            #define HASH_ONCE(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)
            int f(void) { return HASH_ONCE(m, l, o, ol); }
        """
        hits = _c(source)
        assert "EVP_Digest" in _symbols(hits)
        hit = next(h for h in hits.hits if h.symbol == "EVP_Digest")
        assert hit.provenance_note
        assert "HASH_ONCE" in hit.provenance_note

    def test_object_like_alias_stays_silent(self) -> None:
        source = """
            #define ALIAS EVP_Digest
            int f(void) { return ALIAS(m, l, o, ol, EVP_sha256(), NULL); }
        """
        assert "EVP_Digest" not in _symbols(_c(source))

    def test_undef_removes_the_macro(self) -> None:
        source = """
            #define TEMP(m) EVP_Digest((m), 0, 0, 0, EVP_sha256(), NULL)
            #undef TEMP
            int f(void) { return TEMP(m); }
        """
        assert "EVP_Digest" not in _symbols(_c(source))

    def test_recursive_macro_is_not_expanded(self) -> None:
        source = """
            #define REC(m) REC2((m))
            #define REC2(m) EVP_Digest((m), 0, 0, 0, EVP_sha256(), NULL)
            int f(void) { return REC(m); }
        """
        assert "EVP_Digest" not in _symbols(_c(source))

    def test_nested_macro_expansion_is_single_level(self) -> None:
        source = """
            #define INNER(m) EVP_Digest((m), 0, 0, 0, EVP_sha256(), NULL)
            #define OUTER(m) INNER((m))
            int f(void) { return OUTER(m); }
        """
        assert "EVP_Digest" not in _symbols(_c(source))

    def test_stringify_paste_and_literal_bodies_are_not_expanded(self) -> None:
        source = """
            #define STR(x) #x
            #define PASTE(a, b) a##b
            #define LIT(m) EVP_Digest((m), 0, 0, 0, EVP_sha256(), "x")
            #define BAD(m) (EVP_Digest((m), 0, 0, 0, EVP_sha256(), NULL) + 1)
            int f(void) { LIT(m); BAD(m); return 0; }
        """
        assert "EVP_Digest" not in _symbols(_c(source))


# ---------------------------------------------------------------------------
# C: local function-pointer tracking
# ---------------------------------------------------------------------------
class TestCPointerTracking:
    def test_pointer_assigned_from_known_symbol_resolves(self) -> None:
        source = """
            typedef int (*digest_fn)(void);
            int f(void) {
                digest_fn fn = EVP_Digest;
                return fn();
            }
        """
        hits = _c(source)
        assert "fn" in _symbols(hits)
        hit = next(h for h in hits.hits if h.symbol == "fn")
        assert hit.rule_id == "crypto.api.c.openssl.digest"
        assert hit.provenance_note
        assert "EVP_Digest" in hit.provenance_note

    def test_reassigned_pointer_stops_resolving(self) -> None:
        source = """
            typedef int (*digest_fn)(void);
            int f(void) {
                digest_fn fn = EVP_Digest;
                fn();
                fn = 0;
                fn();
                return 0;
            }
        """
        assert _symbols(_c(source)).count("fn") == 1

    def test_parameter_pointer_is_not_tracked(self) -> None:
        source = """
            typedef int (*digest_fn)(void);
            int f(digest_fn fn) { return fn(); }
        """
        assert "EVP_Digest" not in _symbols(_c(source))

    def test_unassigned_file_scope_pointer_is_silent(self) -> None:
        source = """
            static int (*signer)(void);
            int f(void) { return signer(); }
        """
        assert _c(source).hits == []


# ---------------------------------------------------------------------------
# Engine-level: confidence, evidence and semantic refinements
# ---------------------------------------------------------------------------
class TestEngineSemantics:
    def test_method_hit_with_context_is_c3_with_data_flow(self, tmp_path: Path) -> None:
        findings = _findings(
            tmp_path,
            """
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            def f(key, nonce, data):
                cipher = AESGCM(key)
                cipher.encrypt(nonce, data, None)
            """,
        )
        method = next(f for f in findings if f.symbol == "crypto.aesgcm.aead.encrypt")
        assert method.confidence_level is ConfidenceLevel.C3
        assert EvidenceType.DATA_FLOW in method.evidence_types
        assert method.usage is UsageType.AEAD
        assert method.operation is OperationType.ENCRYPT

    def test_descriptor_reference_carries_import_reference_evidence(self, tmp_path: Path) -> None:
        findings = _findings(
            tmp_path,
            """
            import hashlib
            import hmac

            def f(key, data):
                return hmac.new(key, data, hashlib.sha256)
            """,
        )
        ref = next(f for f in findings if f.symbol == "hashlib.sha256")
        assert EvidenceType.IMPORT_REFERENCE in ref.evidence_types
        assert ref.operation is OperationType.CONFIGURATION

    def test_aria_descriptor_is_not_aes(self, tmp_path: Path) -> None:
        findings = _findings(
            tmp_path,
            """
            from cryptography.hazmat.primitives.ciphers import algorithms

            def f(key):
                return algorithms.ARIA(key)
            """,
        )
        aria = next(f for f in findings if f.symbol.endswith("algorithms.ARIA"))
        assert aria.algorithm == "aria"

    def test_hmac_sm3_normalises_to_registry_identity(self, tmp_path: Path) -> None:
        findings = _findings(
            tmp_path,
            """
            import hashlib
            import hmac

            def f(key, data):
                return hmac.digest(key, data, hashlib.sm3)
            """,
        )
        mac = next(f for f in findings if f.symbol == "hmac.digest")
        assert mac.algorithm == "sm3-hmac"

    def test_dynamic_dispatch_is_candidate_c1(self, tmp_path: Path) -> None:
        findings = _findings(
            tmp_path,
            """
            import hashlib

            def f(name, data):
                factory = getattr(hashlib, name)
                return factory(data)
            """,
        )
        dyn = next(f for f in findings if f.symbol == "crypto.hashlib.dynamic")
        assert dyn.confidence_level is ConfidenceLevel.C1
        assert dyn.algorithm == "unknown"
        assert "algorithm" in dyn.unknown_fields


# ---------------------------------------------------------------------------
# CBOM mapping additions
# ---------------------------------------------------------------------------
class TestCbomMappingAdditions:
    @pytest.mark.parametrize(
        ("algorithm_id", "family"),
        [
            ("sha224", "SHA-2"),
            ("shake128", "SHA-3"),
            ("shake256", "SHA-3"),
            ("scrypt", "scrypt"),
            ("3des", "3DES"),
            ("camellia", "CAMELLIA"),
            ("aria", "ARIA"),
            ("des", "DES"),
            ("poly1305", "Poly1305"),
            ("ed448", "EdDSA"),
            ("x448", "ECDH"),
            ("dsa", "DSA"),
            ("dh", "FFDH"),
            ("kbkdf", "SP800-108"),
            ("hmac-sha1", "HMAC"),
            ("hmac-sha256", "HMAC"),
            ("hmac-sha384", "HMAC"),
            ("hmac-sha512", "HMAC"),
            ("hmac-md5", "HMAC"),
        ],
    )
    def test_new_algorithm_families(self, algorithm_id: str, family: str) -> None:
        assert mapping.algorithm_family(algorithm_id, "message_digest", {}) == family

    @pytest.mark.parametrize("algorithm_id", ["fernet", "concatkdf"])
    def test_no_faithful_family_is_omitted(self, algorithm_id: str) -> None:
        assert mapping.algorithm_family(algorithm_id, "symmetric_encryption", {}) is None

    @pytest.mark.parametrize(
        ("curve", "official"),
        [("ed448", "other/Ed448"), ("x448", "other/Curve448"), ("curve448", "other/Curve448")],
    )
    def test_new_curves(self, curve: str, official: str) -> None:
        assert mapping.elliptic_curve(curve) == (official, None)

    @pytest.mark.parametrize("algorithm_id", ["3des", "camellia", "aria", "des"])
    def test_new_block_ciphers_refine_primitive(self, algorithm_id: str) -> None:
        assert mapping.internal_family(algorithm_id) == "block_cipher"
        assert mapping.primitive("symmetric_encryption", "block_cipher") == "block-cipher"


# ---------------------------------------------------------------------------
# Scan finding ceiling: real crypto libraries must not be silently truncated
# ---------------------------------------------------------------------------
class TestFindingCeiling:
    def test_default_ceiling_covers_real_crypto_libraries(self) -> None:
        # wolfSSL's OpenSSL compatibility layer legitimately exceeds 5,000
        # call sites once macro expansion resolves; the v1.2 hardening raised
        # the ceiling so a real-project scan is not truncated mid-tree.
        from cryptaloom.detection.engine import MAX_FINDINGS_PER_SCAN

        assert MAX_FINDINGS_PER_SCAN >= 20_000
