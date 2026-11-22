"""Rule packs: loading, validation and the in-memory registry.

The rule pack is the unit of extension (PROJECT_PLAN §8). v0.3 ships built-in
packs under ``cryptaloom/rules/packs`` that travel inside the wheel, so a
plain ``pip install`` can detect and classify semantics without downloading
anything.
"""

from cryptaloom.rules.loader import (
    BUILTIN_PACK_DIR,
    RulePackError,
    load_builtin_packs,
    load_rule_pack,
    parse_rule_pack,
)
from cryptaloom.rules.registry import (
    RuleRegistry,
    build_builtin_registry,
    build_runtime_registry,
)

__all__ = [
    "BUILTIN_PACK_DIR",
    "RulePackError",
    "RuleRegistry",
    "build_builtin_registry",
    "build_runtime_registry",
    "load_builtin_packs",
    "load_rule_pack",
    "parse_rule_pack",
]
