"""C / C++ detector built on Tree-sitter.

Tree-sitter parses both languages with an error-tolerant concrete syntax tree,
which is why it is used here instead of hand-written scanning: a call is a
``call_expression`` node, and a comment or a string literal is a different node
type entirely. Text inside ``/* EVP_DigestSignInit(...) */`` and
``"EVP_DigestSignInit"`` therefore cannot be reported as a call.

v0.3 keeps the complete call node so the semantic layer can inspect the exact
arguments: ``EVP_sha256()`` is a nested call, ``RSA_PKCS1_OAEP_PADDING`` is a
constant and a variable is only a name. It never evaluates expressions or
expands macros.

v0.3 hardening adds a deliberately narrow preprocessor layer:

* calls inside a constant-disabled ``#if 0`` branch are dropped, because they
  are not compiled into the program; ``#else``/``#elif`` branches are kept;
* other conditions (``#ifdef``, ``#if FEATURE``) are treated as active because
  the configuration is unknown, so recall is never traded for a guess;
* crypto-relevant ``#include`` targets are recorded as provenance hints on
  every hit. They do not upgrade a bare symbol into a library-attributed call.

What this deliberately does **not** do:

* no general macro expansion: only a function-like macro defined in the same
  file whose body is a single call to a known symbol (no ``#``/``##``, no
  literals, single level) is expanded; object-like aliases such as
  ``#define SIGN sm2_sign`` remain a miss;
* no type resolution, so ``p->sign()`` is not attributed to any library.

v1.2 quality hardening adds two provable recoveries, each recorded as a
provenance limitation on the hit:

* the narrow function-like macro expansion described above;
* a local function pointer assigned from a known symbol (``digest_fn fn =
  EVP_Digest; fn(...)``); reassignment from anything else invalidates it.

The one preprocessing step added for real C++ headers is deliberately narrow:
declaration export markers such as ``class Foundation_API Exception``,
``Data_API std::ostream& operator<<``, ``__declspec(dllexport)`` and
``POCO_DEPRECATED("...")`` are blanked in the parse view. They are ABI markers,
not calls; blanking keeps line numbers and columns while letting tree-sitter
see the declaration underneath. Crypto macros themselves are still not
expanded.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import tree_sitter_c
import tree_sitter_cpp
from tree_sitter import Language, Node, Parser

from cryptaloom.core.enums import ArgumentKind, MatchKind, SourceLanguage
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.models import CallArgument, FileResult, Hit

MAX_EXCERPT_CHARS = 200
MAX_ARGUMENT_CHARS = 160

_INCLUDE_RE = re.compile(r"^\s*#\s*include\s*(?:<([^>]+)>|\"([^\"]+)\")")
_LOCAL_INCLUDE_RE = re.compile(r"^\s*#\s*include\s*\"([^\"]+)\"")
_DIRECTIVE_RE = re.compile(r"^\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)$")

#: ABI export/deprecation annotations. These are declaration markers rather
#: than calls. The patterns are applied per line and skipped on preprocessor
#: lines, because ``#define Foundation_API ...`` is a macro definition, not a
#: declaration to normalise.
_EXPORT_API_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:_API|_EXPORT|_EXPORT_ATTR)\b(?!\s*\()")
_DECLSPEC_RE = re.compile(r"__declspec\s*\(\s*(?:dllexport|dllimport)\s*\)")
_VISIBILITY_RE = re.compile(
    r"__attribute__\s*\(\s*\(\s*visibility\s*\(\s*[\"']default[\"']\s*\)\s*\)\s*\)"
)
_DEPRECATED_RE = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_]*_DEPRECATED[A-Za-z0-9_]*\b"
    r"(?:\s*\(\s*(?:\"[^\"]*\"|'[^']*')\s*\))?"
)
_ATTRIBUTE_MACRO_RE = re.compile(
    r"\b(?!(?:FILE|WIN32_FILE|INUSE)_ATTRIBUTE_)[A-Z][A-Z0-9_]*(?:"
    r"_NODISCARD(?:_CTOR)?|_ATTRIBUTE_[A-Z0-9_]+|_EXP_DEFN|_NORETURN|_NOEXCEPT"
    r"|_NO_VTABLE|_FORCE_INLINE|_STATIC_CONSTEXPR|_FUTURE_EXPLICIT|_FN_ISA_[A-Z0-9_]+"
    r")\b"
)
_LOWERCASE_DECL_MARKER_RE = re.compile(
    r"\b(?:__owur|ossl_unused|__unused|__maybe_unused|__always_inline|__noinline|__packed|__aligned|__vector)\b"
)
_DECL_QUALIFIER_RE = re.compile(r"\b(?:WOLFSSL_LOCAL|WOLFSSL_CALLBACKS|CRYPTOPP_DLL)\b")
_FUNCTION_STYLE_EXPORT_RE = re.compile(
    r"\b[A-Z][A-Z0-9_]*(?:_PUBLIC_API|_FFI_EXPORT)\s*\(\s*[0-9][0-9,\s]*\)"
)
_ALIGNMENT_MACRO_RE = re.compile(r"\b(?:XALIGNED|[A-Z][A-Z0-9_]*_ALIGN_DATA)\s*\([^;\n]*\)")
_FUNCTION_STYLE_ATTRIBUTE_RE = re.compile(r"\b[A-Z][A-Z0-9_]*_EARLY_INIT\s*\(\s*[0-9][0-9,\s]*\)")
_STANDALONE_DECLARATION_MACRO_RE = re.compile(
    r"^[ \t]*(?:"
    r"[A-Za-z_][A-Za-z0-9_]*(?:"
    r"_APP_MAIN|_SERVER_MAIN|_IMPLEMENT_EXCEPTION|_DECLARE_EXCEPTION|_EXPORT_CLASS"
    r"|_DEPRECATED_HEADER|_ENUM_DUMMY_LAST_ELEMENT|_INTERNAL_HEADER|_DEFINE_NAME_STRING"
    r")"
    r"|REFERENCEOBJECT|CppUnitMain|REMOTING_SPECIALIZE_SERVER_HELPER"
    r")\s*\([^;\n]*\)[ \t]*(?://.*)?$"
)
_STANDALONE_BARE_DECLARATION_MACRO_RE = re.compile(
    r"^[ \t]*(?:NON_EMPTY_TRANSLATION_UNIT|OSSL_FIPS_IND_DECLARE)[ \t]*$"
)
_NAMESPACE_CALL_BEGIN_RE = re.compile(
    r"^([ \t]*)(?:[A-Z][A-Z0-9_]*_)?NAMESPACE_BEGIN"
    r"(?:[ \t]*\(\s*([A-Za-z_][A-Za-z0-9_:]*)\s*\))?"
)
_NAMESPACE_CALL_END_RE = re.compile(
    r"^[ \t]*(?:[A-Z][A-Z0-9_]*_)?NAMESPACE_END"
    r"(?:[ \t]*\(\s*[A-Za-z_][A-Za-z0-9_:]*\s*\))?[ \t]*$"
)
_USING_NAMESPACE_CALL_RE = re.compile(
    r"^([ \t]*)USING_NAMESPACE\s*\(\s*([A-Za-z_][A-Za-z0-9_:]*)\s*\)[ \t]*$"
)
_EXTERN_C_BEGIN_RE = re.compile(r"^[ \t]*EXTERN_C_BEGIN[ \t]*$", re.MULTILINE)
_EXTERN_C_END_RE = re.compile(r"^[ \t]*EXTERN_C_END[ \t]*$", re.MULTILINE)
_EXTERN_TEMPLATE_RE = re.compile(
    r"^[ \t]*extern[ \t]+template[ \t]+class[ \t]+[^;\n]+;",
    re.MULTILINE,
)
_BEGIN_NAMESPACE_RE = re.compile(r"^[ \t]*[A-Za-z_][A-Za-z0-9_]*_BEGIN_NAMESPACE[ \t]*$")
_END_NAMESPACE_RE = re.compile(r"^[ \t]*[A-Za-z_][A-Za-z0-9_]*_END_NAMESPACE[ \t]*$")
_NAMESPACE_ALIAS_RE = re.compile(
    r"^([ \t]*)namespace[ \t]+([A-Za-z_][A-Za-z0-9_]*)::[A-Za-z_][A-Za-z0-9_:]*[ \t]*\{"
)
_CALLING_CONVENTION_RE = re.compile(
    r"\b(?:__cdecl|__stdcall|__fastcall|__thiscall|__vectorcall|_cdecl|_stdcall)\b"
)

#: Headers whose presence is a provenance clue rather than proof of origin.
_CRYPTO_HEADER_HINTS = (
    "openssl/",
    "gmssl/",
    "mbedtls/",
    "wolfssl/",
    "boringssl/",
    "sodium",
    "botan",
    "cryptopp",
    "tongsuo",
    "gnutls",
    "nettle/",
    "gcrypt",
    "bearssl/",
    "bearssl.h",
    "pk11pub.h",
    "sechash.h",
    "nss.h",
    "blapit.h",
    # OpenSSL project-internal headers are not installed by `make install`;
    # they are positive evidence only when the scanned tree is OpenSSL itself.
    "crypto/",
    "internal/",
    "providers/",
)
_CRYPTO_HEADER_BASENAMES = frozenset(
    {
        "evp.h",
        "ssl.h",
        "crypto.h",
        "hmac.h",
        "rand.h",
        "x509.h",
        "ec.h",
        "rsa.h",
        "aes.h",
        "sm2.h",
        "sm3.h",
        "sm4.h",
        "ssl_local.h",
    }
)


def _is_crypto_header(target: str) -> bool:
    lowered = target.lower()
    basename = lowered.rsplit("/", 1)[-1]
    return any(hint in lowered for hint in _CRYPTO_HEADER_HINTS) or (
        basename in _CRYPTO_HEADER_BASENAMES
    )


def _crypto_headers(text: str) -> tuple[str, ...]:
    headers: list[str] = []
    for line in text.splitlines():
        match = _INCLUDE_RE.match(line)
        if match is None:
            continue
        target = match.group(1) or match.group(2)
        if target is None:
            continue
        if Path(target).is_absolute() or ".." in target.replace("\\", "/").split("/"):
            continue
        if _is_crypto_header(target) and target not in headers:
            headers.append(target)
    return tuple(headers)


def _resolve_local_header(target: str, source_dir: Path, root: Path) -> Path | None:
    """Resolve a quoted include inside the scanned root, or return ``None``."""
    try:
        root_resolved = root.resolve()
    except OSError:
        return None
    candidates = (
        source_dir / target,
        root / target,
        root / "include" / target,
        root / "src" / "libsodium" / "include" / target,
        root / "wolfssl" / target,
    )
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root_resolved)
        except OSError, ValueError:
            continue
        if resolved.is_file():
            return resolved
    return None


def _transitive_crypto_headers(
    text: str,
    *,
    source_path: str | None,
    root: Path | None,
) -> tuple[str, ...]:
    """Follow quoted local includes one level and merge crypto header hints.

    Real projects often hide the public crypto header behind a test/project
    harness such as ``cmptest.h``. Recording only the direct ``#include`` would
    lose the declaration source. The walk is bounded, stays inside ``root`` and
    never reads a system or absolute path.
    """
    headers = list(_crypto_headers(text))
    if source_path is None or root is None:
        return tuple(headers)
    source_dir = (root / source_path).parent
    queue = [
        (match.group(1), 0)
        for line in text.splitlines()
        if (match := _LOCAL_INCLUDE_RE.match(line))
    ]
    seen: set[str] = {source_path}
    while queue:
        target, depth = queue.pop(0)
        if target in seen or depth > 1:
            continue
        seen.add(target)
        resolved = _resolve_local_header(target, source_dir, root)
        if resolved is None or _is_crypto_header(target):
            continue
        try:
            header_text = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for hint in _crypto_headers(header_text):
            if hint not in headers:
                headers.append(hint)
        if depth < 1:
            queue.extend(
                (match.group(1), depth + 1)
                for line in header_text.splitlines()
                if (match := _LOCAL_INCLUDE_RE.match(line))
            )
    return tuple(headers)


def _constant_condition(expression: str) -> bool | None:
    """Evaluate only the trivial constants ``#if`` can prove.

    ``None`` means "not provable", and the caller keeps the branch active: a
    missed call is worse than an extra one, and the report says the condition
    was not evaluated.
    """
    text = expression.split("//", 1)[0].split("/*", 1)[0].strip()
    while text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    if text in {"0", "0L", "0U", "0UL", "0LL", "false", "FALSE"}:
        return False
    if text in {"1", "1L", "1U", "1UL", "1LL", "true", "TRUE"}:
        return True
    return None


def _blank_match(match: re.Match[str]) -> str:
    """Replace a matched span with spaces, preserving newlines and columns."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _blank_value_safe(line: str, pattern: re.Pattern[str]) -> str:
    """Blank marker matches that are declarations, not values.

    ``FN_NOEXCEPT = 256`` and ``IdentifierToken::KW_NOEXCEPT`` are ordinary
    identifiers that happen to end in an attribute suffix. Blanking them would
    corrupt the parse view, so matches preceded by ``::``, ``=``, ``(``, ``,``
    or an operator are kept verbatim. The same applies to arguments such as
    ``POCO_DECLARE_EXCEPTION(Zip_API, ...)``.
    """

    def replace(match: re.Match[str]) -> str:
        before = line[: match.start()].rstrip()
        after = line[match.end() :].lstrip()
        if before.endswith(
            (
                "=",
                "::",
                "return",
                "case",
                "(",
                ",",
                "<<",
                "&",
                "|",
                "+",
                "-",
                "*",
                "/",
                "%",
                "!",
            )
        ):
            return match.group(0)
        if after.startswith(("=", ",")):
            return match.group(0)
        return _blank_match(match)

    return pattern.sub(replace, line)


