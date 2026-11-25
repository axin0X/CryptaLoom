"""Python detector: ``ast`` based call matching with limited local tracking.

Why ``ast`` and not a regex or ``tokenize`` alone: a call node knows that it is
a call. ``# hashlib.md5(...)`` is a comment, ``"hashlib.md5"`` is a string
literal and ``def md5(...)`` is a definition - none of them produce an
``ast.Call``, so none of them can be reported as an API call.

v0.3 adds two provenance-preserving capabilities:

* import/namespace resolution still maps aliases to qualified symbols;
* a local variable assigned by a known key factory is tracked within one
  function scope. ``private_key = rsa.generate_private_key(...)`` followed by
  ``private_key.sign(...)`` becomes a precise RSA signing call with C3 evidence
  (``AST_CALL`` + ``DATA_FLOW``). If the variable is reassigned from anything
  else, the binding is invalidated instead of guessing.

The detector never infers a type from a variable name, an annotation, a
function parameter or a bare method name. Unknown receivers remain unknown.

Fallback: when the file does not parse, ``tokenize`` produces identifier-only
hits. They are marked ``degraded`` and pinned to C0 by the engine.
"""

from __future__ import annotations

import ast
import io
import tokenize
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from cryptaloom.core.enums import ArgumentKind
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.models import CallArgument, FileResult, Hit

#: Excerpts are stored as a digest, but the caller still needs a bounded string
#: to hash. One line, capped, never the whole file.
MAX_EXCERPT_CHARS = 200
MAX_ARGUMENT_CHARS = 160

