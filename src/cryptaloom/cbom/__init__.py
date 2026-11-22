"""CycloneDX 1.7 CBOM export (read-only derived output).

The internal report payload remains the single source of truth; this package
only derives a standard BOM from it. See ``docs/architecture/cbom-mapping.md``
and ADR-0018 for the field contract and version decision.
"""

from cryptaloom.cbom.adapter import CbomExport, CbomWarning, build_cbom
from cryptaloom.cbom.mapping import SPEC_VERSION
from cryptaloom.cbom.validate import (
    CbomSchemaError,
    SchemaProvenance,
    schema_provenance,
    validate_cbom,
    validation_errors,
)

__all__ = [
    "SPEC_VERSION",
    "CbomExport",
    "CbomSchemaError",
    "CbomWarning",
    "SchemaProvenance",
    "build_cbom",
    "schema_provenance",
    "validate_cbom",
    "validation_errors",
]