def _normalise_export_markers(text: str, *, cpp_syntax: bool = True) -> str:
    """Blank ABI export/deprecation markers before parsing.

    ``class Foundation_API Exception`` is valid C++ to a compiler after macro
    expansion, but tree-sitter sees ``Foundation_API`` as an unexpected token
    between ``class`` and the class name. The same applies to
    ``Data_API std::ostream& operator<<`` and ``POCO_DEPRECATED("...")``.

    Only the parse view is changed. Findings, excerpts and line numbers come
    from the original text, and crypto symbols are never rewritten. Preprocessor
    lines are left untouched so a ``#define`` of an export macro is not
    mistaken for a use of it.

    ``cpp_syntax`` is false for a ``.c`` file, where ``extern "C"`` and
    ``extern template`` are not valid C and must not be introduced.
    """
    parts: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("#"):
            parts.append(line)
            continue
        stripped = line.rstrip("\r\n")
        ending = line[len(stripped) :]
        if cpp_syntax and _EXTERN_C_BEGIN_RE.match(stripped):
            parts.append('extern "C" {' + ending)
            continue
        if cpp_syntax and _EXTERN_C_END_RE.match(stripped):
            parts.append("}" + ending)
            continue
        if cpp_syntax and _BEGIN_NAMESPACE_RE.match(stripped):
            parts.append("namespace {" + ending)
            continue
        if cpp_syntax and _END_NAMESPACE_RE.match(stripped):
            parts.append("}" + ending)
            continue
        if cpp_syntax:
            begin = _NAMESPACE_CALL_BEGIN_RE.match(stripped)
            if begin:
                name = begin.group(2)
                opening = f"namespace {name} {{" if name else "namespace {"
                prefix = f"{begin.group(1)}{opening}"
                parts.append(prefix + line[begin.end() :])
                continue
            if _NAMESPACE_CALL_END_RE.match(stripped):
                parts.append("}" + ending)
                continue
            using = _USING_NAMESPACE_CALL_RE.match(stripped)
            if using:
                parts.append(f"{using.group(1)}using namespace {using.group(2)};" + ending)
                continue
            alias = _NAMESPACE_ALIAS_RE.match(stripped)
            if alias:
                rest = line[alias.end() :]
                parts.append(f"{alias.group(1)}namespace {alias.group(2)} {{" + rest)
                continue
        if cpp_syntax and _EXTERN_TEMPLATE_RE.match(stripped):
            parts.append(" " * len(stripped) + ending)
            continue

        line = _LOWERCASE_DECL_MARKER_RE.sub(_blank_match, line)
        line = _DECL_QUALIFIER_RE.sub(_blank_match, line)
        line = _ALIGNMENT_MACRO_RE.sub(_blank_match, line)
        line = _FUNCTION_STYLE_ATTRIBUTE_RE.sub(_blank_match, line)
        line = _FUNCTION_STYLE_EXPORT_RE.sub(_blank_match, line)
        line = _CALLING_CONVENTION_RE.sub(_blank_match, line)
        line = _blank_value_safe(line, _EXPORT_API_RE)
        line = _DECLSPEC_RE.sub(_blank_match, line)
        line = _VISIBILITY_RE.sub(_blank_match, line)
        line = _blank_value_safe(line, _DEPRECATED_RE)
        line = _blank_value_safe(line, _ATTRIBUTE_MACRO_RE)
        if _STANDALONE_DECLARATION_MACRO_RE.match(line.rstrip("\r\n")):
            line = " " * len(line.rstrip("\r\n")) + ending
        if _STANDALONE_BARE_DECLARATION_MACRO_RE.match(line.rstrip("\r\n")):
            line = " " * len(line.rstrip("\r\n")) + ending
        parts.append(line)
    return "".join(parts)