#: Only constructors whose return type is certain are promoted to a pseudo
#: symbol. A function parameter or an arbitrary factory never enters this map.
_FACTORY_TARGETS: dict[str, str] = {
    "cryptography.hazmat.primitives.asymmetric.rsa.generate_private_key": (
        "crypto.rsa.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ec.generate_private_key": ("crypto.ec.private_key"),
    # v1.2 quality hardening: key objects whose methods carry a direction.
    "cryptography.hazmat.primitives.asymmetric.ed25519.Ed25519PrivateKey.generate": (
        "crypto.ed25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed25519.Ed25519PrivateKey.from_private_bytes": (
        "crypto.ed25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed25519.Ed25519PublicKey.from_public_bytes": (
        "crypto.ed25519.public_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x25519.X25519PrivateKey.generate": (
        "crypto.x25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x25519.X25519PrivateKey.from_private_bytes": (
        "crypto.x25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x25519.X25519PublicKey.from_public_bytes": (
        "crypto.x25519.public_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed448.Ed448PrivateKey.generate": (
        "crypto.ed448.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed448.Ed448PrivateKey.from_private_bytes": (
        "crypto.ed448.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed448.Ed448PublicKey.from_public_bytes": (
        "crypto.ed448.public_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x448.X448PrivateKey.generate": (
        "crypto.x448.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x448.X448PrivateKey.from_private_bytes": (
        "crypto.x448.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x448.X448PublicKey.from_public_bytes": (
        "crypto.x448.public_key"
    ),
    # AEAD objects: encrypt/decrypt direction is fixed by the method name.
    "cryptography.hazmat.primitives.ciphers.aead.AESGCM": "crypto.aesgcm.aead",
    "cryptography.hazmat.primitives.ciphers.aead.ChaCha20Poly1305": (
        "crypto.chacha20poly1305.aead"
    ),
    "cryptography.hazmat.primitives.ciphers.aead.AESSIV": "crypto.aessiv.aead",
    "cryptography.hazmat.primitives.ciphers.aead.AESCCM": "crypto.aesccm.aead",
    "cryptography.hazmat.primitives.ciphers.aead.AESOCB3": "crypto.aesocb3.aead",
    "cryptography.hazmat.primitives.ciphers.aead.AESGCMSIV": "crypto.aesgcmsiv.aead",
    "cryptography.fernet.Fernet": "crypto.fernet.cipher",
    # KDF instances: .derive() is the operation; the constructor only configures.
    "cryptography.hazmat.primitives.kdf.hkdf.HKDF": "crypto.hkdf.instance",
    "cryptography.hazmat.primitives.kdf.hkdf.HKDFExpand": "crypto.hkdfexpand.instance",
    "cryptography.hazmat.primitives.kdf.pbkdf2.PBKDF2HMAC": "crypto.pbkdf2hmac.instance",
    "cryptography.hazmat.primitives.kdf.concatkdf.ConcatKDFHash": "crypto.concatkdf.instance",
    "cryptography.hazmat.primitives.kdf.kbkdf.KBKDFHMAC": "crypto.kbkdf.instance",
    # Cipher instance: encryptor()/decryptor() fix the direction.
    "cryptography.hazmat.primitives.ciphers.Cipher": "crypto.cipher.instance",
    # PyCryptodome cipher objects.
    "Crypto.Cipher.AES.new": "crypto.pcd.aes.cipher",
    "Crypto.Cipher.ChaCha20_Poly1305.new": "crypto.pcd.chacha20poly1305.aead",
    # Certificate builders: fluent methods return the same builder, so a
    # receiver binding survives the chain; sign is the operation.
    "cryptography.x509.CertificateBuilder": "crypto.x509.certificate_builder",
    "OpenSSL.crypto.X509": "crypto.pyopenssl.x509",
}

#: Explicit type hints on function parameters/annotations that establish the
#: same object identity as a factory call. Only names whose runtime object is
#: proven by the annotation are listed; containers and unions are resolved only
#: when every alternative maps to the same target.
_ANNOTATION_TARGETS: dict[str, str] = {
    "cryptography.hazmat.primitives.asymmetric.rsa.RSAPrivateKey": "crypto.rsa.private_key",
    "cryptography.hazmat.primitives.asymmetric.rsa.RSAPublicKey": "crypto.rsa.public_key",
    "cryptography.hazmat.primitives.asymmetric.ec.EllipticCurvePrivateKey": (
        "crypto.ec.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ec.EllipticCurvePublicKey": "crypto.ec.public_key",
    "cryptography.hazmat.primitives.asymmetric.ed25519.Ed25519PrivateKey": (
        "crypto.ed25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed25519.Ed25519PublicKey": (
        "crypto.ed25519.public_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.ed448.Ed448PrivateKey": "crypto.ed448.private_key",
    "cryptography.hazmat.primitives.asymmetric.ed448.Ed448PublicKey": "crypto.ed448.public_key",
    "cryptography.hazmat.primitives.asymmetric.x25519.X25519PrivateKey": (
        "crypto.x25519.private_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x25519.X25519PublicKey": (
        "crypto.x25519.public_key"
    ),
    "cryptography.hazmat.primitives.asymmetric.x448.X448PrivateKey": "crypto.x448.private_key",
    "cryptography.hazmat.primitives.asymmetric.x448.X448PublicKey": "crypto.x448.public_key",
    "cryptography.x509.CertificateBuilder": "crypto.x509.certificate_builder",
    "cryptography.hazmat.primitives.ciphers.Cipher": "crypto.cipher.instance",
    "cryptography.hazmat.primitives.ciphers.aead.AESGCM": "crypto.aesgcm.aead",
    "cryptography.hazmat.primitives.ciphers.aead.ChaCha20Poly1305": (
        "crypto.chacha20poly1305.aead"
    ),
    "cryptography.fernet.Fernet": "crypto.fernet.cipher",
    "OpenSSL.crypto.X509": "crypto.pyopenssl.x509",
}

#: Method calls on a proven binding that produce another proven object. The
#: context (factory arguments) propagates so algorithm/curve stay provable.
_METHOD_TARGETS: dict[tuple[str, str], str] = {
    ("crypto.cipher.instance", "encryptor"): "crypto.cipher.encryptor",
    ("crypto.cipher.instance", "decryptor"): "crypto.cipher.decryptor",
    ("crypto.rsa.private_key", "public_key"): "crypto.rsa.public_key",
    ("crypto.ec.private_key", "public_key"): "crypto.ec.public_key",
    ("crypto.ed25519.private_key", "public_key"): "crypto.ed25519.public_key",
    ("crypto.x25519.private_key", "public_key"): "crypto.x25519.public_key",
    ("crypto.ed448.private_key", "public_key"): "crypto.ed448.public_key",
    ("crypto.x448.private_key", "public_key"): "crypto.x448.public_key",
    # CertificateBuilder methods return ``self``; keeping the target alive
    # across the fluent chain is what makes a later ``.sign`` provable.
    ("crypto.x509.certificate_builder", "subject_name"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "issuer_name"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "public_key"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "serial_number"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "not_valid_before"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "not_valid_after"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "add_extension"): "crypto.x509.certificate_builder",
    ("crypto.x509.certificate_builder", "sign"): "crypto.x509.certificate_builder.sign",
    ("crypto.pyopenssl.x509", "sign"): "crypto.pyopenssl.x509.sign",
}

#: Namespaces whose members may be passed as digest descriptors (for example
#: ``hmac.new(key, msg, hashlib.sha256)``). A bare reference to one of these
#: constructors is a real use of the algorithm even though it is not a call.
_REFERENCE_NAMESPACES: tuple[str, ...] = (
    "hashlib.",
    "cryptography.hazmat.primitives.hashes.",
    "Crypto.Hash.",
)


class _ImportTable:
    """Maps local aliases to fully qualified names."""

    def __init__(self) -> None:
        self._targets: dict[str, str] = {}
        self._ambiguous: set[str] = set()

    def bind(self, alias: str, target: str) -> None:
        if alias in self._ambiguous:
            return
        existing = self._targets.get(alias)
        if existing is not None and existing != target:
            # Two different imports under one name: stop guessing for this alias.
            self._ambiguous.add(alias)
            del self._targets[alias]
            return
        self._targets[alias] = target

    def resolve(self, name: str) -> str | None:
        if name in self._ambiguous:
            return None
        return self._targets.get(name, name)


@dataclass(frozen=True, slots=True)
class _Binding:
    target: str
    arguments: tuple[CallArgument, ...] = ()
    #: Innermost function range that owns the assignment. ``(0, 0)`` means the
    #: binding lives at module scope and is only valid where no local name
    #: shadows it.
    scope_start: int = 0
    scope_end: int = 0
    #: Invalidation bindings take effect only at/after their assignment line;
    #: 0 means the whole scope (factory bindings, legacy behaviour).
    valid_from: int = 0

    def contains(self, line: int) -> bool:
        if self.valid_from and line < self.valid_from:
            return False
        if self.scope_start == 0:
            return True
        return self.scope_start <= line <= self.scope_end


class _BindingTable:
    """Local assignments to proven crypto objects, scoped by line.

    The table keeps one entry per assignment scope instead of a single global
    slot. A factory binding in ``function_a`` must not turn a same-named
    parameter in ``function_b`` into a proven key; the old global table did
    exactly that.
    """

    def __init__(self) -> None:
        self._bindings: dict[str, list[_Binding]] = {}

    def bind(self, name: str, binding: _Binding) -> None:
        entries = self._bindings.setdefault(name, [])
        for existing in entries:
            if (
                existing.target == binding.target
                and existing.arguments == binding.arguments
                and existing.scope_start == binding.scope_start
                and existing.scope_end == binding.scope_end
                and existing.valid_from == binding.valid_from
            ):
                return
        entries.append(binding)

    def _narrowest(self, name: str, line: int) -> list[_Binding]:
        entries = [binding for binding in self._bindings.get(name, ()) if binding.contains(line)]
        if not entries:
            return []
        deepest = max(binding.scope_start for binding in entries)
        return [binding for binding in entries if binding.scope_start == deepest]

    def resolve(self, name: str, line: int, shadows: frozenset[str]) -> str | None:
        entries = self._narrowest(name, line)
        if not entries:
            return None
        if any(binding.target == "" for binding in entries):
            # A reassignment from an unprovable source invalidates the binding.
            return None
        if len({binding.target for binding in entries}) > 1:
            return None
        binding = entries[0]
        if binding.scope_start == 0 and name in shadows:
            # A module-level factory binding does not survive a local
            # re-definition or parameter of the same name.
            return None
        return binding.target

    def context(self, name: str, line: int, shadows: frozenset[str]) -> tuple[CallArgument, ...]:
        entries = self._narrowest(name, line)
        if not entries or any(binding.target == "" for binding in entries):
            return ()
        if len({binding.target for binding in entries}) > 1:
            return ()
        binding = entries[0]
        if binding.scope_start == 0 and name in shadows:
            return ()
        return binding.arguments


@dataclass(frozen=True, slots=True)
class _NameScope:
    start: int
    end: int
    names: frozenset[str]

    def contains(self, line: int) -> bool:
        return self.start <= line <= self.end

    @property
    def span(self) -> int:
        return self.end - self.start


class _ShadowModel:
    """Which names are locally bound at a given source line.

    Only names that shadow an import matter here: a function parameter,
    a local assignment, a nested ``def``/``class`` or a comprehension target
    with the same name as an imported module or function. The model is
    intentionally line-based: no control-flow or type inference is attempted.
    """

    def __init__(
        self, module_bindings: tuple[tuple[str, int], ...], scopes: tuple[_NameScope, ...]
    ) -> None:
        self._module = module_bindings
        self._scopes = scopes
        self._cache: dict[int, frozenset[str]] = {}

    def at(self, line: int) -> frozenset[str]:
        cached = self._cache.get(line)
        if cached is not None:
            return cached
        best: _NameScope | None = None
        containing: list[_NameScope] = []
        for scope in self._scopes:
            if not scope.contains(line):
                continue
            containing.append(scope)
            if best is None or scope.span < best.span:
                best = scope
        if best is None:
            # Module bindings take effect when the statement executes, so a
            # call above the rebinding still sees the imported name.
            result = frozenset(name for name, start in self._module if start <= line)
        else:
            # Inside a nested scope, a name bound in any enclosing scope also
            # hides the import. Module bindings are included because the
            # function may run after the rebinding; this is deliberately
            # conservative (it can only suppress, never invent, a hit).
            names = {name for scope in containing for name in scope.names}
            names.update(name for name, _ in self._module)
            result = frozenset(names)
        self._cache[line] = result
        return result

    def scope_at(self, line: int) -> tuple[int, int]:
        best: _NameScope | None = None
        for scope in self._scopes:
            if not scope.contains(line):
                continue
            if best is None or scope.span < best.span:
                best = scope
        return (0, 0) if best is None else (best.start, best.end)


def _target_names(target: ast.expr, out: set[str]) -> None:
    if isinstance(target, ast.Name):
        out.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for item in target.elts:
            _target_names(item, out)
    elif isinstance(target, ast.Starred):
        _target_names(target.value, out)


def _pattern_names(pattern: ast.pattern, out: set[str]) -> None:
    if isinstance(pattern, ast.MatchAs):
        if pattern.name:
            out.add(pattern.name)
        if pattern.pattern is not None:
            _pattern_names(pattern.pattern, out)
    elif isinstance(pattern, ast.MatchStar):
        if pattern.name:
            out.add(pattern.name)
    elif isinstance(pattern, ast.MatchMapping):
        if pattern.rest:
            out.add(pattern.rest)
        for item in pattern.patterns:
            _pattern_names(item, out)
    elif isinstance(pattern, ast.MatchSequence):
        for item in pattern.patterns:
            _pattern_names(item, out)
    elif isinstance(pattern, ast.MatchClass):
        for item in (*pattern.patterns, *pattern.kwd_patterns):
            _pattern_names(item, out)
    elif isinstance(pattern, ast.MatchOr):
        for item in pattern.patterns:
            _pattern_names(item, out)


def _walrus_names(node: ast.AST, out: set[str]) -> None:
    for child in ast.iter_child_nodes(node):
        if isinstance(
            child,
            (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp),
        ):
            # Their own targets are not bindings of the enclosing scope.
            continue
        if isinstance(child, ast.NamedExpr):
            _target_names(child.target, out)
        _walrus_names(child, out)


def _statement_names(statements: Sequence[ast.stmt]) -> frozenset[str]:
    """Names bound by statements in one scope, without entering nested scopes."""
    names: set[str] = set()

    def statement(node: ast.stmt) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            return
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _target_names(target, names)
            _walrus_names(node.value, names)
            return
        if isinstance(node, ast.AnnAssign):
            _target_names(node.target, names)
            if node.value is not None:
                _walrus_names(node.value, names)
            return
        if isinstance(node, ast.AugAssign):
            _target_names(node.target, names)
            _walrus_names(node.value, names)
            return
        if isinstance(node, (ast.For, ast.AsyncFor)):
            _target_names(node.target, names)
            _walrus_names(node.iter, names)
            for child in (*node.body, *node.orelse):
                statement(child)
            return
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for with_item in node.items:
                if with_item.optional_vars is not None:
                    _target_names(with_item.optional_vars, names)
                _walrus_names(with_item.context_expr, names)
            for child in node.body:
                statement(child)
            return
        if isinstance(node, (ast.Try, ast.TryStar)):
            for child in node.body:
                statement(child)
            for handler in node.handlers:
                if handler.name:
                    names.add(handler.name)
                for child in handler.body:
                    statement(child)
                if handler.type is not None:
                    _walrus_names(handler.type, names)
            for child in (*node.orelse, *node.finalbody):
                statement(child)
            return
        if isinstance(node, (ast.If, ast.While)):
            _walrus_names(node.test, names)
            for child in (*node.body, *node.orelse):
                statement(child)
            return
        if isinstance(node, ast.Match):
            _walrus_names(node.subject, names)
            for case in node.cases:
                _pattern_names(case.pattern, names)
                if case.guard is not None:
                    _walrus_names(case.guard, names)
                for item in case.body:
                    statement(item)
            return
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return
        _walrus_names(node, names)

    for node in statements:
        statement(node)
    return frozenset(names)


def _parameter_names(arguments: ast.arguments) -> frozenset[str]:
    names = {
        argument.arg
        for argument in (
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        )
    }
    if arguments.vararg is not None:
        names.add(arguments.vararg.arg)
    if arguments.kwarg is not None:
        names.add(arguments.kwarg.arg)
    return frozenset(names)


def _module_bindings(statements: Sequence[ast.stmt]) -> tuple[tuple[str, int], ...]:
    """Module-level names paired with the first line that may bind them.

    A module binding is visible only after its statement runs, unlike a
    function-local name which the compiler binds for the whole body. Keeping
    the line avoids suppressing a genuine call that appears *above* a later
    reassignment (``hashlib.md5(...)`` followed by ``hashlib = object()``).
    """
    found: dict[str, int] = {}

    def add(names: Iterable[str], line: int) -> None:
        for name in names:
            found.setdefault(name, line)

    def visit(node: ast.stmt) -> None:
        line = getattr(node, "lineno", 1)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            add((node.name,), line)
            return
        if isinstance(node, ast.Assign):
            for target in node.targets:
                names: set[str] = set()
                _target_names(target, names)
                add(names, line)
            walrus: set[str] = set()
            _walrus_names(node.value, walrus)
            add(walrus, line)
            return
        if isinstance(node, ast.AnnAssign):
            names = set()
            _target_names(node.target, names)
            add(names, line)
            if node.value is not None:
                walrus = set()
                _walrus_names(node.value, walrus)
                add(walrus, line)
            return
        if isinstance(node, ast.AugAssign):
            names = set()
            _target_names(node.target, names)
            add(names, line)
            return
        if isinstance(node, (ast.For, ast.AsyncFor)):
            names = set()
            _target_names(node.target, names)
            add(names, line)
            for child in (*node.body, *node.orelse):
                visit(child)
            return
        if isinstance(node, (ast.With, ast.AsyncWith)):
            names = set()
            for with_item in node.items:
                if with_item.optional_vars is not None:
                    _target_names(with_item.optional_vars, names)
            add(names, line)
            for child in node.body:
                visit(child)
            return
        if isinstance(node, (ast.Try, ast.TryStar)):
            for handler in node.handlers:
                if handler.name:
                    add((handler.name,), line)
                for child in handler.body:
                    visit(child)
            for child in (*node.body, *node.orelse, *node.finalbody):
                visit(child)
            return
        if isinstance(node, (ast.If, ast.While)):
            walrus = set()
            _walrus_names(node.test, walrus)
            add(walrus, line)
            for child in (*node.body, *node.orelse):
                visit(child)
            return
        if isinstance(node, ast.Match):
            for case in node.cases:
                names = set()
                _pattern_names(case.pattern, names)
                add(names, line)
                for child in case.body:
                    visit(child)
            return
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return
        names = set()
        _walrus_names(node, names)
        add(names, line)

    for node in statements:
        visit(node)
    return tuple(found.items())


def _collect_shadow_model(tree: ast.AST) -> _ShadowModel:
    scopes: list[_NameScope] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function_names = _parameter_names(node.args) | _statement_names(node.body)
            end = node.end_lineno or node.lineno
            scopes.append(_NameScope(node.lineno, end, function_names))
        elif isinstance(node, ast.Lambda):
            lambda_names: set[str] = set(_parameter_names(node.args))
            _walrus_names(node.body, lambda_names)
            end = node.end_lineno or node.lineno
            scopes.append(_NameScope(node.lineno, end, frozenset(lambda_names)))
        elif isinstance(node, ast.ClassDef):
            class_names = _statement_names(node.body)
            end = node.end_lineno or node.lineno
            scopes.append(_NameScope(node.lineno, end, class_names))
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            comprehension_names: set[str] = set()
            for generator in node.generators:
                _target_names(generator.target, comprehension_names)
            end = node.end_lineno or node.lineno
            scopes.append(_NameScope(node.lineno, end, frozenset(comprehension_names)))
    module = _module_bindings(tree.body) if isinstance(tree, ast.Module) else ()
    return _ShadowModel(module, tuple(scopes))


def _collect_scope_spans(tree: ast.AST) -> tuple[tuple[int, int, str], ...]:
    """Return ``(start, end, dotted name)`` for every function and class.

    A call is attributed to the innermost span containing its line. This gives
    the asset inventory a line-shift-stable identity without inventing type
    information from variable names.
    """
    spans: list[tuple[int, int, str]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}.{child.name}" if prefix else child.name
                spans.append(
                    (child.lineno, getattr(child, "end_lineno", None) or child.lineno, name)
                )
                visit(child, name)
            else:
                visit(child, prefix)

    visit(tree, "")
    return tuple(spans)


def _scope_at(spans: tuple[tuple[int, int, str], ...], line: int) -> str | None:
    containing = [span for span in spans if span[0] <= line <= span[1]]
    if not containing:
        return None
    # The shortest span is the innermost function/class: Class.method, not Class.
    return min(containing, key=lambda span: span[1] - span[0])[2]


def _collect_imports(tree: ast.AST) -> _ImportTable:
    table = _ImportTable()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    table.bind(alias.asname, alias.name)
                else:
                    root = alias.name.split(".", 1)[0]
                    table.bind(root, root)
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module is None:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                table.bind(local, f"{node.module}.{alias.name}")
    return table


def _qualify(
    node: ast.expr,
    table: _ImportTable,
    bindings: _BindingTable | None = None,
    shadows: frozenset[str] = frozenset(),
    line: int | None = None,
) -> str | None:
    """Return the dotted name for an expression, or ``None`` if not static."""
    parts: list[str] = []
    current: ast.expr = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return None
    name = current.id
    position = line if line is not None else getattr(node, "lineno", 1)
    bound = bindings.resolve(name, position, shadows) if bindings is not None else None
    if bound is None and name in shadows:
        return None
    parts.append(bound if bound is not None else (table.resolve(name) or name))
    return ".".join(reversed(parts))


def _literal_value(node: ast.expr) -> tuple[bool, str | int | float | bool | None]:
    try:
        value = ast.literal_eval(node)
    except ValueError, TypeError, SyntaxError, MemoryError, RecursionError:
        return False, None
    if isinstance(value, (bytes, bytearray)):
        return True, f"bytes:len={len(value)}"
    if isinstance(value, str):
        if len(value) > 64:
            return True, f"str:len={len(value)}"
        return True, value
    if isinstance(value, (int, float, bool)):
        return True, value
    return False, None


def _argument_text(node: ast.expr) -> str:
    try:
        rendered = ast.unparse(node)
    except Exception:  # pragma: no cover - defensive for unusual AST versions
        rendered = type(node).__name__
    return rendered[:MAX_ARGUMENT_CHARS]


def _nested_args(
    node: ast.Call,
    table: _ImportTable,
    bindings: _BindingTable | None,
    shadows: frozenset[str],
    depth: int,
) -> tuple[CallArgument, ...]:
    return _call_arguments(node, table, bindings, shadows, depth + 1) if depth < 2 else ()


def _call_arguments(
    call: ast.Call,
    table: _ImportTable,
    bindings: _BindingTable | None = None,
    shadows: frozenset[str] = frozenset(),
    depth: int = 0,
) -> tuple[CallArgument, ...]:
    args: list[CallArgument] = []
    for position, node in enumerate(call.args):
        ok, value = _literal_value(node)
        if ok:
            kind = ArgumentKind.LITERAL
        elif isinstance(node, ast.Call):
            kind = ArgumentKind.NESTED_CALL
            value = None
        elif isinstance(node, ast.Attribute):
            kind = ArgumentKind.CONSTANT
            value = None
        elif isinstance(node, ast.Name):
            kind = ArgumentKind.NAME
            value = None
        else:
            kind = ArgumentKind.EXPRESSION
            value = None
        nested_call = node if isinstance(node, ast.Call) else None
        args.append(
            CallArgument(
                position=position,
                kind=kind,
                text=_argument_text(node),
                value=value,
                qualified=_qualify(
                    nested_call.func,
                    table,
                    bindings,
                    shadows,
                    getattr(nested_call, "lineno", None),
                )
                if nested_call is not None
                else None,
                nested=_nested_args(nested_call, table, bindings, shadows, depth)
                if nested_call is not None
                else (),
            )
        )
    for keyword in call.keywords:
        if keyword.arg is None:
            continue
        node = keyword.value
        ok, value = _literal_value(node)
        kind = (
            ArgumentKind.LITERAL
            if ok
            else ArgumentKind.NESTED_CALL
            if isinstance(node, ast.Call)
            else ArgumentKind.CONSTANT
            if isinstance(node, ast.Attribute)
            else ArgumentKind.NAME
            if isinstance(node, ast.Name)
            else ArgumentKind.EXPRESSION
        )
        if not ok:
            value = None
        nested_call = node if isinstance(node, ast.Call) else None
        args.append(
            CallArgument(
                position=-1,
                kind=kind,
                text=_argument_text(node),
                value=value,
                qualified=_qualify(
                    nested_call.func,
                    table,
                    bindings,
                    shadows,
                    getattr(nested_call, "lineno", None),
                )
                if nested_call is not None
                else None,
                keyword=keyword.arg,
                nested=_nested_args(nested_call, table, bindings, shadows, depth)
                if nested_call is not None
                else (),
            )
        )
    return tuple(args)


def _resolve_expr_target(
    node: ast.expr,
    table: _ImportTable,
    bindings: _BindingTable,
    shadows: frozenset[str],
    line: int,
    depth: int = 0,
) -> tuple[str | None, tuple[CallArgument, ...]]:
    """Resolve a receiver expression to a proven crypto object target.

    This follows the object dependency chain used by CryptoPyt/CogniCrypt:
    ``x509.CertificateBuilder()`` establishes the object, fluent methods return
    the same object, and ``builder.sign`` is only a signing call because the
    receiver is that builder. The walk is bounded and only follows factory and
    method targets declared in the two maps above; arbitrary calls stay
    unknown instead of being guessed from a variable or method name.
    """
    if depth >= 12:
        return None, ()
    if isinstance(node, ast.Name):
        resolved = bindings.resolve(node.id, line, shadows)
        return resolved, bindings.context(node.id, line, shadows)
    if isinstance(node, ast.Call):
        qualified = _qualify(node.func, table, bindings, shadows, line)
        factory = _FACTORY_TARGETS.get(qualified or "")
        if factory is not None:
            return factory, _call_arguments(node, table, bindings, shadows)
        if isinstance(node.func, ast.Attribute):
            receiver_target, context = _resolve_expr_target(
                node.func.value, table, bindings, shadows, line, depth + 1
            )
            mapped = _METHOD_TARGETS.get((receiver_target or "", node.func.attr))
            if mapped is not None:
                return mapped, context
    return None, ()


def _annotation_target(
    node: ast.expr,
    table: _ImportTable,
    bindings: _BindingTable | None,
    shadows: frozenset[str],
    line: int,
    depth: int = 0,
) -> str | None:
    """Resolve an explicit type annotation to a proven crypto object target."""
    if depth < 2 and isinstance(node, ast.Subscript):
        origin = _qualify(node.value, table, bindings, shadows, line)
        if origin in {"typing.Optional", "typing.Union", "typing.Annotated"}:
            elements = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            if origin == "typing.Annotated" and elements:
                elements = elements[:1]
            targets = {
                target
                for element in elements
                if (
                    target := _annotation_target(element, table, bindings, shadows, line, depth + 1)
                )
            }
            # Every alternative must name the same object; a union of RSA/EC
            # keys proves neither and must not make a `.sign` call confirmed.
            return targets.pop() if len(targets) == 1 else None
    qualified = _qualify(node, table, bindings, shadows, line)
    return _ANNOTATION_TARGETS.get(qualified or "")


def _collect_bindings(tree: ast.AST, table: _ImportTable, shadows: _ShadowModel) -> _BindingTable:
    """Track only assignments whose source is statically provable."""
    bindings = _BindingTable()
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        scope = shadows.scope_at(function.lineno)
        if scope == (0, 0):
            continue
        for argument in (
            *function.args.posonlyargs,
            *function.args.args,
            *function.args.kwonlyargs,
        ):
            parameter_target = (
                _annotation_target(
                    argument.annotation,
                    table,
                    bindings,
                    shadows.at(function.lineno),
                    function.lineno,
                )
                if argument.annotation is not None
                else None
            )
            # A parameter with no provable annotation still occupies its name
            # in this function, so an outer binding of the same name must not
            # leak into the function body.
            bindings.bind(argument.arg, _Binding(parameter_target or "", (), *scope))
    assignments = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        or (isinstance(node, ast.AnnAssign) and node.value is not None)
    ]
    assignments.sort(key=lambda node: getattr(node, "lineno", 0))
    for node in assignments:
        call = node.value
        line = getattr(node, "lineno", 1)
        local_shadows = shadows.at(line)
        target: str | None = None
        context: tuple[CallArgument, ...] = ()
        if isinstance(call, ast.Call):
            qualified = _qualify(call.func, table, bindings, local_shadows, line)
            if qualified is not None and qualified in _FACTORY_TARGETS:
                target = _FACTORY_TARGETS[qualified]
                context = _call_arguments(call, table, bindings, local_shadows)
            elif qualified == "getattr" and len(call.args) >= 2:
                # ``factory = getattr(hashlib, name)``: only the hashlib
                # module is recognised. A literal name resolves to that
                # constructor; a dynamic name stays a candidate-level
                # dispatch clue, never a guess.
                module = _qualify(call.args[0], table, bindings, local_shadows, line)
                if module == "hashlib":
                    ok, value = _literal_value(call.args[1])
                    if ok and isinstance(value, str) and value.isidentifier():
                        target = f"hashlib.{value}"
                    else:
                        target = "crypto.hashlib.dynamic"
            elif isinstance(call.func, ast.Attribute):
                # ``enc = Cipher(...).encryptor()`` and fluent builders:
                # follow the receiver chain instead of only inspecting one
                # inline factory call. Unknown receivers remain unbound.
                receiver_target, receiver_context = _resolve_expr_target(
                    call.func.value,
                    table,
                    bindings,
                    local_shadows,
                    line,
                )
                mapped = _METHOD_TARGETS.get((receiver_target or "", call.func.attr))
                if mapped is not None:
                    target = mapped
                    context = receiver_context
        names: list[str] = []
        if isinstance(node, ast.Assign):
            names = [item.id for item in node.targets if isinstance(item, ast.Name)]
        elif isinstance(node.target, ast.Name):
            names = [node.target.id]
        scope_start, scope_end = shadows.scope_at(line)
        for name in names:
            if target is not None:
                bindings.bind(name, _Binding(target, context, scope_start, scope_end))
            elif name in bindings._bindings:
                # Reassignment from anything unprovable invalidates the earlier
                # binding from this line onward, instead of letting it leak
                # past the assignment line.
                bindings.bind(name, _Binding("", (), scope_start, scope_end, line))
    return bindings


def _line_excerpt(lines: Sequence[str], line_number: int) -> str:
    excerpt = lines[line_number - 1].strip() if 1 <= line_number <= len(lines) else ""
    return excerpt[:MAX_EXCERPT_CHARS]


def _token_qualified_names(text: str) -> list[tuple[str, int]]:
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except tokenize.TokenError, IndentationError, SyntaxError:
        return []

    results: list[tuple[str, int]] = []
    buffer: list[tuple[str, int]] = []

    def flush() -> None:
        if not buffer:
            return
        if len(buffer) % 2 == 1:
            names = [value for index, (value, _) in enumerate(buffer) if index % 2 == 0]
            separators_ok = all(
                value == "." for index, (value, _) in enumerate(buffer) if index % 2 == 1
            )
            if separators_ok:
                results.append((".".join(names), buffer[0][1]))
        buffer.clear()

    for token in tokens:
        is_dot = token.type == tokenize.OP and token.string == "." and bool(buffer)
        if token.type == tokenize.NAME or is_dot:
            buffer.append((token.string, token.start[0]))
        else:
            flush()
    flush()
    return results


def _index_by_symbol(rules: Iterable[RuleDefinition]) -> dict[str, RuleDefinition]:
    by_symbol: dict[str, RuleDefinition] = {}
    for candidate in rules:
        for symbol in candidate.symbols:
            by_symbol.setdefault(symbol, candidate)
    return by_symbol


def _degraded_hits(text: str, rules: Iterable[RuleDefinition], reason: str) -> list[Hit]:
    by_symbol = _index_by_symbol(rules)
    lines = text.splitlines()
    hits: list[Hit] = []
    seen: set[tuple[str, str, int]] = set()
    for name, line in _token_qualified_names(text):
        matched = by_symbol.get(name)
        if matched is None:
            continue
        key = (matched.rule_id, name, line)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            Hit(
                rule_id=matched.rule_id,
                symbol=name,
                line_start=line,
                line_end=line,
                excerpt=_line_excerpt(lines, line),
                degraded=True,
                degraded_reason=reason,
            )
        )
    return hits


def detect_python(text: str, rules: Sequence[RuleDefinition]) -> FileResult:
    """Analyse ``text`` and return the rule hits it contains."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        reason = f"文件未能解析（{type(exc).__name__}），以下命中仅来自标识符记号"
        degraded = _degraded_hits(text, rules, reason)
        detail = getattr(exc, "msg", str(exc))
        line = getattr(exc, "lineno", None)
        location = f"line {line}: " if line else ""
        return FileResult(
            hits=degraded,
            parse_ok=False,
            parse_error=f"{location}{detail}",
            error_count=1,
            notes=[reason] if degraded else [],
        )

    table = _collect_imports(tree)
    shadow_model = _collect_shadow_model(tree)
    scope_spans = _collect_scope_spans(tree)
    bindings = _collect_bindings(tree, table, shadow_model)
    by_symbol = _index_by_symbol(rules)
    lines = text.splitlines()
    hits: list[Hit] = []
    seen_references: set[tuple[int, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        shadows = shadow_model.at(node.lineno)
        qualified = _qualify(node.func, table, bindings, shadows, node.lineno)
        matched = by_symbol.get(qualified) if qualified is not None else None
        receiver = None
        context: tuple[CallArgument, ...] = ()
        if matched is None and isinstance(node.func, ast.Attribute):
            # ``HKDF(...).derive(...)`` / ``AESGCM(key).encrypt(...)`` and
            # multi-stage fluent builders: resolve the receiver expression
            # first, then look up the operation symbol. Unknown receivers stay
            # unknown instead of being guessed from a method name.
            inner_target, inner_context = _resolve_expr_target(
                node.func.value,
                table,
                bindings,
                shadows,
                node.lineno,
            )
            pseudo = f"{inner_target}.{node.func.attr}" if inner_target else None
            matched = by_symbol.get(pseudo) if pseudo is not None else None
            if matched is not None:
                qualified = pseudo
                context = inner_context
        if matched is None or qualified is None:
            continue
        line_start = node.lineno
        line_end = getattr(node, "end_lineno", None) or line_start
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            receiver = node.func.value.id
            context = bindings.context(receiver, node.lineno, shadows)
        hits.append(
            Hit(
                rule_id=matched.rule_id,
                symbol=qualified,
                line_start=line_start,
                line_end=line_end,
                excerpt=_line_excerpt(lines, line_start),
                arguments=_call_arguments(node, table, bindings, shadows),
                receiver=receiver,
                context=context,
                scope=_scope_at(scope_spans, line_start),
            )
        )
        # Digest descriptors passed as arguments (``hmac.new(k, m, hashlib.sha256)``)
        # are real uses of the constructor even though they are not calls. Only
        # the digest namespaces qualify; a nested call is already its own hit.
        for arg_node in (*node.args, *(kw.value for kw in node.keywords)):
            if not isinstance(arg_node, (ast.Attribute, ast.Name)):
                continue
            ref_qual = _qualify(arg_node, table, bindings, shadows, arg_node.lineno)
            if ref_qual is None or not ref_qual.startswith(_REFERENCE_NAMESPACES):
                continue
            ref_rule = by_symbol.get(ref_qual)
            if ref_rule is None:
                continue
            ref_line = arg_node.lineno
            ref_key = (ref_line, ref_qual)
            if ref_key in seen_references:
                continue
            seen_references.add(ref_key)
            hits.append(
                Hit(
                    rule_id=ref_rule.rule_id,
                    symbol=ref_qual,
                    line_start=ref_line,
                    line_end=getattr(arg_node, "end_lineno", None) or ref_line,
                    excerpt=_line_excerpt(lines, ref_line),
                    reference=True,
                    scope=_scope_at(scope_spans, ref_line),
                )
            )
    hits.sort(key=lambda hit: (hit.line_start, hit.rule_id, hit.symbol))
    return FileResult(hits=hits)
