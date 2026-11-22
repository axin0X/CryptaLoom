"""Load and validate rule packs.

Validation happens in two layers on purpose:

1. :class:`~cryptaloom.core.models.RulePack` (Pydantic) checks structure and
   the per-rule quality gate. It runs at runtime, so a malformed pack is
   rejected by the shipped product and not only by CI.
2. ``rules/_schema/rule-pack.schema.json`` is the published contract. Tests
   assert the two agree; the runtime does not depend on ``jsonschema``, which
   would add a dependency for no benefit once Pydantic already enforces it.

A pack whose ``min_engine_version`` is newer than this build is refused rather
than partially evaluated: silently ignoring fields an older engine does not
understand would produce finding sets that cannot be reproduced.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from cryptaloom import __version__
from cryptaloom.core.errors import ConfigurationError
from cryptaloom.core.models import RulePack

#: Directory shipped inside the package (``pip install`` gets these too).
BUILTIN_PACK_DIR = Path(__file__).resolve().parent / "packs"

_YAML_SUFFIXES = frozenset({".yaml", ".yml"})


class RulePackError(ConfigurationError):
    """A rule pack is malformed, contradictory or too new for this engine."""


def _version_tuple(value: str) -> tuple[int, int, int]:
    parts = value.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise RulePackError(f"not a semantic version: {value!r}")
    return int(parts[0]), int(parts[1]), int(parts[2])


def _read_document(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RulePackError(f"cannot read rule pack {path}: {exc}") from exc
    try:
        if path.suffix.lower() in _YAML_SUFFIXES:
            loaded = yaml.safe_load(text)
        elif path.suffix.lower() == ".json":
            loaded = json.loads(text)
        else:
            raise RulePackError(
                f"unsupported rule pack extension {path.suffix!r} (expected .yaml, .yml or .json)"
            )
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise RulePackError(f"{path.name}: not valid YAML/JSON: {exc}") from exc
    if not isinstance(loaded, dict):
        raise RulePackError(f"{path.name}: a rule pack must be a mapping at the top level")
    return loaded


def _format_validation_error(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'value'}: {error['msg']}"
        for error in exc.errors()
    )


def parse_rule_pack(data: dict[str, Any], *, origin: str = "<memory>") -> RulePack:
    """Validate ``data`` and return the parsed pack.

    Raises:
        RulePackError: on a schema violation, a duplicate rule id or a pack
            that requires a newer engine.
    """
    try:
        pack = RulePack.model_validate(data)
    except ValidationError as exc:
        raise RulePackError(f"{origin}: {_format_validation_error(exc)}") from exc

    if pack.min_engine_version is not None:
        required = _version_tuple(pack.min_engine_version)
        if required > _version_tuple(__version__):
            raise RulePackError(
                f"{origin}: pack requires engine >= {pack.min_engine_version}, "
                f"this build is {__version__}"
            )
    if not pack.rules:
        raise RulePackError(f"{origin}: pack {pack.rule_pack_id!r} contains no rules")
    return pack


def load_rule_pack(path: Path) -> RulePack:
    """Load one pack from a YAML or JSON file."""
    if not path.is_file():
        raise RulePackError(f"rule pack not found: {path}")
    return parse_rule_pack(_read_document(path), origin=path.name)


def load_builtin_packs(directory: Path | None = None) -> list[RulePack]:
    """Load every built-in pack, sorted by id for a stable evaluation order."""
    base = BUILTIN_PACK_DIR if directory is None else directory
    if not base.is_dir():
        raise RulePackError(f"built-in rule pack directory is missing: {base}")
    candidates = sorted(
        path
        for path in base.iterdir()
        if path.suffix.lower() in _YAML_SUFFIXES or path.suffix.lower() == ".json"
    )
    if not candidates:
        raise RulePackError(f"no rule packs found in {base}")
    packs = [load_rule_pack(path) for path in candidates]
    return sorted(packs, key=lambda pack: pack.rule_pack_id)
