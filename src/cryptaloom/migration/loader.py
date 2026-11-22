"""Strict loader for the curated dual-target planning rule pack."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from cryptaloom import __version__
from cryptaloom.core.errors import ConfigurationError
from cryptaloom.migration.models import MigrationRulePack

BUILTIN_MIGRATION_PACK = Path(__file__).resolve().parent / "packs" / "dual-target.yaml"


class MigrationRulePackError(ConfigurationError):
    pass


def _version_tuple(value: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in value.split("."))  # type: ignore[return-value]


def parse_migration_pack(data: dict[str, Any], *, origin: str = "<memory>") -> MigrationRulePack:
    try:
        pack = MigrationRulePack.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'value'}: {error['msg']}"
            for error in exc.errors()
        )
        raise MigrationRulePackError(f"{origin}: {details}") from exc
    if _version_tuple(pack.min_engine_version) > _version_tuple(__version__):
        raise MigrationRulePackError(
            f"{origin}: pack requires engine >= {pack.min_engine_version}; "
            f"this build is {__version__}"
        )
    return pack


def load_migration_pack(path: Path = BUILTIN_MIGRATION_PACK) -> MigrationRulePack:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MigrationRulePackError(f"cannot read migration rule pack {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise MigrationRulePackError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(loaded, dict):
        raise MigrationRulePackError(f"{path.name}: migration pack must be a mapping")
    return parse_migration_pack(loaded, origin=path.name)