def _syntax_error_count(root: Node) -> int:
    """Count ERROR and missing nodes without recursing into deep trees."""
    count = 0
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            count += 1
        stack.extend(node.children)
    return count


def _parse_root(text: str, language: SourceLanguage) -> Node:
    return _parser(language).parse(text.encode("utf-8")).root_node


def _parse_c_tree(
    text: str, language: SourceLanguage, *, header: bool
) -> tuple[Node, int, SourceLanguage]:
    """Parse C/C++ text, trying both grammars for an ambiguous ``.h`` file.

    ``.h`` is classified as C by discovery because C headers are the common
    case, but many real C++ projects use the same suffix. A C parse is always
    tried first; only when it has syntax errors and the file is a header is
    C++ tried. The tree with fewer errors wins, with C breaking a tie. This
    keeps plain C headers on the C grammar and recovers C++-only headers
    without changing the meaning of ``.c`` files.
    """
    normalised = _normalise_export_markers(
        text,
        cpp_syntax=language is SourceLanguage.CPP or header,
    )
    primary = _parse_root(normalised, language)
    primary_errors = _syntax_error_count(primary) if primary.has_error else 0
    if not header or language is not SourceLanguage.C or primary_errors == 0:
        return primary, primary_errors, language

    secondary = _parse_root(normalised, SourceLanguage.CPP)
    secondary_errors = _syntax_error_count(secondary) if secondary.has_error else 0
    if secondary_errors < primary_errors:
        return secondary, secondary_errors, SourceLanguage.CPP
    return primary, primary_errors, language


def _blank_conditional_directives(text: str) -> str:
    """Blank every ``#if``/``#ifdef``/``#else``/``#endif`` line in place.

    Blanking preserves line numbers and columns, which is what makes a relaxed
    parse traceable back to the original source. The branches themselves are
    kept, so the recovered tree contains both alternatives; the caller marks
    every hit from it as conditional instead of silently choosing a winner.
    """
    lines = text.splitlines(keepends=True)
    result: list[str] = []
    for line in lines:
        body = line.rstrip("\r\n")
        ending = line[len(body) :]
        if _DIRECTIVE_RE.match(body) is not None:
            result.append(" " * len(body) + ending)
        else:
            result.append(line)
    return "".join(result)


def _parse_c_tree_relaxed(
    text: str, language: SourceLanguage, *, header: bool
) -> tuple[Node, int, SourceLanguage, bool]:
    """Parse normally; on errors, retry with conditional directives blanked.

    The fallback only wins when it reduces the syntax-error count. It does not
    prove which branch is compiled: every hit from a relaxed tree must be
    downgraded to a candidate, and the limitation is recorded in the result.
    """
    root, errors, parsed = _parse_c_tree(text, language, header=header)
    if errors == 0:
        return root, errors, parsed, False
    relaxed_root, relaxed_errors, relaxed_language = _parse_c_tree(
        _blank_conditional_directives(text), language, header=header
    )
    if relaxed_errors < errors:
        return relaxed_root, relaxed_errors, relaxed_language, True
    return root, errors, parsed, False


def _and(left: bool | None, right: bool | None) -> bool | None:
    """Three-valued AND: ``None`` means "depends on an unknown condition"."""
    if left is False or right is False:
        return False
    if left is True:
        return right
    if right is True:
        return left
    return None


