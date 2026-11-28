"""Controlled vocabularies shared by every CryptaLoom layer.

The enums in this module are intentionally data-only. They encode the
distinctions: evidence strength,
finding status, review workflow, evidence provenance and scan lifecycle are
separate dimensions and must never be collapsed into a single "risk" number.
"""

from __future__ import annotations

from enum import StrEnum


class ConfidenceLevel(StrEnum):
    """How strongly collected evidence supports a finding.

    Confidence describes *evidence strength*, not algorithmic strength, not
    risk and not compliance. ``C4`` means "observed or validated in the stated
    scenario", never "proven for the whole system".
    """

    C0 = "C0"
    C1 = "C1"
    C2 = "C2"
    C3 = "C3"
    C4 = "C4"

    @property
    def rank(self) -> int:
        """Numeric rank (0-4) for ordering and threshold comparisons."""
        return int(self.value[1])


class FindingStatus(StrEnum):
    """What kind of fact the finding currently represents."""

    CANDIDATE = "candidate"
    CONFIRMED_STATIC = "confirmed_static"
    CONFIGURED = "configured"
    RUNTIME_OBSERVED = "runtime_observed"
    TEST_VALIDATED = "test_validated"
    UNKNOWN = "unknown"
    SUPPRESSED = "suppressed"

    @property
    def allowed_confidence(self) -> frozenset[ConfidenceLevel]:
        """Confidence levels that are meaningful for this status.

        A text-only clue must not be reported as a confirmed call, and an
        unvalidated finding must not claim ``test_validated``.
        """
        return _STATUS_CONFIDENCE[self]


_STATUS_CONFIDENCE: dict[FindingStatus, frozenset[ConfidenceLevel]] = {
    FindingStatus.CANDIDATE: frozenset(
        {ConfidenceLevel.C0, ConfidenceLevel.C1, ConfidenceLevel.C2}
    ),
    FindingStatus.CONFIRMED_STATIC: frozenset({ConfidenceLevel.C2, ConfidenceLevel.C3}),
    FindingStatus.CONFIGURED: frozenset(
        {ConfidenceLevel.C1, ConfidenceLevel.C2, ConfidenceLevel.C3}
    ),
    FindingStatus.RUNTIME_OBSERVED: frozenset({ConfidenceLevel.C3, ConfidenceLevel.C4}),
    FindingStatus.TEST_VALIDATED: frozenset({ConfidenceLevel.C4}),
    FindingStatus.UNKNOWN: frozenset({ConfidenceLevel.C0, ConfidenceLevel.C1}),
    # Suppression is a workflow decision; it does not upgrade or downgrade evidence.
    FindingStatus.SUPPRESSED: frozenset(ConfidenceLevel),
}


class ReviewStatus(StrEnum):
    """Human review workflow state."""

    UNREVIEWED = "unreviewed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    NEEDS_REVIEW = "needs_review"


class EvidenceType(StrEnum):
    """Provenance of a single piece of evidence."""

    SOURCE_TEXT = "SOURCE_TEXT"
    AST_CALL = "AST_CALL"
    #: A declaration read from parsed source; it proves the symbol exists but
    #: says nothing about runtime execution.
    AST_DECLARATION = "AST_DECLARATION"
    TYPE_REFERENCE = "TYPE_REFERENCE"
    IMPORT_REFERENCE = "IMPORT_REFERENCE"
    CALL_GRAPH = "CALL_GRAPH"
    DATA_FLOW = "DATA_FLOW"
    DEPENDENCY_MANIFEST = "DEPENDENCY_MANIFEST"
    BINARY_SYMBOL = "BINARY_SYMBOL"
    #: A call decoded from JVM class-file bytecode, not from Java source.
    #: Kept separate from AST_CALL so a bytecode observation cannot be
    #: mistaken for a source-level parse or silently inherit its confidence.
    BYTECODE_CALL = "BYTECODE_CALL"
    CONFIGURATION = "CONFIGURATION"
    CERTIFICATE = "CERTIFICATE"
    NETWORK_PROBE = "NETWORK_PROBE"
    RUNTIME_TRACE = "RUNTIME_TRACE"
    TEST_RESULT = "TEST_RESULT"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class UsageType(StrEnum):
    """Cryptographic usage semantics.

    ``UNKNOWN`` is a first-class answer: guessing a purpose from a variable
    name or a comment is forbidden.
    """

    DIGITAL_SIGNATURE = "digital_signature"
    SIGNATURE_VERIFICATION = "signature_verification"
    PUBLIC_KEY_ENCRYPTION = "public_key_encryption"
    PUBLIC_KEY_DECRYPTION = "public_key_decryption"
    KEY_EXCHANGE = "key_exchange"
    KEY_GENERATION = "key_generation"
    KEY_ENCAPSULATION = "key_encapsulation"
    SYMMETRIC_ENCRYPTION = "symmetric_encryption"
    SYMMETRIC_DECRYPTION = "symmetric_decryption"
    MESSAGE_DIGEST = "message_digest"
    MAC = "mac"
    AEAD = "aead"
    KDF = "kdf"
    RANDOM = "random"
    CERTIFICATE = "certificate"
    PROTOCOL = "protocol"
    UNKNOWN = "unknown"

    @property
    def operation_type(self) -> OperationType:
        """The normalised operation category for this usage."""
        return _USAGE_OPERATIONS[self]


