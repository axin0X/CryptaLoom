"""Offline local validation against the vendored official CycloneDX 1.7 schema.

The schema files are pinned to the CycloneDX/specification **tag 1.7.2**
(2026-09-17) and shipped inside the package, so validation never needs the
network (ADR-0018). The 1.7 schema is JSON Schema draft-07 and references
``cryptography-defs.schema.json`` relatively; both resources are registered in
a ``referencing.Registry`` under their official cyclonedx.org base URIs.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft7Validator
from referencing import Registry, Resource

#: Official base URIs used to resolve the relative ``$ref`` between the two files.
_BOM_URI = "https://cyclonedx.org/schema/bom-1.7.schema.json"
_CRYPTO_DEFS_URI = "https://cyclonedx.org/schema/cryptography-defs.schema.json"

SCHEMA_TAG = "1.7.2"
SCHEMA_SPEC_VERSION = "1.7"
SCHEMA_SOURCE = "https://github.com/CycloneDX/specification/tree/1.7.2/schema"

#: SHA-256 of the vendored files at pin time (verified by unit test).
SCHEMA_SHA256 = {
    "bom-1.7.schema.json": "73308edec3ab2d38bfffd993e96a042b594314143b6971a6e9ed98bbb6bd76ce",
    "cryptography-defs.schema.json": "027b059a729a06d591bac79a584ef04f83fc32d91a826fdba6ad3c98a10e5b44",  # noqa: E501
}


class CbomSchemaError(ValueError):
    """The derived BOM does not conform to the pinned official schema."""

    def __init__(self, errors: list[dict[str, str]]) -> None:
        self.errors = errors
        detail = "; ".join(f"{error['path']}: {error['message']}" for error in errors[:5])
        super().__init__(
            f"CBOM failed CycloneDX {SCHEMA_SPEC_VERSION} schema validation "
            f"(schema tag {SCHEMA_TAG}): {detail}"
        )


@dataclass(frozen=True)
class SchemaProvenance:
    spec_version: str
    schema_tag: str
    source: str
    sha256: dict[str, str]


def schema_provenance() -> SchemaProvenance:
    return SchemaProvenance(
        spec_version=SCHEMA_SPEC_VERSION,
        schema_tag=SCHEMA_TAG,
        source=SCHEMA_SOURCE,
        sha256=dict(SCHEMA_SHA256),
    )


def _read_schema(name: str) -> dict[str, Any]:
    text = resources.files("cryptaloom.cbom").joinpath("schema", name).read_text(encoding="utf-8")
    schema: dict[str, Any] = json.loads(text)
    return schema


@lru_cache(maxsize=1)
def _validator() -> Draft7Validator:
    bom_schema = _read_schema("bom-1.7.schema.json")
    crypto_defs = _read_schema("cryptography-defs.schema.json")
    registry: Registry = Registry().with_resources(
        [
            (_BOM_URI, Resource.from_contents(bom_schema)),
            (_CRYPTO_DEFS_URI, Resource.from_contents(crypto_defs)),
        ]
    )
    return Draft7Validator(bom_schema, registry=registry)


def validation_errors(bom: dict[str, Any]) -> list[dict[str, str]]:
    """All schema violations as ``{path, message}`` (JSON Pointer paths)."""
    errors = []
    for error in sorted(_validator().iter_errors(bom), key=lambda err: list(err.absolute_path)):
        path = "/" + "/".join(str(part) for part in error.absolute_path)
        errors.append({"path": path, "message": error.message})
    return errors


def validate_cbom(bom: dict[str, Any]) -> None:
    """Raise :class:`CbomSchemaError` when the BOM is invalid; no-op otherwise."""
    errors = validation_errors(bom)
    if errors:
        raise CbomSchemaError(errors)


def verify_vendored_integrity() -> bool:
    """True when the shipped schema files still match their pinned SHA-256."""
    for name, expected in SCHEMA_SHA256.items():
        data = resources.files("cryptaloom.cbom").joinpath("schema", name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            return False
    return True