def _or(left: bool | None, right: bool | None) -> bool | None:
    """Three-valued OR: ``True`` wins, ``None`` only if nothing is proven."""
    if left is True or right is True:
        return True
    if left is False:
        return right
    if right is False:
        return left
    return None


def _disabled_preprocessor_lines(lines: Sequence[str]) -> set[int]:
    """Lines that a provably false constant ``#if`` excludes (1-based).

    Conditions are three-valued. ``#if 0`` is false, ``#if 1`` is true, and
    everything else (``#ifdef``, macros, expressions) is unknown. An unknown
    branch is kept active, and its ``#else`` is also kept active because either
    one may be the compiled branch. That is deliberate: a missed call is worse
    than an extra one, and the limitation is documented instead of guessed.
    """
    disabled: set[int] = set()
    # Stack frame: (parent state, whether any branch so far may be active)
    stack: list[tuple[bool | None, bool | None]] = []
    active: bool | None = True
    for number, line in enumerate(lines, start=1):
        match = _DIRECTIVE_RE.match(line)
        if match is not None:
            directive, rest = match.group(1), match.group(2)
            condition = _constant_condition(rest)
            if directive in {"if", "ifdef", "ifndef"}:
                parent = active
                branch = _and(parent, condition)
                stack.append((parent, branch))
                active = branch
            elif directive == "elif":
                if stack:
                    parent, seen = stack[-1]
                    if seen is True:
                        branch = False
                    elif seen is None:
                        # An earlier branch may be active; this one may be
                        # reachable only when it is not, so it stays unknown.
                        branch = None
                    else:
                        branch = _and(parent, condition)
                    stack[-1] = (parent, _or(seen, branch))
                    active = branch
            elif directive == "else":
                if stack:
                    parent, seen = stack[-1]
                    if seen is True:
                        branch = False
                    elif seen is False:
                        branch = parent
                    else:
                        branch = None
                    stack[-1] = (parent, _or(seen, branch))
                    active = branch
            elif directive == "endif":
                if stack:
                    parent, _ = stack.pop()
                    active = parent
                else:
                    active = True
            # Directive lines themselves never contain a call, but marking
            # them disabled keeps the set self-consistent.
        if active is False:
            disabled.add(number)
    return disabled


_LANGUAGE_CACHE: dict[SourceLanguage, Language] = {}
_CACHE_LOCK = threading.Lock()
_THREAD_LOCAL = threading.local()


def _tree_sitter_language(language: SourceLanguage) -> Language:
    cached = _LANGUAGE_CACHE.get(language)
    if cached is not None:
        return cached
    with _CACHE_LOCK:
        cached = _LANGUAGE_CACHE.get(language)
        if cached is None:
            module = tree_sitter_c if language is SourceLanguage.C else tree_sitter_cpp
            cached = Language(module.language())
            _LANGUAGE_CACHE[language] = cached
        return cached


def _parser(language: SourceLanguage) -> Parser:
    parsers: dict[SourceLanguage, Parser] = getattr(_THREAD_LOCAL, "parsers", None) or {}
    parser = parsers.get(language)
    if parser is None:
        parser = Parser(_tree_sitter_language(language))
        parsers[language] = parser
        _THREAD_LOCAL.parsers = parsers
    return parser


def _text(node: Node) -> str:
    raw = node.text or b""
    return raw.decode("utf-8", errors="replace")


def _line_excerpt(lines: Sequence[str], row: int) -> str:
    excerpt = lines[row].strip() if 0 <= row < len(lines) else ""
    return excerpt[:MAX_EXCERPT_CHARS]


def _symbol_index(rules: Iterable[RuleDefinition]) -> dict[str, RuleDefinition]:
    """Call-symbol index. Type-reference rules never match a call site."""
    by_symbol: dict[str, RuleDefinition] = {}
    for rule in rules:
        if rule.effective_match_kind is MatchKind.TYPE_REFERENCE:
            continue
        for symbol in rule.symbols:
            by_symbol.setdefault(symbol, rule)
    return by_symbol


def _type_symbol_index(rules: Iterable[RuleDefinition]) -> dict[str, RuleDefinition]:
    """Type-name index for C++ declarations (``Botan::AutoSeeded_RNG``)."""
    by_symbol: dict[str, RuleDefinition] = {}
    for rule in rules:
        if rule.effective_match_kind is not MatchKind.TYPE_REFERENCE:
            continue
        for symbol in rule.symbols:
            by_symbol.setdefault(symbol, rule)
    return by_symbol


def _function_names(
    node: Node, receiver_types: dict[tuple[str, str], tuple[str, int]] | None = None
) -> tuple[str, ...]:
    """Call names as written: the full qualified spelling first, then the short.

    ``Botan::HashFunction::create_or_throw`` must match the Botan rule by its
    full spelling, while ``demo::Demo_SignInit`` must still match the bare C++
    rule ``Demo_SignInit``. Returning both, most-specific first, preserves both
    contracts without widening a rule.

    For a member call on a local variable whose type is proven in the same
    lexical scope (``Botan::PK_Signer signer; signer.sign_message(...)``), the
    synthetic ``Botan::PK_Signer::sign_message`` is tried before the bare
    field. Without a proven receiver type, the bare field is all that is
    returned, so an arbitrary ``obj.sign_message()`` cannot match.
    """
    function = node.child_by_field_name("function")
    if function is None:
        return ()
    if function.type == "field_expression":
        field = function.child_by_field_name("field")
        text = _text(field).strip() if field is not None else ""
        if text and receiver_types:
            receiver = function.child_by_field_name("argument")
            receiver_text = _text(receiver).strip() if receiver is not None else ""
            line = node.start_point[0] + 1
            for scope in reversed(_receiver_scope_chain(node)):
                binding = receiver_types.get((scope, receiver_text))
                if binding is None or binding[1] > line:
                    continue
                type_name = binding[0]
                if not type_name:
                    return (text,)
                return (f"{type_name}::{text}", text)
        return (text,) if text else ()
    if function.type == "qualified_identifier":
        full = " ".join(_text(function).split())
        name = function.child_by_field_name("name")
        short = _text(name).strip() if name is not None else full.rsplit("::", 1)[-1]
        return (full,) if short == full else (full, short)
    text = _text(function).strip()
    return (text,) if text else ()


def _function_name(node: Node) -> str | None:
    """Short call name used by argument parsing and macro tracking."""
    names = _function_names(node)
    return names[-1] if names else None


def _declarator_name(node: Node | None) -> str | None:
    """Best-effort identifier for a C/C++ declarator chain."""
    if node is None:
        return None
    if node.type in {"identifier", "field_identifier", "type_identifier"}:
        return _text(node).strip() or None
    if node.type == "qualified_identifier":
        name = node.child_by_field_name("name")
        return _declarator_name(name) or _text(node).strip() or None
    for field in ("declarator", "name"):
        child = node.child_by_field_name(field)
        found = _declarator_name(child)
        if found:
            return found
    # ``reference_declarator`` / ``pointer_declarator`` may expose the inner
    # declarator as an unnamed child in tree-sitter-cpp.
    for child in node.named_children:
        found = _declarator_name(child)
        if found:
            return found
    return None