class OperationType(StrEnum):
    """Normalised operation categories used by the semantic layer.

    ``UsageType`` keeps the finer-grained inventory vocabulary (for example
    ``digital_signature`` versus ``signature_verification``). This enum is the
    unified operation axis clients can group by: ``sign``, ``verify``,
    ``encrypt``, ``decrypt`` and so on. ``UNKNOWN`` is an answer, never a
    fallback guess derived from a variable name or a comment.

    ``CONFIGURATION`` exists because a constructor is not the operation it
    configures. ``padding.PSS(...)`` or ``AESGCM(...)`` only builds a parameter
    object; recording it as ``sign`` or ``encrypt`` would invent an execution
    that the source does not contain.
    """

    SIGN = "sign"
    VERIFY = "verify"
    ENCRYPT = "encrypt"
    DECRYPT = "decrypt"
    KEY_EXCHANGE = "key_exchange"
    KEY_GENERATION = "key_generation"
    KEY_ENCAPSULATION = "key_encapsulation"
    HASH = "hash"
    MAC = "mac"
    KDF = "kdf"
    RANDOM = "random"
    CERTIFICATE = "certificate"
    PROTOCOL = "protocol"
    CONFIGURATION = "configuration"
    UNKNOWN = "unknown"


#: Reserved algorithm value for APIs that do not select a concrete algorithm.
#:
#: This is deliberately not ``unknown``: an entropy source or a TLS context
#: has no algorithm field at all, so "not applicable" is a resolved answer
#: rather than a missing fact. Consumers may display it as-is; it never enters
#: ``unknown_fields`` and does not force ``needs_review``.
NOT_APPLICABLE = "not_applicable"


_USAGE_OPERATIONS: dict[UsageType, OperationType] = {
    UsageType.DIGITAL_SIGNATURE: OperationType.SIGN,
    UsageType.SIGNATURE_VERIFICATION: OperationType.VERIFY,
    UsageType.PUBLIC_KEY_ENCRYPTION: OperationType.ENCRYPT,
    UsageType.PUBLIC_KEY_DECRYPTION: OperationType.DECRYPT,
    UsageType.KEY_EXCHANGE: OperationType.KEY_EXCHANGE,
    UsageType.KEY_GENERATION: OperationType.KEY_GENERATION,
    UsageType.KEY_ENCAPSULATION: OperationType.KEY_ENCAPSULATION,
    UsageType.SYMMETRIC_ENCRYPTION: OperationType.ENCRYPT,
    UsageType.SYMMETRIC_DECRYPTION: OperationType.DECRYPT,
    UsageType.MESSAGE_DIGEST: OperationType.HASH,
    UsageType.MAC: OperationType.MAC,
    UsageType.AEAD: OperationType.ENCRYPT,
    UsageType.KDF: OperationType.KDF,
    UsageType.RANDOM: OperationType.RANDOM,
    UsageType.CERTIFICATE: OperationType.CERTIFICATE,
    UsageType.PROTOCOL: OperationType.PROTOCOL,
    UsageType.UNKNOWN: OperationType.UNKNOWN,
}


class ArgumentKind(StrEnum):
    """What an extracted call argument actually is.

    Keeping provenance beside the value is what lets a semantic rule say
    "literal SHA-256" versus "a variable that might be anything". A value never
    silently changes its kind just because its text happens to look familiar.
    """

    LITERAL = "literal"
    NESTED_CALL = "nested_call"
    CONSTANT = "constant"
    NAME = "name"
    EXPRESSION = "expression"
    OMITTED = "omitted"
    UNKNOWN = "unknown"


