"""Serializable symbol and call-site contracts for project-level analysis.

The detectors run in worker processes. Everything here is a plain dataclass of
strings, numbers and enums, so a :class:`FileSymbols` value crosses a process
boundary without carrying an AST or a Tree-sitter node.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.core.ids import stable_id

__all__ = [
    "CallSiteRecord",
    "FileSymbols",
    "FlowFact",
    "ImportRecord",
    "ParameterRecord",
    "ResolutionStatus",
    "SymbolIndex",
    "SymbolKind",
    "SymbolRecord",
    "normalise_path",
    "signature_fingerprint",
]

MAX_CALLEE_EXPRESSION = 200
MAX_PROPAGATED_VALUE = 64


class SymbolKind(StrEnum):
    FUNCTION = "function"
    METHOD = "method"
    CONSTRUCTOR = "constructor"
    CLASS_METHOD = "class_method"
    STATIC_METHOD = "static_method"


class ResolutionStatus(StrEnum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"
    EXTERNAL = "external"


class FlowStatus(StrEnum):
    UNIQUE = "unique"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"
    TRUNCATED = "truncated"


#: Parameter names whose literal values may cross a call boundary. The set is
#: deliberately small: these are configuration identifiers, never key material.
PROPAGATION_FIELDS: dict[str, str] = {
    "algorithm": "algorithm",
    "algo": "algorithm",
    "digest": "digest",
    "hash_name": "digest",
    "hash_algorithm": "digest",
    "curve": "curve",
    "curve_name": "curve",
    "padding": "padding",
    "mode": "mode",
    "key_size": "key_size",
    "key_length": "key_length",
    "bits": "key_size",
}

#: Safe scalar strings accepted for propagation. A value not present here is
#: treated as unknown rather than stored as arbitrary user text.
_ALLOWED_VALUES: frozenset[str] = frozenset(
    {
        "sha1",
        "sha224",
        "sha256",
        "sha384",
        "sha512",
        "sha3_224",
        "sha3_256",
        "sha3_384",
        "sha3_512",
        "sm3",
        "md5",
        "aes",
        "sm4",
        "des",
        "3des",
        "rsa",
        "dsa",
        "ecdsa",
        "ed25519",
        "ed448",
        "sm2",
        "ecdh",
        "x25519",
        "x448",
        "mlkem",
        "ml-kem",
        "kyber",
        "ml-dsa",
        "dilithium",
        "slh-dsa",
        "sphincs",
        "secp256r1",
        "secp384r1",
        "secp521r1",
        "prime256v1",
        "p-256",
        "p-384",
        "p-521",
        "secp256k1",
        "sm2p256v1",
        "pkcs1",
        "pkcs1v15",
        "pss",
        "oaep",
        "pkcs7",
        "iso7816",
        "cbc",
        "ecb",
        "ctr",
        "cfb",
        "ofb",
        "gcm",
        "ccm",
        "eax",
        "ocb",
        "siv",
        "xts",
        "wrap",
        "kw",
        "kws",
        "raw",
    }
)


def normalise_path(path: str) -> str:
    """Return a root-relative POSIX path with a single leading component rule."""
    value = path.replace("\\", "/").strip()
    while value.startswith("./"):
        value = value[2:]
    return value.lstrip("/")


def signature_fingerprint(
    name: str, parameters: tuple[ParameterRecord, ...], return_type: str | None
) -> str:
    """Hash a normalised signature; parameter *names* are included deliberately.

    Two overloads can share types but differ in names; Python callers bind by
    name, Java callers by position. Both are stable inputs, so including names
    keeps the fingerprint deterministic without claiming language-level
    overload rules the parser has not proven.
    """
    parts = [name, "", "" if return_type is None else return_type]
    for parameter in parameters:
        parts.extend(
            [
                parameter.name,
                parameter.type_hint or "",
                parameter.default_kind or "",
                parameter.kind,
            ]
        )
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()
    return digest[:16]


@dataclass(frozen=True, slots=True)
class ParameterRecord:
    name: str
    position: int
    type_hint: str | None = None
    default_kind: str | None = None
    kind: str = "positional"


@dataclass(frozen=True, slots=True)
class ImportRecord:
    """One import statement, retained only as a resolution hint."""

    module: str
    name: str | None = None
    alias: str | None = None
    level: int = 0
    wildcard: bool = False
    static: bool = False


@dataclass(frozen=True, slots=True)
class SymbolRecord:
    symbol_key: str
    language: SourceLanguage
    symbol_kind: SymbolKind
    name: str
    qualified_name: str
    path: str
    line_start: int
    line_end: int
    parameters: tuple[ParameterRecord, ...] = ()
    return_type: str | None = None
    parent_symbol_key: str | None = None
    owner_name: str | None = None
    signature_fingerprint: str = ""
    resolution_hints: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    #: False for a prototype without a body. Calls never resolve to these.
    has_body: bool = True

    @property
    def parameter_count(self) -> int:
        return len(self.parameters)


@dataclass(frozen=True, slots=True)
class CallSiteRecord:
    callsite_key: str
    path: str
    line_start: int
    line_end: int
    caller_symbol_key: str | None
    callee_expression: str
    receiver_type_hint: str | None
    arguments: tuple[Any, ...]
    call_kind: str
    resolution_status: ResolutionStatus = ResolutionStatus.UNRESOLVED
    target_symbol_key: str | None = None
    candidate_symbol_keys: tuple[str, ...] = ()
    resolution_reason: str = "not_resolved"
    evidence_type: str = "CALL_GRAPH"


@dataclass(frozen=True, slots=True)
class FlowFact:
    fact_key: str
    field: str
    callee_symbol_key: str
    parameter_name: str
    value: str | int | None
    source_callsite_key: str
    depth: int
    status: FlowStatus = FlowStatus.UNIQUE
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FileSymbols:
    """Everything one file contributes to the project-level index."""

    path: str
    language: SourceLanguage
    module_name: str
    package: str
    symbols: tuple[SymbolRecord, ...] = ()
    calls: tuple[CallSiteRecord, ...] = ()
    imports: tuple[ImportRecord, ...] = ()
    limitations: tuple[str, ...] = ()


def symbol_key(
    language: SourceLanguage,
    path: str,
    qualified_name: str,
    fingerprint: str,
    ordinal: int,
) -> str:
    return stable_id(
        "sym", language.value, normalise_path(path), qualified_name, fingerprint, str(ordinal)
    )


def callsite_key(
    path: str,
    line: int,
    caller: str | None,
    expression: str,
    ordinal: int,
) -> str:
    return stable_id(
        "call",
        normalise_path(path),
        str(line),
        caller or "",
        expression[:MAX_CALLEE_EXPRESSION],
        str(ordinal),
    )


def fact_key(field_name: str, callee: str, parameter: str, source_callsite: str) -> str:
    return stable_id("flow", field_name, callee, parameter, source_callsite)


def normalise_propagated_value(value: object) -> str | int | None:
    """Return a whitelisted configuration scalar, or ``None`` when unsafe."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        if 0 <= value <= 8192:
            return value
        return None
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower().replace("-", "_")
    if 0 < len(cleaned) <= MAX_PROPAGATED_VALUE and cleaned in _ALLOWED_VALUES:
        return cleaned
    return None


