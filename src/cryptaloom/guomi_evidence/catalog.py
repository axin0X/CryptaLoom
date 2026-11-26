"""Load and validate the v1.6 standard catalog and evidence mapping packs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from cryptaloom.core.errors import ConfigurationError
from cryptaloom.guomi_evidence.models import (
    GuomiEvidenceError,
    GuomiEvidenceMapping,
    GuomiStandardCatalog,
)
from cryptaloom.policies.guomi.loader import load_guomi_pack

PACK_DIR = Path(__file__).resolve().parent / "packs"
BUILTIN_STANDARD_CATALOG = PACK_DIR / "standards.yaml"
BUILTIN_EVIDENCE_MAPPING = PACK_DIR / "mapping.yaml"


class GuomiEvidencePackError(ConfigurationError):
    """The standard catalog or mapping pack is invalid."""


def _load_yaml(path: Path, label: str) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise GuomiEvidencePackError(f"cannot read {label} {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise GuomiEvidencePackError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(loaded, dict):
        raise GuomiEvidencePackError(f"{path.name}: {label} must be a mapping")
    return loaded


def _validation_message(exc: ValidationError, origin: str) -> str:
    details = "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'value'}: {error['msg']}"
        for error in exc.errors()
    )
    return f"{origin}: {details}"


def parse_standard_catalog(
    data: dict[str, Any], *, origin: str = "<memory>"
) -> GuomiStandardCatalog:
    try:
        return GuomiStandardCatalog.model_validate(data)
    except ValidationError as exc:
        raise GuomiEvidencePackError(_validation_message(exc, origin)) from exc


def load_standard_catalog(
    path: Path = BUILTIN_STANDARD_CATALOG,
) -> GuomiStandardCatalog:
    return parse_standard_catalog(_load_yaml(path, "standard catalog"), origin=path.name)


def _validate_mapping(
    mapping: GuomiEvidenceMapping,
    catalog: GuomiStandardCatalog,
) -> None:
    requirements = catalog.entry(mapping.requirements_standard_id)
    if requirements.role != "requirements":
        raise GuomiEvidencePackError(
            f"{mapping.mapping_id}: "
            f"{mapping.requirements_standard_id} is not a requirements standard"
        )
    for standard_id in mapping.assessment_standard_ids:
        entry = catalog.entry(standard_id)
        if entry.role != "testing":
            raise GuomiEvidencePackError(
                f"{mapping.mapping_id}: {standard_id} is not a testing standard"
            )
    for standard_id in mapping.process_standard_ids:
        entry = catalog.entry(standard_id)
        if entry.role != "process":
            raise GuomiEvidencePackError(
                f"{mapping.mapping_id}: {standard_id} is not a process standard"
            )

    levels = {clause.level for control in mapping.controls for clause in control.clauses}
    if levels != set(mapping.supported_levels):
        raise GuomiEvidencePackError(
            f"{mapping.mapping_id}: supported_levels {mapping.supported_levels} "
            f"do not match control clause levels {sorted(levels)}"
        )

    pack = load_guomi_pack()
    algorithms = {item.algorithm_id: item for item in pack.algorithms}
    for control in mapping.controls:
        for selector in control.selectors:
            if selector.kind != "asset":
                continue
            for algorithm_id in selector.algorithms:
                algorithm = algorithms.get(algorithm_id)
                if algorithm is None:
                    raise GuomiEvidencePackError(
                        f"{control.control_id}: unknown Guomi algorithm {algorithm_id!r}"
                    )
                missing = {
                    usage
                    for usage in selector.usages
                    if usage not in {item.value for item in algorithm.usages}
                }
                if missing:
                    raise GuomiEvidencePackError(
                        f"{control.control_id}: algorithm {algorithm_id!r} "
                        f"does not declare usages {sorted(missing)}"
                    )


def parse_evidence_mapping(
    data: dict[str, Any],
    *,
    catalog: GuomiStandardCatalog | None = None,
    origin: str = "<memory>",
) -> GuomiEvidenceMapping:
    try:
        mapping = GuomiEvidenceMapping.model_validate(data)
    except ValidationError as exc:
        raise GuomiEvidencePackError(_validation_message(exc, origin)) from exc
    effective_catalog = catalog if catalog is not None else load_standard_catalog()
    try:
        _validate_mapping(mapping, effective_catalog)
    except GuomiEvidenceError as exc:
        raise GuomiEvidencePackError(f"{origin}: {exc}") from exc
    return mapping


def load_evidence_mapping(
    path: Path = BUILTIN_EVIDENCE_MAPPING,
    *,
    catalog: GuomiStandardCatalog | None = None,
) -> GuomiEvidenceMapping:
    return parse_evidence_mapping(
        _load_yaml(path, "evidence mapping"),
        catalog=catalog,
        origin=path.name,
    )
