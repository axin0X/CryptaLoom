"""Inventory and Crypto Asset Graph layer (v0.4).

This package parses dependency manifests, builds evidence-backed graph edges
and exposes graph queries. It deliberately does not evaluate PQC/Guomi policy
or render the visual graph; those are later stages.
"""

from __future__ import annotations

from cryptaloom.inventory.graph import GraphBuilder, GraphBuildResult
from cryptaloom.inventory.manifests import (
    DependencyRecord,
    ManifestParseResult,
    library_id_for_package,
    parse_manifest,
)
from cryptaloom.inventory.validation import GraphValidation, validate_graph

__all__ = [
    "DependencyRecord",
    "GraphBuildResult",
    "GraphBuilder",
    "GraphValidation",
    "ManifestParseResult",
    "library_id_for_package",
    "parse_manifest",
    "validate_graph",
]
