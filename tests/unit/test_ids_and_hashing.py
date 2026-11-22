"""Tests for identifier generation and evidence digests."""

from __future__ import annotations

import pytest

from cryptaloom.core.errors import InvalidIdentifierError
from cryptaloom.core.hashing import excerpt_digest, is_digest, normalize_newlines
from cryptaloom.core.ids import is_valid_id, new_id, stable_id


class TestIds:
    def test_new_id_is_prefixed_and_unique(self) -> None:
        first = new_id("prj")
        second = new_id("prj")
        assert first.startswith("prj_")
        assert first != second
        assert is_valid_id(first, "prj")

    def test_stable_id_is_deterministic(self) -> None:
        first = stable_id("ast", "prj_1", "alg.rsa", "digital_signature")
        second = stable_id("ast", "prj_1", "alg.rsa", "digital_signature")
        assert first == second
        assert is_valid_id(first, "ast")

    def test_stable_id_changes_with_any_part(self) -> None:
        base = stable_id("ast", "prj_1", "alg.rsa")
        assert base != stable_id("ast", "prj_2", "alg.rsa")
        assert base != stable_id("ast", "prj_1", "alg.ecdsa")

    def test_part_boundaries_cannot_collide(self) -> None:
        """Joining with a separator prevents ('ab','c') colliding with ('a','bc')."""
        assert stable_id("ast", "ab", "c") != stable_id("ast", "a", "bc")

    def test_is_valid_id_rejects_wrong_prefix(self) -> None:
        assert not is_valid_id(new_id("prj"), "scn")

    @pytest.mark.parametrize("prefix", ["", "PRJ", "1prj", "prj-with-dash"])
    def test_invalid_prefix_is_rejected(self, prefix: str) -> None:
        with pytest.raises(InvalidIdentifierError):
            new_id(prefix)

    def test_stable_id_requires_parts(self) -> None:
        with pytest.raises(InvalidIdentifierError):
            stable_id("ast")


class TestHashing:
    def test_digest_shape(self) -> None:
        digest = excerpt_digest("rsa_sign(key)")
        assert digest.startswith("sha256:")
        assert len(digest) == len("sha256:") + 64
        assert is_digest(digest)

    def test_digest_is_stable_across_line_endings(self) -> None:
        """The same file checked out on Windows and Linux must hash identically."""
        crlf = "line one\r\nline two\r\n"
        lf = "line one\nline two\n"
        assert excerpt_digest(crlf) == excerpt_digest(lf)

    def test_lone_carriage_return_is_normalised(self) -> None:
        assert normalize_newlines("a\rb") == "a\nb"

    def test_digest_changes_with_content(self) -> None:
        assert excerpt_digest("a") != excerpt_digest("b")

    def test_unicode_content_is_supported(self) -> None:
        assert is_digest(excerpt_digest("签名(private_key)"))

    @pytest.mark.parametrize(
        "value",
        ["", "sha256:", "sha256:xyz", "md5:" + "0" * 32, "sha256:" + "A" * 64],
    )
    def test_malformed_digests_are_rejected(self, value: str) -> None:
        assert not is_digest(value)