def _enclosing_function_name(node: Node) -> str | None:
    """Return the function that owns a call, if the parse tree exposes one."""
    ancestor = node.parent
    while ancestor is not None:
        if ancestor.type in {"function_definition", "function_declarator"}:
            name = _declarator_name(ancestor.child_by_field_name("declarator"))
            if name:
                return name
        ancestor = ancestor.parent
    return None


def _receiver_scope_chain(node: Node) -> tuple[str, ...]:
    """Lexical scopes from outermost to innermost for receiver binding.

    The chain lets a lambda resolve variables captured from its enclosing
    function while keeping lambda-local declarations from leaking out. It also
    separates same-named overloads by their ``function_definition`` node.
    """
    scopes: list[str] = []
    ancestor = node.parent
    while ancestor is not None:
        if ancestor.type in {
            "function_definition",
            "lambda_expression",
            "compound_statement",
            "for_statement",
            "for_range_loop",
        }:
            scopes.append(f"{ancestor.type}@{ancestor.start_byte}")
        ancestor = ancestor.parent
    return tuple(reversed(scopes))


def _number_value(text: str) -> int | float | None:
    normalised = text.replace("_", "")
    try:
        return int(normalised, 0) if normalised.lower().startswith("0x") else int(normalised)
    except ValueError:
        try:
            return float(normalised)
        except ValueError:
            return None


def _argument(node: Node, position: int, depth: int = 0) -> CallArgument:
    text = " ".join(_text(node).split())[:MAX_ARGUMENT_CHARS]
    if node.type == "call_expression":
        return CallArgument(
            position=position,
            kind=ArgumentKind.NESTED_CALL,
            text=text,
            qualified=_function_name(node),
            nested=_c_arguments(node, depth + 1),
        )
    if node.type == "identifier":
        upper = text.upper() == text and any(char.isalpha() for char in text)
        return CallArgument(
            position=position,
            kind=ArgumentKind.CONSTANT if upper else ArgumentKind.NAME,
            text=text,
            value=text if upper else None,
        )
    if node.type == "field_expression":
        return CallArgument(position=position, kind=ArgumentKind.CONSTANT, text=text, value=text)
    if node.type == "number_literal":
        value = _number_value(text)
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text=text,
            value=value,
            unknown_reason=None if value is not None else "数值字面量无法解析",
        )
    if node.type == "string_literal":
        stripped = text.strip('"').strip("'")
        literal = stripped if len(stripped) <= 64 else f"str:len={len(stripped)}"
        return CallArgument(position=position, kind=ArgumentKind.LITERAL, text="", value=literal)
    if node.type == "unary_expression" and text.startswith("-"):
        value = _number_value(text[1:].strip())
        if value is not None:
            return CallArgument(
                position=position,
                kind=ArgumentKind.LITERAL,
                text=text,
                value=-value,
            )
    return CallArgument(position=position, kind=ArgumentKind.EXPRESSION, text=text)


def _c_arguments(node: Node, depth: int = 0) -> tuple[CallArgument, ...]:
    arguments = node.child_by_field_name("arguments")
    if arguments is None or arguments.type != "argument_list":
        return ()
    children = [
        child
        for child in arguments.named_children
        if child.type not in {"comment", "line_comment", "block_comment"}
    ]
    return tuple(_argument(child, position, depth) for position, child in enumerate(children))


def _walk_calls(node: Node) -> Iterator[Node]:
    if node.type == "call_expression":
        yield node
    for child in node.children:
        yield from _walk_calls(child)


_TYPE_DECLARATION_NODES = frozenset(
    {"declaration", "parameter_declaration", "field_declaration", "alias_declaration"}
)


def _type_names(node: Node) -> Iterator[str]:
    """Yield the type names written in one declaration, exactly as spelled.

    ``Botan::AutoSeeded_RNG rng;`` yields the full qualified name; a
    ``using namespace Botan;`` declaration yields ``AutoSeeded_RNG``. Templates
    are descended into, so ``std::unique_ptr<Botan::TLS::Client>`` yields the
    inner library type rather than only the standard-library wrapper. No name
    is shortened or guessed: a rule symbol must equal the written text.
    """
    if node.type in {"type_identifier", "qualified_identifier"}:
        text = " ".join(_text(node).split())
        if text:
            yield text
        # ``std::unique_ptr<Botan::TLS::Client>`` arrives as one
        # qualified_identifier; the library type lives in its template
        # argument list. The outer name is still yielded above, so a rule may
        # match either the wrapper or the inner type.
        for child in node.children:
            if child.type in {
                "template_argument_list",
                "template_parameter_list",
                "template_type",
            }:
                yield from _type_names(child)
        return
    for child in node.children:
        yield from _type_names(child)


_USING_NAMESPACE_RE = re.compile(r"\busing\s+namespace\s+([A-Za-z_][A-Za-z0-9_:]*)\s*;")
_USING_DECLARATION_RE = re.compile(
    r"\busing\s+((?:[A-Za-z_][A-Za-z0-9_]*::)+[A-Za-z_][A-Za-z0-9_]*)\s*;"
)


def _resolve_using(
    name: str,
    namespaces: Sequence[str],
    by_symbol: dict[str, RuleDefinition],
    shadowed_types: set[str] | None = None,
    using_declarations: dict[str, str] | None = None,
) -> str:
    """Qualify a name with the one imported namespace that declares a rule.

    ``using namespace CryptoPP; SHA256 h;`` resolves to ``CryptoPP::SHA256``;
    ``using CryptoPP::SHA512; SHA512 h;`` resolves to ``CryptoPP::SHA512``.
    With zero or several candidate namespaces the written name is returned
    unchanged: ambiguity is a miss, never a guess. A type declared in this file
    shadows the imported name and is never qualified.
    """
    if name in by_symbol:
        return name
    head = name.split("::", 1)[0]
    if shadowed_types is not None and head in shadowed_types:
        return name
    if using_declarations is not None:
        direct = using_declarations.get(name)
        if direct is not None and direct in by_symbol:
            return direct
    candidates = [
        f"{namespace}::{name}" for namespace in namespaces if f"{namespace}::{name}" in by_symbol
    ]
    return candidates[0] if len(candidates) == 1 else name


def _declared_type_names(tree: Node) -> set[str]:
    """Types defined in this file, which shadow any imported namespace name."""
    names: set[str] = set()
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.type in {
            "class_specifier",
            "struct_specifier",
            "union_specifier",
            "enum_specifier",
        }:
            name = node.child_by_field_name("name")
            if name is not None:
                names.add(_text(name).strip())
        stack.extend(node.children)
    return names


