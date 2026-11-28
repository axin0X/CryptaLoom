"""Serializable symbol and call-site contracts for project-level analysis.

The detectors run in worker processes. Everything here is a plain dataclass of
strings, numbers and enums, so a :class:`FileSymbols` value crosses a process
boundary without carrying an AST or a Tree-sitter node.
"""

from __future__ import annotations

import hashlib
import re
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

JAVA_TRANSFORMATION_PARAMETERS: frozenset[str] = frozenset(
    {"transformation", "transformation_name", "cipher_transformation", "transformation_spec"}
)
_JAVA_PARAMETER_ALIASES: dict[str, str] = {
    "alg": "algorithm",
    "alg_name": "algorithm",
    "jca_alg": "algorithm",
    "jca_alg_name": "algorithm",
    "hash_alg": "algorithm",
    "jca_hash_alg": "algorithm",
    "hash_alg_name": "algorithm",
    "hash_algorithm": "algorithm",
    "jca_hash_algorithm": "algorithm",
    "cipher_name": "transformation",
    "transformation": "transformation",
    "transformation_name": "transformation",
    "cipher_transformation": "transformation",
    "transformation_spec": "transformation",
}
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _snake_case(name: str) -> str:
    return _CAMEL_BOUNDARY.sub("_", name).lower()


def parameter_field(parameter_name: str, language: SourceLanguage | None = None) -> str | None:
    """Map a parameter name to a propagation field, with Java aliases."""
    name = _snake_case(parameter_name) if language is SourceLanguage.JAVA else parameter_name
    if language is SourceLanguage.JAVA:
        alias = _JAVA_PARAMETER_ALIASES.get(name)
        if alias is not None:
            return alias
    return PROPAGATION_FIELDS.get(name)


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
        "nopadding",
        "pkcs5padding",
        "pkcs7padding",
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

#: Java/JCA spellings normalize to the same canonical values used by the
#: detectors. This is deliberately a closed alias table, not a general string
#: transformation: an unknown spelling still stays unknown.
_JAVA_ALGORITHM_ALIASES: dict[str, str] = {
    "sha_1": "sha1",
    "sha_224": "sha224",
    "sha_256": "sha256",
    "sha_384": "sha384",
    "sha_512": "sha512",
    "desede": "3des",
    "tripledes": "3des",
}
_JAVA_SIGNATURE_WITH = re.compile(r"sha(?:1|224|256|384|512)with(rsa|dsa|ecdsa)")
_JAVA_TRANSFORMATION_MODES = frozenset(
    {"ecb", "cbc", "ctr", "cfb", "ofb", "gcm", "ccm", "eax", "ocb", "siv", "xts", "wrap"}
)
_JAVA_TRANSFORMATION_PADDING_ALIASES: dict[str, str] = {
    "nopadding": "nopadding",
    "pkcs1padding": "pkcs1",
    "pkcs5padding": "pkcs5padding",
    "pkcs7padding": "pkcs7padding",
    "oaepwithsha_1andmgf1padding": "oaep",
    "oaepwithsha_256andmgf1padding": "oaep",
}
_JAVA_TRANSFORMATION_PADDING_VALUES = frozenset(
    {
        "pkcs1",
        "pkcs1v15",
        "pss",
        "oaep",
        "pkcs7",
        "iso7816",
        "nopadding",
        "pkcs5padding",
        "pkcs7padding",
    }
)


def _java_token(value: str) -> str:
    return value.strip().lower().replace("-", "_")


def _canonical_java_scalar(cleaned: str) -> str | None:
    """Map a normalized JCA token to a whitelisted propagation value."""
    alias = _JAVA_ALGORITHM_ALIASES.get(cleaned)
    if alias is not None:
        return alias
    signature = _JAVA_SIGNATURE_WITH.fullmatch(cleaned)
    if signature is not None:
        return signature.group(1)
    if cleaned in _ALLOWED_VALUES:
        return cleaned
    return None


def java_propagation_configuration(value: object) -> tuple[tuple[str, str], ...]:
    """Split a JCA transformation into safe, whitelisted configuration fields.

    ``AES/GCM/NoPadding`` becomes ``algorithm=aes``, ``mode=gcm`` and
    ``padding=nopadding``. Only canonical tokens are retained; if a component
    is not recognized it is omitted instead of being stored as free text.
    """
    if not isinstance(value, str):
        return ()
    raw = value.strip()
    parts = [part.strip() for part in raw.split("/")]
    if len(parts) < 2 or len(parts) > 3 or any(not part for part in parts):
        return ()
    algorithm = _canonical_java_scalar(_java_token(parts[0]))
    if algorithm is None:
        return ()
    fields: list[tuple[str, str]] = [("algorithm", algorithm)]
    mode = _java_token(parts[1])
    if mode in _JAVA_TRANSFORMATION_MODES:
        fields.append(("mode", mode))
    if len(parts) == 3:
        padding = _JAVA_TRANSFORMATION_PADDING_ALIASES.get(_java_token(parts[2]))
        if padding is None:
            token = _java_token(parts[2])
            if token in _JAVA_TRANSFORMATION_PADDING_VALUES:
                padding = token
        if padding is not None:
            fields.append(("padding", padding))
    return tuple(fields)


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
    #: Local variable (or ``this.field``) the call result is assigned to, when
    #: the extractor can prove a single static target. Used only to bind a
    #: receiver's later operations to this factory call's configuration.
    assigned_to: str | None = None
    #: True when the call is the direct expression of a ``return`` statement.
    is_return_value: bool = False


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
class FieldBridge:
    """A final instance field assigned directly from a constructor parameter.

    Recorded only for a class with a single constructor whose body contains
    ``this.field = parameter``. It lets a unique value proven for the
    constructor parameter flow into instance methods that read the field.
    """

    owner_name: str
    field_name: str
    parameter_name: str
    constructor_symbol_key: str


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
    field_bridges: tuple[FieldBridge, ...] = ()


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


def normalise_propagated_value(
    value: object, language: SourceLanguage | None = None
) -> str | int | None:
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
    if not 0 < len(cleaned) <= MAX_PROPAGATED_VALUE:
        return None
    if language is SourceLanguage.JAVA:
        return _canonical_java_scalar(cleaned)
    if cleaned in _ALLOWED_VALUES:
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
