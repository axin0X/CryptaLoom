"""v1.1.4 regression: two previously missing C library rules.

The detection benchmark (v1.1.3) flagged wolfSSL DRBG output and libsodium
sealed-box encryption as positive call sites with no matching rule. These tests
pin the minimal positive/negative behaviour of the two added rules so the gap
cannot silently reopen. They use the real runtime registry, not a demo rule.
"""

from __future__ import annotations

import textwrap

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.detection.c_detector import detect_c
from cryptaloom.rules.registry import build_runtime_registry

_REGISTRY = build_runtime_registry()
_C_RULES = _REGISTRY.detection_rules(SourceLanguage.C)


def _detect(source: str, language: SourceLanguage = SourceLanguage.C):
    return detect_c(textwrap.dedent(source), _C_RULES, language)


class TestWolfsslRandom:
    def test_drbg_block_is_detected(self) -> None:
        result = _detect(
            """
            #include <wolfssl/wolfcrypt/random.h>
            void f(WC_RNG *rng, unsigned char *out) {
                wc_RNG_GenerateBlock(rng, out, 16);
            }
            """
        )
        assert result.parse_ok
        hits = [h for h in result.hits if h.symbol == "wc_RNG_GenerateBlock"]
        assert len(hits) == 1
        assert hits[0].rule_id == "crypto.api.c.wolfssl.random"

    def test_lookalike_symbol_is_not_detected(self) -> None:
        result = _detect(
            """
            void f(void *rng, unsigned char *out) {
                wc_RNG_GenerateBlock_like(rng, out, 16);
            }
            """
        )
        assert [h for h in result.hits if h.rule_id == "crypto.api.c.wolfssl.random"] == []


class TestLibsodiumBoxSeal:
    def test_sealed_box_is_detected_in_c(self) -> None:
        result = _detect(
            """
            #include <sodium.h>
            void f(unsigned char *c, const unsigned char *m, unsigned long ml,
                   const unsigned char *pk) {
                crypto_box_seal(c, m, ml, pk);
            }
            """
        )
        assert result.parse_ok
        hits = [h for h in result.hits if h.symbol == "crypto_box_seal"]
        assert len(hits) == 1
        assert hits[0].rule_id == "crypto.api.c.libsodium.box_seal"

    def test_sealed_box_is_detected_in_cpp(self) -> None:
        result = _detect(
            """
            #include <sodium.h>
            int f(unsigned char *c, const unsigned char *m, unsigned long ml,
                  const unsigned char *pk) {
                return crypto_box_seal(c, m, ml, pk);
            }
            """,
            SourceLanguage.CPP,
        )
        assert [
            h.symbol for h in result.hits if h.rule_id == "crypto.api.c.libsodium.box_seal"
        ] == ["crypto_box_seal"]

    def test_open_variant_is_not_matched_by_seal_rule(self) -> None:
        result = _detect(
            """
            #include <sodium.h>
            void f(unsigned char *m, const unsigned char *c, unsigned long cl,
                   const unsigned char *pk, const unsigned char *sk) {
                crypto_box_seal_open(m, c, cl, pk, sk);
            }
            """
        )
        assert [h for h in result.hits if h.rule_id == "crypto.api.c.libsodium.box_seal"] == []