def _using_namespaces(tree: Node) -> tuple[str, ...]:
    """Namespaces imported by ``using namespace X;`` in this file, in order."""
    seen: list[str] = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.type == "using_declaration":
            match = _USING_NAMESPACE_RE.search(_text(node))
            if match is not None and match.group(1) not in seen:
                seen.append(match.group(1))
        stack.extend(node.children)
    return tuple(seen)


def _using_declarations(tree: Node) -> dict[str, str]:
    """Map ``using Ns::Type;`` aliases that point at a registered rule.

    A short name imported from two different qualified names stays unresolved.
    Function/object ``using`` declarations are harmless because the resolved
    target is only used when it is a registered type/call symbol.
    """
    seen: dict[str, set[str]] = {}
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.type == "using_declaration":
            text = _text(node)
            if "using namespace" not in text:
                match = _USING_DECLARATION_RE.search(text)
                if match is not None:
                    qualified = match.group(1)
                    alias = qualified.rsplit("::", 1)[-1]
                    seen.setdefault(alias, set()).add(qualified)
        stack.extend(node.children)
    return {alias: next(iter(targets)) for alias, targets in seen.items() if len(targets) == 1}


def _enclosing_namespaces(node: Node) -> tuple[str, ...]:
    """Qualified namespaces a node is lexically inside, innermost first."""
    parts: list[str] = []
    parent = node.parent
    while parent is not None:
        if parent.type == "namespace_definition":
            name = parent.child_by_field_name("name")
            if name is not None:
                parts.append(_text(name).strip())
        parent = parent.parent
    if not parts:
        return ()
    ordered = list(reversed(parts))
    return tuple("::".join(ordered[:depth]) for depth in range(len(ordered), 0, -1))


def _include_hints_allow(rule: RuleDefinition, includes: Sequence[str]) -> bool:
    """Whether a rule's optional include gate is satisfied.

    An empty gate is always satisfied. A non-empty gate requires at least one
    recorded crypto include to contain one of the declared substrings. This is
    a scope fence for generic C symbols, not proof that the implementation is
    that library; the finding remains static evidence.
    """
    hints = getattr(rule, "include_hints", ())
    if not hints:
        return True
    return any(hint.lower() in included.lower() for hint in hints for included in includes)


def _auto_initializer_type_names(node: Node) -> Iterator[str]:
    """Types made explicit by an ``auto`` initializer, not by the declaration.

    ``auto rng = std::make_shared<Botan::AutoSeeded_RNG>()``,
    ``auto signer = Botan::PK_Signer(...)`` and
    ``auto* server = new Botan::TLS::Server(...)`` are type references even
    though the declaration itself only says ``auto``. The extraction is
    deliberately narrow: allocation forms whose return type is the written
    template argument / ``new`` type, plus a direct constructor call whose
    function name is the written type. An arbitrary factory call is never
    assumed to return its template argument.
    """
    if node.type != "declaration":
        return
    type_node = node.child_by_field_name("type")
    if type_node is None or "auto" not in _text(type_node):
        return
    declarator = node.child_by_field_name("declarator")
    if declarator is None:
        return
    value = declarator.child_by_field_name("value")
    if value is None:
        return
    if value.type == "new_expression":
        allocated = value.child_by_field_name("type")
        if allocated is not None:
            yield from _type_names(allocated)
        return
    if value.type == "compound_literal_expression":
        # ``Botan::PK_Signer{...}`` parses as a compound literal with the
        # written type as its first child, not as a call expression.
        type_node = next(
            (
                child
                for child in value.children
                if child.type in {"type_identifier", "qualified_identifier", "template_type"}
            ),
            None,
        )
        if type_node is not None:
            yield from _type_names(type_node)
        return
    if value.type != "call_expression":
        return
    function = value.child_by_field_name("function")
    if function is None:
        return
    if function.type == "qualified_identifier":
        scope = function.child_by_field_name("scope")
        template = function.child_by_field_name("name")
        if (
            scope is not None
            and _text(scope).strip() == "std"
            and template is not None
            and template.type == "template_function"
        ):
            name = template.child_by_field_name("name")
            if name is None or _text(name).strip() not in {"make_shared", "make_unique"}:
                return
            arguments = template.child_by_field_name("arguments")
            if arguments is None:
                return
            first = next(
                (child for child in arguments.children if child.type == "type_descriptor"),
                None,
            )
            if first is not None:
                yield from _type_names(first)
            return
    if function.type not in {"identifier", "qualified_identifier"}:
        return
    # A direct construction names the type itself. A template function is a
    # factory, so its template argument is not assumed to be the return type.
    if any(child.type == "template_function" for child in function.children):
        return
    yield from _type_names(function)


def _collect_type_hits(
    tree: Node,
    lines: Sequence[str],
    by_type: dict[str, RuleDefinition],
    disabled: set[int],
    includes: tuple[str, ...],
    relaxed: bool,
) -> list[Hit]:
    """C++ declarations whose written type is a registered library type.

    This is deliberately a C1 clue: ``CryptoPP::SHA256 hash;`` proves the type
    is referenced and an object is declared, not that a crypto operation ran.
    An unqualified ``SHA256`` is qualified only when the file imports exactly
    one namespace that declares a matching rule symbol; with several candidate
    namespaces it stays a miss rather than a guess.
    """
    namespaces = _using_namespaces(tree)
    using_declarations = _using_declarations(tree)
    shadowed = _declared_type_names(tree)
    hits: list[Hit] = []
    seen: set[tuple[int, str]] = set()
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.type in _TYPE_DECLARATION_NODES:
            type_node = node.child_by_field_name("type")
            if type_node is not None:
                row = node.start_point.row
                line_start = row + 1
                line_end = node.end_point.row + 1
                if not any(line in disabled for line in range(line_start, line_end + 1)):
                    local_namespaces = _enclosing_namespaces(node)
                    for name in (*_type_names(type_node), *_auto_initializer_type_names(node)):
                        symbol = _resolve_using(
                            name,
                            (*local_namespaces, *namespaces),
                            by_type,
                            shadowed,
                            using_declarations,
                        )
                        rule = by_type.get(symbol)
                        if rule is None:
                            continue
                        key = (row, symbol)
                        if key in seen:
                            continue
                        seen.add(key)
                        hits.append(
                            Hit(
                                rule_id=rule.rule_id,
                                symbol=symbol,
                                line_start=line_start,
                                line_end=line_end,
                                excerpt=_line_excerpt(lines, row),
                                include_hints=includes,
                                scope=_enclosing_function_name(node),
                                preprocessor_relaxed=relaxed,
                                type_reference=True,
                            )
                        )
        stack.extend(node.children)
    return hits