class SymbolIndex:
    """Deterministic lookup structure over every file's declarations."""

    def __init__(self, files: list[FileSymbols]) -> None:
        self.files = {file.path: file for file in files}
        self.modules: dict[str, str] = {}
        self.by_key: dict[str, SymbolRecord] = {}
        self.by_file: dict[str, list[SymbolRecord]] = {}
        self.by_name: dict[tuple[SourceLanguage, str], list[SymbolRecord]] = {}
        self.by_qualified: dict[tuple[SourceLanguage, str], list[SymbolRecord]] = {}
        self.by_owner: dict[tuple[SourceLanguage, str, str], list[SymbolRecord]] = {}
        for file in files:
            self.modules.setdefault(file.module_name, file.path)
            for symbol in file.symbols:
                self.by_key[symbol.symbol_key] = symbol
                self.by_file.setdefault(symbol.path, []).append(symbol)
                self.by_name.setdefault((symbol.language, symbol.name), []).append(symbol)
                self.by_qualified.setdefault((symbol.language, symbol.qualified_name), []).append(
                    symbol
                )
                if symbol.owner_name:
                    self.by_owner.setdefault(
                        (symbol.language, symbol.owner_name, symbol.name), []
                    ).append(symbol)

    def get(self, key: str) -> SymbolRecord | None:
        return self.by_key.get(key)

    def symbols_in(self, path: str) -> list[SymbolRecord]:
        return self.by_file.get(path, [])

    def named(self, language: SourceLanguage, name: str) -> list[SymbolRecord]:
        return self.by_name.get((language, name), [])

    def qualified(self, language: SourceLanguage, name: str) -> list[SymbolRecord]:
        return self.by_qualified.get((language, name), [])

    def methods(self, language: SourceLanguage, owner: str, name: str) -> list[SymbolRecord]:
        return self.by_owner.get((language, owner, name), [])

    def enclosing(self, path: str, line: int) -> SymbolRecord | None:
        containing = [
            symbol
            for symbol in self.symbols_in(path)
            if symbol.line_start <= line <= symbol.line_end
        ]
        if not containing:
            return None
        return min(containing, key=lambda symbol: symbol.line_end - symbol.line_start)