class ScanStatus(StrEnum):
    """Lifecycle of a scan run."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in _TERMINAL_SCAN_STATUSES


_TERMINAL_SCAN_STATUSES = frozenset(
    {
        ScanStatus.COMPLETED,
        ScanStatus.PARTIAL,
        ScanStatus.FAILED,
        ScanStatus.CANCELLED,
    }
)


class SourceLanguage(StrEnum):
    """Languages the platform intends to analyse.

    Only ``PYTHON`` and ``C``/``CPP`` are scheduled for the first discovery
    milestone; the rest are listed so inventories do not need a schema change.
    """

    PYTHON = "python"
    C = "c"
    CPP = "cpp"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    GO = "go"
    RUST = "rust"
    UNKNOWN = "unknown"


class DependencyKind(StrEnum):
    """How a dependency is present in the project."""

    DIRECT = "direct"
    TRANSITIVE = "transitive"
    STATIC_LINK = "static_link"
    UNKNOWN = "unknown"


class PolicyProfile(StrEnum):
    """Independent assessment targets.

    PQC and Guomi share the asset model but never share conclusions; the
    combined profile exists only to compare two independent results.
    """

    PQC = "pqc"
    GUOMI = "guomi"
    PQC_AND_GUOMI = "pqc+guomi"


class ValidationStatus(StrEnum):
    """Outcome of a validation run."""

    NOT_STARTED = "not_started"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    PARTIAL = "partial"
    NOT_APPLICABLE = "not_applicable"


class RuleType(StrEnum):
    """Kind of rule stored in a versioned rule pack."""

    API_DETECTION = "api_detection"
    ALGORITHM_REGISTRY = "algorithm_registry"
    LIBRARY = "library"
    PROTOCOL = "protocol"
    POLICY = "policy"


class GraphNodeKind(StrEnum):
    """Node kinds in the Crypto Asset Graph.

    The graph keeps *evidence artefacts* separate from assets: a package is a
    dependency, an API is a callable surface, and an algorithm node is only
    created when a confirmed call names one. A declared dependency must never
    manufacture an algorithm node.
    """

    PROJECT = "project"
    MODULE = "module"
    SOURCE_FILE = "source_file"
    #: A parsed function, method or constructor declaration. The node carries
    #: a stable symbol key, not a line number.
    FUNCTION = "function"
    PACKAGE = "package"
    LIBRARY = "library"
    API = "api"
    ALGORITHM = "algorithm"
    #: One concrete call site. Multiple observations of the same call site
    #: collapse into one asset; unlike an API node, it carries asset_id so the
    #: UI can open the exact evidence drawer.
    ASSET = "asset"
    # Reserved for runtime protocol evidence, which is not collected yet.
    PROTOCOL = "protocol"


class GraphRelation(StrEnum):
    """Typed edges; each relation has a different evidential meaning.

    ``DEPENDS_ON`` means the manifest declares a package. ``LINK_HINT`` means
    a build file names a link target. Neither is ``CALLS_API``: only a parsed,
    confirmed call site can create the latter.
    """

    CONTAINS = "contains"
    DEPENDS_ON = "depends_on"
    LINK_HINT = "link_hint"
    PROVIDES_LIBRARY = "provides_library"
    CALLS_API = "calls_api"
    USES_LIBRARY = "uses_library"
    IMPLEMENTS_ALGORITHM = "implements_algorithm"
    #: Source file -> function declaration, backed by parsed source only.
    DEFINES = "defines"
    #: Function -> function direct call, only when the resolver proved one target.
    CALLS_FUNCTION = "calls_function"
    #: Function -> function whitelisted crypto configuration fact.
    PROPAGATES_CRYPTO_CONTEXT = "propagates_crypto_context"
    #: Function contains a call site that produced the linked crypto asset.
    USES_ASSET = "uses_asset"


class MatchKind(StrEnum):
    """How a rule's ``symbols`` are compared against parsed source.

    The distinction exists to stop the engine from ever falling back to a
    substring search: widening a rule to raise a hit count is forbidden.
    the hit count.

    ``QUALIFIED_CALL``
        ``symbols`` are fully qualified call names (``hashlib.md5``). The
        Python detector resolves ``import`` aliases before comparing, so
        ``from hashlib import md5 as m; m()`` matches ``hashlib.md5`` while a
        local ``md5`` function does not.
    ``CALL``
        ``symbols`` are bare call names as written at the call site
        (``EVP_DigestSignInit``). Valid for C/C++ only: those APIs have no
        module namespace, and a bare name plus a call expression is a real
        symbol reference.
    ``TYPE_REFERENCE``
        ``symbols`` are C++ type names as written in a declaration
        (``Botan::AutoSeeded_RNG``, ``CryptoPP::SHA256``). C++ libraries expose
        much of their API as types and templates rather than free functions,
        so a declaration is the only provable reference. This is a C1
        configuration clue, not a call: the detector never claims the object
        was constructed or the operation executed. C++ only.
    ``JAVA_METHOD``
        ``symbols`` are ``SimpleType.method`` (``Signature.getInstance``,
        ``Cipher.doFinal``) or ``SimpleType.<init>``. The Java adapter resolves
        imports, declared local/parameter/field types and local factory returns
        before matching; it never scans bare method names. Java only.
    """

    QUALIFIED_CALL = "qualified_call"
    CALL = "call"
    TYPE_REFERENCE = "type_reference"
    JAVA_METHOD = "java_method"