def _collect_receiver_types(
    tree: Node,
    namespaces: Sequence[str],
    by_type: dict[str, RuleDefinition],
    shadowed: set[str],
    using_declarations: dict[str, str] | None = None,
) -> dict[tuple[str, str], tuple[str, int]]:
    """Map ``(lexical scope, local variable)`` to a proven crypto type and line.

    A declaration only counts for calls at or after its line in the same scope
    or an inner scope. Unknown local declarations are stored as an empty
    sentinel, so they shadow an outer receiver instead of reusing its type.
    Conflicting crypto types for the same variable in the same scope are also
    sentinels, which stop the lookup instead of guessing. Global declarations,
    fields and declarations in prototypes stay unresolved.
    """
    receiver_types: dict[tuple[str, str], tuple[str, int]] = {}

    def record(key: tuple[str, str], type_name: str, line: int) -> None:
        existing = receiver_types.get(key)
        if existing is None:
            receiver_types[key] = (type_name, line)
        elif existing[0] == type_name:
            receiver_types[key] = (type_name, max(existing[1], line))
        else:
            receiver_types[key] = ("", min(existing[1], line))

    def visit(node: Node) -> None:
        if node.type in {"declaration", "parameter_declaration", "for_range_loop"}:
            type_node = node.child_by_field_name("type")
            declarator = node.child_by_field_name("declarator")
            if type_node is not None and declarator is not None:
                scopes = _receiver_scope_chain(node)
                if node.type == "for_range_loop":
                    scopes += (f"for_range_loop@{node.start_byte}",)
                variable = _declarator_name(declarator)
                type_names = list(_type_names(type_node))
                if node.type == "declaration":
                    type_names.extend(_auto_initializer_type_names(node))
                local_namespaces = _enclosing_namespaces(node)
                proven = {
                    resolved
                    for name in type_names
                    if (
                        resolved := _resolve_using(
                            name,
                            (*local_namespaces, *namespaces),
                            by_type,
                            shadowed,
                            using_declarations,
                        )
                    )
                    in by_type
                }
                if scopes and variable:
                    line = node.start_point[0] + 1
                    key = (scopes[-1], variable)
                    if len(proven) == 1:
                        record(key, next(iter(proven)), line)
                    elif proven:
                        receiver_types[key] = ("", line)
                    else:
                        # A local declaration of a non-crypto/unknown type still
                        # shadows an outer receiver of the same name; block the
                        # fallback instead of reusing the outer type.
                        receiver_types.setdefault(key, ("", line))
        for child in node.children:
            visit(child)

    visit(tree)
    return receiver_types


# -- v1.2 quality hardening: provable macro expansion & function pointers ----
#
# The expansion is deliberately narrow: a function-like macro defined in the
# same file whose body is a single call to a known symbol, with no
# stringification (#), token pasting (##) or literals. Anything else stays a
# documented blind spot. Object-like aliases (``#define SIGN sm2_sign``) are
# NOT expanded.

_DEFINE_RE = re.compile(r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\(([^)]*)\)\s*(.*)$")
_UNDEF_RE = re.compile(r"^\s*#\s*undef\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_MACRO_CALL_BODY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", re.DOTALL)


@dataclass(frozen=True, slots=True)
class _CallMacro:
    name: str
    params: tuple[str, ...]
    target: str
    body_args: str
    line: int


def _split_top_level(text: str) -> list[str]:
    """Split a macro argument list on commas outside brackets/strings."""
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    current: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            current.append(char)
            if char == "\\" and index + 1 < len(text):
                current.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in {'"', "'"}:
            quote = char
            current.append(char)
        elif char in "([{":
            depth += 1
            current.append(char)
        elif char in ")]}":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current).strip())
    return parts


def _collect_call_macros(
    lines: Sequence[str], disabled: set[int], known_symbols: set[str]
) -> dict[str, _CallMacro]:
    """Collect single-level function-like macros whose body is one known call."""
    macros: dict[str, _CallMacro] = {}
    index = 0
    while index < len(lines):
        raw = lines[index]
        number = index + 1
        if number in disabled:
            index += 1
            continue
        undef = _UNDEF_RE.match(raw)
        if undef is not None:
            macros.pop(undef.group(1), None)
            index += 1
            continue
        match = _DEFINE_RE.match(raw)
        if match is None:
            index += 1
            continue
        body = match.group(3)
        start = number
        while body.rstrip().endswith("\\") and index + 1 < len(lines):
            body = body.rstrip()[:-1] + " " + lines[index + 1].strip()
            index += 1
        index += 1
        name, params_text, body = match.group(1), match.group(2), body.strip()
        if name in macros or name in known_symbols:
            continue
        if "#" in body or '"' in body or "'" in body:
            continue
        params = tuple(part.strip() for part in params_text.split(",") if part.strip())
        if any(not part.isidentifier() for part in params):
            continue
        body_match = _MACRO_CALL_BODY_RE.match(body)
        if body_match is None:
            continue
        target, body_args = body_match.group(1), body_match.group(2)
        if target not in known_symbols or target in macros:
            continue
        macros[name] = _CallMacro(name, params, target, body_args, start)
    return macros


def _expand_macro_call(
    macro: _CallMacro, actual_text: str, language: SourceLanguage
) -> tuple[CallArgument, ...] | None:
    """Substitute parameters and re-parse the expanded call; None if unprovable."""
    actuals = _split_top_level(actual_text)
    if len(actuals) != len(macro.params):
        return None
    expanded = macro.body_args
    for param, actual in zip(macro.params, actuals, strict=True):

        def _repl(_m: re.Match[str], a: str = actual) -> str:
            return a

        expanded = re.sub(rf"\b{re.escape(param)}\b", _repl, expanded)
    tree = _parse_root(f"{macro.target}({expanded});", language)
    if tree.has_error:
        return None
    for call in _walk_calls(tree):
        if _function_name(call) == macro.target:
            return _c_arguments(call)
    return None


@dataclass(frozen=True, slots=True)
class _PointerAssignment:
    line: int
    symbol: str | None


def _local_declared_names(function: Node | None) -> set[str]:
    """Parameter and local declarator names inside one function (shadow guard)."""
    names: set[str] = set()
    if function is None:
        return names
    stack = [function]
    while stack:
        node = stack.pop()
        if node.type in {"parameter_declaration", "declaration", "init_declarator"}:
            declarator = node.child_by_field_name("declarator")
            name = _declarator_name(declarator)
            if name:
                names.add(name)
        stack.extend(node.children)
    return names


def _enclosing_function(node: Node) -> Node | None:
    ancestor = node.parent
    while ancestor is not None:
        if ancestor.type == "function_definition":
            return ancestor
        ancestor = ancestor.parent
    return None


