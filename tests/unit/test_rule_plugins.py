"""External rule-pack loading through ``CRYPTALOOM_RULE_PACKS``."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from cryptaloom.rules.loader import RulePackError
from cryptaloom.rules.registry import build_builtin_registry, build_runtime_registry

_PLUGIN_PACK = """
rule_pack_id: example.plugin.python
rule_pack_version: 1.0.0
description: External example pack
min_engine_version: 1.0.0
rules:
  - rule_id: example.plugin.python.sha256
    rule_version: 1
    rule_type: api_detection
    language: python
    library: hashlib
    symbols:
      - hashlib.sha256
    match_kind: qualified_call
    semantic:
      algorithm: sha256
      usage: message_digest
      operation: hash_construction
      operation_type: hash
    confidence_requirement: C2
    evidence_requirements:
      - AST_CALL
    limitations:
      - A call to hashlib.sha256 does not prove the digest is used for a security decision.
    references:
      - identifier: Python docs
        title: hashlib
        url: https://docs.python.org/3/library/hashlib.html
    tests:
      positive:
        - fixtures/positive.py
      negative:
        - fixtures/negative.py
      boundary:
        - fixtures/boundary.py
"""


def test_external_pack_loads_with_the_builtin_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = tmp_path / "plugins"
    plugin.mkdir()
    (plugin / "example.yaml").write_text(_PLUGIN_PACK, encoding="utf-8")
    monkeypatch.setenv("CRYPTALOOM_RULE_PACKS", str(plugin))

    registry = build_runtime_registry()
    assert registry.get("example.plugin.python.sha256").symbols == ("hashlib.sha256",)
    assert registry.pack_id_for("example.plugin.python.sha256") == "example.plugin.python"
    assert len(registry.packs) == len(build_builtin_registry().packs) + 1


def test_missing_plugin_directory_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRYPTALOOM_RULE_PACKS", str(tmp_path / "missing"))
    with pytest.raises(RulePackError, match="not found"):
        build_runtime_registry()


def test_duplicate_pack_id_fails_instead_of_shadowing_builtins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    builtin = Path(__file__).resolve().parents[2] / "src/cryptaloom/rules/packs"
    source = builtin / "crypto.api.python.pycryptodome.yaml"
    plugin = tmp_path / "plugins"
    plugin.mkdir()
    (plugin / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("CRYPTALOOM_RULE_PACKS", os.pathsep.join([str(plugin)]))
    with pytest.raises(RulePackError, match="loaded twice"):
        build_runtime_registry()
