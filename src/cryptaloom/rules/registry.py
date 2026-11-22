"""In-memory rule registry.

The registry is the single answer to "which rules exist, in which pack, at
which version". Scan results record the pack versions actually used, so a
finding can always be traced back to the rule text that produced it
(PROJECT_PLAN §8, §11.3).

Two invariants are enforced at construction:

* a ``rule_id`` appears at most once across all loaded packs - two packs
  defining the same id would make a finding ambiguous;
* a rule's ``language`` decides which detector may evaluate it, so a Python
  rule can never be matched by the C analyzer by accident.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from cryptaloom.core.config import env_value
from cryptaloom.core.enums import NOT_APPLICABLE, RuleType, SourceLanguage
from cryptaloom.core.models import (
    AlgorithmDefinition,
    LibraryDefinition,
    RuleDefinition,
    RulePack,
)
from cryptaloom.rules.loader import RulePackError, load_builtin_packs

#: Language rule inheritance. C++ may call any C API, so the C packs apply to
#: C++ sources; the reverse is not true.
_INHERITS_FROM: dict[SourceLanguage, tuple[SourceLanguage, ...]] = {
    SourceLanguage.CPP: (SourceLanguage.C,),
}


@dataclass(frozen=True, slots=True)
class RulePackSummary:
    """Display-friendly description of a loaded pack."""

    rule_pack_id: str
    rule_pack_version: str
    description: str | None
    rule_count: int
    languages: tuple[str, ...]


class RuleRegistry:
    """Index of every loaded rule, keyed by id and by language."""

    def __init__(self, packs: Iterable[RulePack]) -> None:
        self._packs = tuple(packs)
        self._rules: dict[str, RuleDefinition] = {}
        self._pack_of: dict[str, str] = {}
        self._by_language: dict[SourceLanguage, list[RuleDefinition]] = {}

        pack_ids: set[str] = set()
        for pack in self._packs:
            if pack.rule_pack_id in pack_ids:
                raise RulePackError(f"rule pack id {pack.rule_pack_id!r} is loaded twice")
            pack_ids.add(pack.rule_pack_id)
            for rule in pack.rules:
                if rule.rule_id in self._rules:
                    previous = self._pack_of[rule.rule_id]
                    raise RulePackError(
                        f"rule {rule.rule_id!r} is defined in both {previous!r} "
                        f"and {pack.rule_pack_id!r}"
                    )
                self._rules[rule.rule_id] = rule
                self._pack_of[rule.rule_id] = pack.rule_pack_id
                self._by_language.setdefault(rule.language, []).append(rule)

    # -- read-only views -------------------------------------------------
    @property
    def packs(self) -> tuple[RulePack, ...]:
        return self._packs

    @property
    def rules(self) -> tuple[RuleDefinition, ...]:
        return tuple(self._rules.values())

    def get(self, rule_id: str) -> RuleDefinition:
        try:
            return self._rules[rule_id]
        except KeyError:
            raise KeyError(f"unknown rule {rule_id!r}") from None

    def pack_id_for(self, rule_id: str) -> str:
        return self._pack_of[rule_id]

    def version_map(self) -> dict[str, str]:
        """Return ``{rule_pack_id: version}`` for the scan record."""
        return {pack.rule_pack_id: pack.rule_pack_version for pack in self._packs}

    def for_language(
        self, language: SourceLanguage, *, only_enabled: bool = True
    ) -> tuple[RuleDefinition, ...]:
        """Return the rules applicable to a source language.

        C++ inherits C rules: calling ``EVP_DigestSignInit`` or ``sm2_sign``
        from a ``.cpp`` file is the same C API, and a separate copy of every
        OpenSSL rule for C++ would drift out of sync with the C pack. The
        inheritance is one-directional - C never inherits C++ rules - and is
        recorded here rather than duplicated in each rule file.
        """
        wanted: tuple[SourceLanguage, ...] = (language, *_INHERITS_FROM.get(language, ()))
        collected: list[RuleDefinition] = []
        for candidate in wanted:
            collected.extend(self._by_language.get(candidate, ()))
        if only_enabled:
            collected = [rule for rule in collected if rule.enabled]
        return tuple(collected)

    def detection_rules(self, language: SourceLanguage) -> tuple[RuleDefinition, ...]:
        """Enabled ``api_detection`` rules for one language."""
        return tuple(
            rule for rule in self.for_language(language) if rule.rule_type is RuleType.API_DETECTION
        )

    # -- registries ------------------------------------------------------
    @property
    def algorithms(self) -> dict[str, AlgorithmDefinition]:
        """``{algorithm_id: entry}`` declared by ``algorithm_registry`` rules."""
        return {
            rule.algorithm_entry.algorithm_id: rule.algorithm_entry
            for rule in self.rules
            if rule.algorithm_entry is not None
        }

    @property
    def libraries(self) -> dict[str, LibraryDefinition]:
        """``{library_id: entry}`` declared by ``library`` rules."""
        return {
            rule.library_entry.library_id: rule.library_entry
            for rule in self.rules
            if rule.library_entry is not None
        }

    def unresolved_references(self) -> dict[str, list[str]]:
        """Detection rules that name an algorithm or library nobody declared.

        A typo in ``semantic.algorithm`` used to be invisible: the finding
        carried it verbatim and every downstream count inherited the mistake.
        The built-in packs are checked against the registry by a test; this
        accessor keeps the check usable for injected packs too.
        """
        algorithms = self.algorithms
        libraries = self.libraries
        unknown_algorithms: list[str] = []
        unknown_libraries: list[str] = []
        for rule in self.rules:
            if rule.rule_type is not RuleType.API_DETECTION:
                continue
            algorithm = rule.semantic.algorithm
            if (
                algorithm != "unknown"
                and algorithm != NOT_APPLICABLE
                and algorithm not in algorithms
            ):
                unknown_algorithms.append(f"{rule.rule_id}: {algorithm}")
            if rule.library is not None and rule.library not in libraries:
                unknown_libraries.append(f"{rule.rule_id}: {rule.library}")
        return {"algorithms": unknown_algorithms, "libraries": unknown_libraries}

    def summaries(self) -> list[RulePackSummary]:
        return [
            RulePackSummary(
                rule_pack_id=pack.rule_pack_id,
                rule_pack_version=pack.rule_pack_version,
                description=pack.description,
                rule_count=len(pack.rules),
                # Registry packs are language-neutral; listing "unknown" as a
                # language would read like a missing value rather than a fact.
                languages=tuple(
                    sorted(
                        {
                            rule.language.value
                            for rule in pack.rules
                            if rule.language is not SourceLanguage.UNKNOWN
                        }
                    )
                ),
            )
            for pack in self._packs
        ]

    def stats(self) -> dict[str, int]:
        rules = self.rules
        return {
            "packs": len(self._packs),
            "rules": len(rules),
            "enabled_rules": sum(1 for rule in rules if rule.enabled),
            "api_detection_rules": sum(
                1 for rule in rules if rule.rule_type is RuleType.API_DETECTION
            ),
            "algorithm_registry_rules": sum(
                1 for rule in rules if rule.rule_type is RuleType.ALGORITHM_REGISTRY
            ),
            "library_rules": sum(1 for rule in rules if rule.rule_type is RuleType.LIBRARY),
            "symbols": sum(len(rule.symbols) for rule in rules),
        }

    def __len__(self) -> int:
        return len(self._rules)


def build_builtin_registry() -> RuleRegistry:
    """Load every built-in pack into a registry."""
    return RuleRegistry(load_builtin_packs())


def build_runtime_registry() -> RuleRegistry:
    """Load built-ins plus optional local packs from ``CRYPTALOOM_RULE_PACKS``.

    The environment variable is an OS-path-separated list of directories.
    A plugin pack
    is ordinary YAML/JSON and is validated by the same Pydantic model, quality
    gate and duplicate-id checks as a built-in pack. Invalid or
    newer-than-this-engine packs fail startup instead of being partly applied.
    """
    packs = load_builtin_packs()
    raw = env_value(os.environ, "CRYPTALOOM_RULE_PACKS")
    if raw:
        for item in raw.split(os.pathsep):
            if not item.strip():
                continue
            directory = Path(item).expanduser()
            if not directory.is_dir():
                raise RulePackError(f"external rule pack directory not found: {directory}")
            packs.extend(load_builtin_packs(directory))
    return RuleRegistry(packs)