def _collect_pointer_assignments(
    tree: Node, by_symbol: dict[str, RuleDefinition]
) -> dict[tuple[str, str], list[_PointerAssignment]]:
    """Track ``fn = KnownSymbol`` declarations/assignments per function scope.

    A pointer assigned from a known crypto function makes a later ``fn(...)``
    call provable. Reassignment from anything else invalidates the tracking
    instead of guessing. Locals that shadow the symbol name are never tracked.
    """
    tracked: dict[tuple[str, str], list[_PointerAssignment]] = {}
    shadow_cache: dict[int, set[str]] = {}

    def record(node: Node, name: str, value: Node | None) -> None:
        function = _enclosing_function(node)
        scope = _enclosing_function_name(node) or ""
        line = node.start_point.row + 1
        key = (scope, name)
        symbol: str | None = None
        if value is not None and value.type == "identifier":
            candidate = _text(value).strip()
            cache_key = id(function) if function is not None else 0
            if cache_key not in shadow_cache:
                shadow_cache[cache_key] = _local_declared_names(function)
            if candidate in by_symbol and candidate not in shadow_cache[cache_key]:
                symbol = candidate
        tracked.setdefault(key, []).append(_PointerAssignment(line, symbol))

    stack = [tree]
    while stack:
        node = stack.pop()
        if node.type == "init_declarator":
            declarator = node.child_by_field_name("declarator")
            name = _declarator_name(declarator)
            if name:
                record(node, name, node.child_by_field_name("value"))
        elif node.type == "assignment_expression":
            left = node.child_by_field_name("left")
            if left is not None and left.type == "identifier":
                record(node, _text(left).strip(), node.child_by_field_name("right"))
        stack.extend(node.children)
    for entries in tracked.values():
        entries.sort(key=lambda item: item.line)
    return tracked


def _resolve_pointer(
    tracked: dict[tuple[str, str], list[_PointerAssignment]],
    scope: str,
    name: str,
    line: int,
) -> str | None:
    entries = tracked.get((scope, name))
    if not entries:
        return None
    latest: _PointerAssignment | None = None
    for entry in entries:
        if entry.line <= line:
            latest = entry
    return latest.symbol if latest is not None else None


def detect_c(
    text: str,
    rules: Sequence[RuleDefinition],
    language: SourceLanguage,
    *,
    header: bool = False,
    source_path: str | None = None,
    root: Path | None = None,
) -> FileResult:
    """Analyse ``text`` as C or C++ and return the call hits it contains.

    ``header`` is set by the engine for ``.h`` files. It enables the C++ grammar
    fallback only for those ambiguous files; ``.c`` sources stay C-only.
    ``source_path``/``root`` enable bounded quoted-include resolution so a
    project harness that includes the real crypto header is recorded as
    provenance, not as a missing declaration.
    """
    tree, error_count, parse_language, relaxed = _parse_c_tree_relaxed(
        text, language, header=header
    )
    has_error = error_count > 0
    by_symbol = _symbol_index(rules)
    by_type = _type_symbol_index(rules)
    lines = text.splitlines()
    disabled = _disabled_preprocessor_lines(lines)
    includes = _transitive_crypto_headers(text, source_path=source_path, root=root)
    macros = _collect_call_macros(lines, disabled, set(by_symbol))
    pointers = _collect_pointer_assignments(tree, by_symbol)
    namespaces = _using_namespaces(tree)
    using_declarations = _using_declarations(tree)
    shadowed = _declared_type_names(tree)
    receiver_types = (
        _collect_receiver_types(tree, namespaces, by_type, shadowed, using_declarations)
        if parse_language is SourceLanguage.CPP and by_type
        else {}
    )
    hits: list[Hit] = []
    seen: set[tuple[int, str]] = set()

    for node in _walk_calls(tree):
        names = _function_names(node, receiver_types)
        if not names:
            continue
        # The short spelling is the fallback for macro/pointer tracking; the
        # loop only overrides it when a more specific spelling has a rule.
        name = names[-1]
        rule = None
        for written_name in names:
            resolved_name = _resolve_using(
                written_name, namespaces, by_symbol, shadowed, using_declarations
            )
            candidate = by_symbol.get(resolved_name)
            if candidate is not None:
                name = resolved_name
                rule = candidate
                break
        provenance_note: str | None = None
        arguments: tuple[CallArgument, ...] | None = None
        symbol = name
        if rule is None:
            macro = macros.get(name)
            if macro is not None:
                argument_list = node.child_by_field_name("arguments")
                actual_text = _text(argument_list)[1:-1] if argument_list is not None else ""
                expanded = _expand_macro_call(macro, actual_text, parse_language)
                if expanded is not None:
                    rule = by_symbol.get(macro.target)
                    symbol = macro.target
                    arguments = expanded
                    provenance_note = (
                        f"命中来自函数式宏 {macro.name}（第 {macro.line} 行 #define）"
                        f"的同文件单层展开（{macro.target}）；宏体无字符串化/拼接，展开可证明"
                    )
            if rule is None:
                scope = _enclosing_function_name(node) or ""
                resolved = _resolve_pointer(pointers, scope, name, node.start_point.row + 1)
                if resolved is not None:
                    rule = by_symbol.get(resolved)
                    # The written callee stays the pointer name: unlike macro
                    # expansion, resolution does not rewrite the call text.
                    # The proven target is recorded in the provenance note.
                    provenance_note = (
                        f"命中来自函数指针 {name} 的间接调用；{name} 在同一函数内由 "
                        f"{resolved} 赋值，赋值可证明，重赋值会使追踪失效"
                    )
        if rule is None:
            continue
        row = node.start_point.row
        line_start = row + 1
        line_end = node.end_point.row + 1
        if any(line in disabled for line in range(line_start, line_end + 1)):
            continue
        key = (row, symbol)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            Hit(
                rule_id=rule.rule_id,
                symbol=symbol,
                line_start=line_start,
                line_end=line_end,
                excerpt=_line_excerpt(lines, row),
                arguments=_c_arguments(node) if arguments is None else arguments,
                include_hints=includes,
                scope=_enclosing_function_name(node),
                preprocessor_relaxed=relaxed,
                provenance_note=provenance_note,
            )
        )

    hits.sort(key=lambda hit: (hit.line_start, hit.rule_id, hit.symbol))
    if parse_language is SourceLanguage.CPP and by_type:
        hits.extend(_collect_type_hits(tree, lines, by_type, disabled, includes, relaxed))
        hits.sort(key=lambda hit: (hit.line_start, hit.rule_id, hit.symbol))
    if hits:
        rules_by_id = {rule.rule_id: rule for rule in by_symbol.values()}
        if by_type:
            rules_by_id.update({rule.rule_id: rule for rule in by_type.values()})
        hits = [
            hit
            for hit in hits
            if (rule := rules_by_id.get(hit.rule_id)) is not None
            and _include_hints_allow(rule, includes)
        ]
    result = FileResult(
        hits=hits,
        parse_ok=not has_error,
        includes=includes,
        preprocessor_relaxed=relaxed,
    )
    if relaxed and not has_error:
        result.notes.append(
            "常规解析失败后屏蔽条件编译指令重解析成功；#if/#else 两个分支同时可见，"
            "命中仅作为候选线索"
        )
    if has_error:
        label = "C++ fallback" if parse_language is SourceLanguage.CPP else parse_language.value
        result.error_count = error_count
        result.parse_error = f"tree-sitter reported {error_count} syntax error(s) using {label}"
        result.notes.append(
            "文件包含语法错误：命中仍基于已解析的调用节点，但引擎会将其降级为 candidate"
        )
    return result
