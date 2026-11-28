"""Java AST adapter.

The adapter parses Java source with the maintained tree-sitter-java grammar. It
never executes Maven/Gradle, annotation processors or the scanned code. The
result uses the same :class:`~cryptaloom.detection.models.FileResult` and
``Hit`` contract as the Python/C/C++ detectors, so persistence, semantic
evaluation, reports and UI do not need a Java-specific path.

The adapter builds the structural layer only: packages, imports, classes,
methods, object creation, calls, local variables and string constants, with
source locations and parse failures recorded. Crypto rules are YAML, so adding
them does not change this layer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import lru_cache

import tree_sitter_java
from tree_sitter import Language, Node, Parser

from cryptaloom.core.enums import ArgumentKind, MatchKind
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.models import CallArgument, FileResult, Hit

__all__ = ["JavaSource", "detect_java", "parse_java_source"]

_MISSING_NODE_LIMIT = 20
_JAVA_IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")

#: JCA/JCE receiver types whose later operations (doFinal/update/digest/sign…)
#: carry no algorithm argument of their own. When a local of one of these types
#: is produced by a project helper's ``getInstance`` factory, the factory's
#: string argument is the receiver's configuration.
_PROJECT_FACTORY_RECEIVERS = frozenset(
    {
        "Cipher",
        "MessageDigest",
        "Mac",
        "Signature",
        "KeyGenerator",
        "KeyAgreement",
        "SecretKeyFactory",
        "KeyFactory",
        "AlgorithmParameters",
        "AlgorithmParameterGenerator",
    }
)
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
_SIMPLE_ESCAPES = {
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "f": "\f",
    "r": "\r",
    '"': '"',
    "'": "'",
    "\\": "\\",
}

#: Methods that are normally static. Rule packs can override the default with
#: ``metadata.static: true/false``; the detector never guesses from capitalisation.
_STATIC_METHODS = frozenset(
    {
        "getInstance",
        "getDefault",
        "addProvider",
        "insertProviderAt",
        "removeProvider",
        "getProvider",
        "getProviders",
        "hashpw",
        "gensalt",
    }
)


@dataclass(slots=True)
class JavaSource:
    """Structural facts extracted from one Java compilation unit."""

    package: str | None = None
    imports: tuple[str, ...] = ()
    static_imports: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    object_creations: tuple[str, ...] = ()
    calls: tuple[str, ...] = ()
    local_variables: tuple[tuple[str, str], ...] = ()
    parse_ok: bool = True
    parse_error: str | None = None
    syntax_errors: tuple[str, ...] = ()


@dataclass(slots=True)
class _Variable:
    type_name: str | None
    constant: str | int | float | bool | None = None
    final: bool = False
    constant_source: Node | None = None
    constant_state: str = "none"


@dataclass(slots=True)
class _ClassState:
    name: str
    fields: dict[str, _Variable] = field(default_factory=dict)


@lru_cache(maxsize=1)
def _language() -> Language:
    return Language(tree_sitter_java.language())


def _parser() -> Parser:
    # Parser objects are cheap; sharing one across process-pool workers would
    # not be safe, and each worker analyses files serially.
    return Parser(_language())


def _text(source: bytes, node: Node) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _line(node: Node) -> int:
    return node.start_point.row + 1


def _end_line(node: Node) -> int:
    return max(node.start_point.row, node.end_point.row) + 1


def _simple_type(node: Node | None, source: bytes) -> str | None:
    """Return the simple spelling of a Java type node.

    ``java.security.Signature`` -> ``Signature``. Arrays and generics keep their
    raw type because the element type is what owns the API. This is a syntactic
    simplification, not an attribution claim.
    """
    if node is None:
        return None
    kind = node.type
    if kind == "type_identifier":
        return _text(source, node)
    if kind == "scoped_type_identifier":
        return _text(source, node).rsplit(".", 1)[-1]
    if kind == "generic_type":
        return _simple_type(node.named_children[0] if node.named_children else None, source)
    if kind == "array_type":
        base = node.child_by_field_name("element") or (
            node.named_children[0] if node.named_children else None
        )
        return _simple_type(base, source)
    if kind == "integral_type" or kind == "floating_point_type" or kind == "boolean_type":
        return _text(source, node)
    if kind == "void_type":
        return "void"
    return _text(source, node).rsplit(".", 1)[-1]


def _decode_java_string(raw: str) -> str | None:
    if len(raw) < 2 or not (raw.startswith('"') and raw.endswith('"')):
        return None
    body = raw[1:-1]

    def unicode_replace(match: re.Match[str]) -> str:
        return chr(int(match.group(1), 16))

    body = _UNICODE_ESCAPE.sub(unicode_replace, body)
    chars: list[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\" or index + 1 >= len(body):
            chars.append(char)
            index += 1
            continue
        escaped = body[index + 1]
        if escaped in _SIMPLE_ESCAPES:
            chars.append(_SIMPLE_ESCAPES[escaped])
            index += 2
        elif escaped == "0":
            chars.append("\0")
            index += 2
        else:
            # Java rejects unknown escapes; keep the source spelling so the
            # value is not silently changed.
            chars.append("\\" + escaped)
            index += 2
    return "".join(chars)


def _literal_value(node: Node, source: bytes) -> str | int | float | bool | None:
    kind = node.type
    raw = _text(source, node)
    if kind == "string_literal":
        return _decode_java_string(raw)
    if kind == "decimal_integer_literal":
        try:
            return int(raw.replace("_", "").rstrip("lL"))
        except ValueError:
            return None
    if kind == "hex_integer_literal":
        try:
            return int(raw.replace("_", "").rstrip("lL"), 16)
        except ValueError:
            return None
    if kind in {"decimal_floating_point_literal", "hex_floating_point_literal"}:
        try:
            return float(raw.replace("_", "").rstrip("fFdD"))
        except ValueError:
            return None
    if kind == "true":
        return True
    if kind == "false":
        return False
    if kind == "null_literal":
        return None
    return None


def _binary_operator(node: Node, source: bytes) -> str | None:
    operator = node.child_by_field_name("operator")
    if operator is not None:
        return _text(source, operator)
    for child in node.children:
        if not child.is_named and child.type in {
            "+",
            "-",
            "*",
            "/",
            "%",
            "<<",
            ">>",
            "&",
            "|",
            "^",
        }:
            return child.type
    return None


def _java_string(value: object) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def _constants_from_modifiers(node: Node, source: bytes) -> set[str]:
    text = " ".join(_text(source, child) for child in node.children if child.type == "modifiers")
    return set(text.split())


class _JavaWalker:
    def __init__(self, source: bytes, rules: tuple[RuleDefinition, ...]) -> None:
        self.source = source
        self.rules = rules
        self._rule_index: dict[str, list[RuleDefinition]] = {}
        for rule in rules:
            if rule.match_kind is not MatchKind.JAVA_METHOD:
                continue
            for symbol in rule.symbols:
                self._rule_index.setdefault(symbol, []).append(rule)
        self.hits: list[Hit] = []
        self.notes: list[str] = []
        self.package: str | None = None
        self.imports: list[str] = []
        self.static_imports: list[str] = []
        self.classes: list[str] = []
        self.methods: list[str] = []
        self.object_creations: list[str] = []
        self.calls: list[str] = []
        self.local_variables: list[tuple[str, str]] = []
        self._scopes: list[dict[str, _Variable]] = []
        self._class_fields: list[dict[str, _Variable]] = []
        self._call_contexts: dict[str, tuple[CallArgument, ...]] = {}
        self._factory_contexts: dict[str, tuple[CallArgument, ...]] = {}
        self._delegate_factories: dict[str, tuple[CallArgument, ...]] = {}
        self._current_class: str | None = None
        self._current_method: str | None = None
        self._known_classes: set[str] = {
            symbol.split(".", 1)[0] for symbol in self._rule_index if "." in symbol
        }
        self._project_classes: set[str] = set()
        self._rule_classes: set[str] = set(self._known_classes)
        self._imported_classes: set[str] = set()
        self._wildcard_packages: set[str] = set()
        self._static_import_map: dict[str, str] = {}

    # -- public ----------------------------------------------------------
    def run(self, root: Node) -> None:
        self._collect_imports(root)
        self._collect_project_classes(root)
        self._visit(root)

    def _collect_project_classes(self, root: Node) -> None:
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in {
                "class_declaration",
                "interface_declaration",
                "enum_declaration",
                "record_declaration",
            }:
                name_node = node.child_by_field_name("name")
                if name_node is not None:
                    self._project_classes.add(_text(self.source, name_node))
            stack.extend(node.named_children)

    # -- declarations -----------------------------------------------------
    def _collect_imports(self, root: Node) -> None:
        for node in root.children:
            if node.type == "package_declaration":
                for child in node.named_children:
                    if child.type in {"scoped_identifier", "identifier"}:
                        self.package = _text(self.source, child)
            elif node.type == "import_declaration":
                self._record_import(node)

    def _record_import(self, node: Node) -> None:
        raw = _text(self.source, node).strip().rstrip(";")
        is_static = raw.startswith("import static ")
        body = raw[len("import static ") :] if is_static else raw[len("import ") :]
        wildcard = body.endswith(".*")
        if wildcard:
            body = body[:-2]
        if not body:
            return
        if is_static:
            self.static_imports.append(body + (".*" if wildcard else ""))
            if not wildcard:
                owner, member = body.rsplit(".", 1)
                self._static_import_map[member] = owner.rsplit(".", 1)[-1]
            return
        self.imports.append(body + (".*" if wildcard else ""))
        if wildcard:
            self._wildcard_packages.add(body)
        else:
            self._known_classes.add(body.rsplit(".", 1)[-1])
            self._imported_classes.add(body.rsplit(".", 1)[-1])

    def _visit(self, node: Node) -> None:
        kind = node.type
        if kind in {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
        }:
            self._visit_class(node)
            return
        if kind == "field_declaration":
            self._register_field(node)
            return
        if kind in {"method_declaration", "constructor_declaration"}:
            self._visit_method(node)
            return
        if kind == "local_variable_declaration":
            self._visit_local_declaration(node)
            return
        if kind == "enhanced_for_statement":
            self._visit_enhanced_for(node)
            return
        if kind == "catch_formal_parameter":
            self._register_parameter(node)
            return
        if kind == "block":
            self._push_scope()
            for child in node.named_children:
                self._visit(child)
            self._pop_scope()
            return
        if kind == "method_invocation":
            self._record_call(node)
            # Visit nested calls in arguments and in the receiver chain.
            for child in node.named_children:
                if child.type != "identifier":
                    self._visit(child)
            return
        if kind == "object_creation_expression":
            self._record_creation(node)
            for child in node.named_children:
                self._visit(child)
            return
        if kind == "assignment_expression":
            self._visit_assignment(node)
            return
        for child in node.named_children:
            self._visit(child)

    def _visit_class(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        name = _text(self.source, name_node) if name_node is not None else "<anonymous>"
        self.classes.append(name)
        self._known_classes.add(name)
        self._project_classes.add(name)
        previous_class = self._current_class
        previous_method = self._current_method
        self._current_class = name
        self._current_method = None
        fields: dict[str, _Variable] = {}
        body = node.child_by_field_name("body")
        if body is not None:
            # Fields are visible throughout the class, including methods
            # declared before them.
            for child in body.named_children:
                if child.type == "field_declaration":
                    self._collect_field(child, fields)
        self._class_fields.append(fields)
        self._resolve_field_constants(fields)
        if body is not None:
            self._apply_constructor_constants(body, fields)
        previous_delegates = self._delegate_factories
        self._delegate_factories = {}
        if body is not None:
            self._collect_delegate_factories(body)
        self._push_scope()
        if body is not None:
            for child in body.named_children:
                if child.type == "field_declaration":
                    self._visit_field_initializers(child)
                    continue
                self._visit(child)
        self._pop_scope()
        self._class_fields.pop()
        self._delegate_factories = previous_delegates
        self._current_class = previous_class
        self._current_method = previous_method

    def _collect_field(self, node: Node, fields: dict[str, _Variable]) -> None:
        type_node = node.child_by_field_name("type")
        type_name = _simple_type(type_node, self.source)
        if type_name is None:
            return
        modifiers = _constants_from_modifiers(node, self.source)
        is_string = type_name in {"String", "java.lang.String"}
        for declarator in node.children_by_field_name("declarator"):
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            value_node = declarator.child_by_field_name("value")
            if name_node is None:
                continue
            name = _text(self.source, name_node)
            constant = None
            if is_string and value_node is not None and value_node.type == "string_literal":
                constant = _decode_java_string(_text(self.source, value_node))
            fields[name] = _Variable(
                type_name=type_name,
                constant=constant,
                final="final" in modifiers,
                constant_source=value_node,
                constant_state="pending" if value_node is not None else "none",
            )

    def _resolve_field_constants(self, fields: dict[str, _Variable]) -> None:
        for variable in fields.values():
            self._resolve_constant(variable)

    def _apply_constructor_constants(self, body: Node, fields: dict[str, _Variable]) -> None:
        """Apply a single constructor-assigned literal to a final field.

        Fields with different values across constructors remain unknown. This
        keeps the context local to the class and avoids object-sensitive
        tracking.
        """
        values: dict[str, set[str | int | float | bool]] = {}
        for constructor in body.named_children:
            if constructor.type != "constructor_declaration":
                continue
            stack = [constructor.child_by_field_name("body")]
            while stack:
                node = stack.pop()
                if node is None:
                    continue
                if node.type == "assignment_expression":
                    left = node.child_by_field_name("left")
                    right = node.child_by_field_name("right")
                    if left is not None and left.type == "field_access":
                        object_node = left.child_by_field_name("object")
                        field_node = left.child_by_field_name("field")
                        if (
                            object_node is not None
                            and field_node is not None
                            and _text(self.source, object_node) == "this"
                        ):
                            field = _text(self.source, field_node)
                            variable = fields.get(field)
                            if variable is not None and variable.final:
                                value = self._constant_value(right)
                                if value is not None:
                                    values.setdefault(field, set()).add(value)
                if node.type not in {
                    "class_declaration",
                    "interface_declaration",
                    "enum_declaration",
                }:
                    stack.extend(node.named_children)
        for field, candidates in values.items():
            if len(candidates) != 1:
                continue
            variable = fields[field]
            if variable.constant is not None:
                continue
            variable.constant = next(iter(candidates))
            variable.constant_state = "done"

    def _register_field(self, node: Node) -> None:
        if not self._class_fields:
            return
        self._collect_field(node, self._class_fields[-1])

    def _visit_field_initializers(self, node: Node) -> None:
        for declarator in node.children_by_field_name("declarator"):
            value = declarator.child_by_field_name("value")
            if value is not None:
                self._visit(value)

    def _visit_method(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        method_name = (
            _text(self.source, name_node)
            if name_node is not None
            else "<init>"
            if node.type == "constructor_declaration"
            else "<unknown>"
        )
        self.methods.append(
            f"{self._current_class}.{method_name}" if self._current_class else method_name
        )
        params = node.child_by_field_name("parameters")
        self._push_scope()
        self._current_method = method_name
        if params is not None:
            for child in params.named_children:
                if child.type == "formal_parameter":
                    self._register_parameter(child)
                elif child.type == "spread_parameter":
                    for nested in child.named_children:
                        if nested.type == "formal_parameter":
                            self._register_parameter(nested)
        body = node.child_by_field_name("body")
        if body is not None:
            self._visit(body)
        self._current_method = None
        self._pop_scope()

    def _register_parameter(self, node: Node) -> None:
        type_node = node.child_by_field_name("type")
        name_node = node.child_by_field_name("name")
        if name_node is None or type_node is None:
            return
        self._bind(_text(self.source, name_node), _simple_type(type_node, self.source))

    def _visit_local_declaration(self, node: Node) -> None:
        type_node = node.child_by_field_name("type")
        declared_type = _simple_type(type_node, self.source)
        modifiers = _constants_from_modifiers(node, self.source)
        for declarator in node.children_by_field_name("declarator"):
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            value_node = declarator.child_by_field_name("value")
            if name_node is None:
                continue
            name = _text(self.source, name_node)
            inferred = declared_type
            if declared_type == "var" and value_node is not None:
                inferred = self._resolve_type(value_node)
            constant = self._constant_value(value_node) if value_node is not None else None
            self._bind(name, inferred, constant=constant, final="final" in modifiers)
            if inferred:
                self.local_variables.append((name, inferred))
            self._bind_delegate_factory(name, inferred, value_node)
            if value_node is not None:
                self._visit(value_node)

    def _visit_enhanced_for(self, node: Node) -> None:
        type_node = node.child_by_field_name("type")
        name_node = node.child_by_field_name("name")
        self._push_scope()
        if name_node is not None:
            self._bind(_text(self.source, name_node), _simple_type(type_node, self.source))
        for child in node.named_children:
            if child != type_node and child != name_node:
                self._visit(child)
        self._pop_scope()

    def _visit_assignment(self, node: Node) -> None:
        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if left is not None and right is not None and left.type == "identifier":
            name = _text(self.source, left)
            resolved = self._resolve_type(right)
            constant = self._constant_value(right)
            self._update(name, resolved, constant=constant)
            self._bind_delegate_factory(name, resolved, right)
        for child in node.named_children:
            self._visit(child)

    # -- calls ------------------------------------------------------------
    def _record_call(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        method = _text(self.source, name_node)
        receiver_node = node.child_by_field_name("object")
        receiver_type: str | None
        receiver_is_type: bool
        if receiver_node is None:
            receiver_type = self._static_import_map.get(method)
            receiver_is_type = receiver_type is not None
        else:
            receiver_type, receiver_is_type = self._resolve_receiver(receiver_node)
        if receiver_type is None:
            return
        if not _JAVA_IDENTIFIER.match(receiver_type):
            return
        symbol = f"{receiver_type}.{method}"
        self.calls.append(symbol)
        authorized = self._authorized_type(receiver_type, receiver_node)
        args = self._arguments(node.child_by_field_name("arguments"))
        context: tuple[CallArgument, ...] = ()
        receiver_name = (
            _text(self.source, receiver_node)
            if receiver_node is not None and receiver_node.type == "identifier"
            else None
        )
        if receiver_name is not None:
            if method == "init" and receiver_type in {"Cipher", "SM2Engine", "GCMBlockCipher"}:
                self._call_contexts[receiver_name] = args
            if method != "getInstance":
                factory = self._factory_contexts.get(receiver_name, ())
                context = (
                    *context,
                    *(replace(arg, position=10 + arg.position) for arg in factory),
                )
            if method in {"doFinal", "update", "processBlock"} and receiver_type in {
                "Cipher",
                "SM2Engine",
                "GCMBlockCipher",
            }:
                context = (*self._call_contexts.get(receiver_name, ()), *context)
        if authorized:
            scope = (
                f"{self._current_class}.{self._current_method}"
                if self._current_class and self._current_method
                else self._current_class
            )
            for rule in self._rule_index.get(symbol, ()):
                expected_static = rule.metadata.get("static")
                if expected_static is True and not receiver_is_type:
                    continue
                if expected_static is False and receiver_is_type:
                    continue
                if rule.include_hints and not any(
                    any(hint in imported for hint in rule.include_hints)
                    for imported in (*self.imports, *self.static_imports)
                ):
                    continue
                self._emit(
                    rule,
                    symbol,
                    node,
                    args=args,
                    receiver=receiver_type,
                    scope=scope,
                    context=context,
                )
        if authorized and method == "getInstance" and receiver_is_type:
            # ``Cipher.getInstance(...)`` returns the receiver's own type. This
            # is what lets a later ``cipher.doFinal(...)`` be attributed without
            # guessing from the variable name.
            self._remember_factory_return(node, receiver_type)
        elif not authorized and method == "getInstance" and receiver_is_type:
            # A project helper such as ``CipherHelper.getInstance("AES/CBC/…")``
            # is not itself a JCA call, but the JCA-typed local it produces still
            # needs its configuration for the later receiver operations.
            self._remember_project_factory(node)

    def _record_creation(self, node: Node) -> None:
        type_node = node.child_by_field_name("type")
        type_name = _simple_type(type_node, self.source)
        if type_name is None:
            return
        self.object_creations.append(type_name)
        if not self._authorized_type(type_name, type_node):
            return
        symbol = f"{type_name}.<init>"
        args = self._arguments(node.child_by_field_name("arguments"))
        scope = (
            f"{self._current_class}.{self._current_method}"
            if self._current_class and self._current_method
            else self._current_class
        )
        for rule in self._rule_index.get(symbol, ()):
            self._emit(rule, symbol, node, args=args, receiver=type_name, scope=scope)

    def _remember_factory_return(self, node: Node, type_name: str) -> None:
        # Only local declarations are handled here. Assignment is handled by
        # _resolve_type when the declared type is `var`.
        parent = node.parent
        name: Node | None = None
        if parent is not None and parent.type == "variable_declarator":
            name = parent.child_by_field_name("name")
        elif parent is not None and parent.type == "assignment_expression":
            name = parent.child_by_field_name("left")
        if name is not None and name.type == "identifier":
            variable_name = _text(self.source, name)
            self._update(variable_name, type_name, constant=None)
            self._factory_contexts[variable_name] = self._arguments(
                node.child_by_field_name("arguments")
            )

    def _remember_project_factory(self, node: Node) -> None:
        """Bind a project ``getInstance`` factory's configuration to a JCA local.

        Only fires when the produced local is declared as a recognised JCA
        receiver type and the factory passes a string literal/constant. The
        string is stored verbatim; the semantic evaluator still decides whether
        it denotes a known algorithm, so an unrelated name cannot fabricate an
        attribution.
        """
        parent = node.parent
        name: Node | None = None
        if parent is not None and parent.type == "variable_declarator":
            name = parent.child_by_field_name("name")
        elif parent is not None and parent.type == "assignment_expression":
            right = parent.child_by_field_name("right")
            if right is not None and right.id == node.id:
                name = parent.child_by_field_name("left")
        if name is None or name.type != "identifier":
            return
        variable_name = _text(self.source, name)
        variable = self._lookup(variable_name)
        declared = variable.type_name if variable is not None else None
        if declared not in _PROJECT_FACTORY_RECEIVERS:
            return
        if not self._authorized_type(declared, None):
            return
        args = self._arguments(node.child_by_field_name("arguments"))
        if not any(
            arg.kind in {ArgumentKind.LITERAL, ArgumentKind.CONSTANT}
            and isinstance(arg.value, str)
            and arg.value
            for arg in args
        ):
            return
        self._factory_contexts[variable_name] = args

    def _assignment_target_name(self, node: Node) -> str | None:
        parent = node.parent
        if parent is None:
            return None
        if parent.type == "variable_declarator":
            name = parent.child_by_field_name("name")
            if name is not None and name.type == "identifier":
                return _text(self.source, name)
        elif parent.type == "assignment_expression":
            right = parent.child_by_field_name("right")
            left = parent.child_by_field_name("left")
            if (
                right is not None
                and right.id == node.id
                and left is not None
                and left.type == "identifier"
            ):
                return _text(self.source, left)
        return None

    def _collect_delegate_factories(self, body: Node) -> None:
        """Summarise project methods that merely return a configured JCA object.

        A method qualifies only when its declared return type is a JCA receiver,
        its body contains exactly one ``getInstance`` call carrying a crypto
        string, and its single ``return`` yields precisely that factory's
        result. The summary lets ``Cipher c = createCipher(...)`` inherit the
        factory configuration for the later ``c.doFinal(...)``.
        """
        for child in body.named_children:
            if child.type != "method_declaration":
                continue
            ret_type = _simple_type(child.child_by_field_name("type"), self.source)
            if ret_type not in _PROJECT_FACTORY_RECEIVERS:
                continue
            name_node = child.child_by_field_name("name")
            method_body = child.child_by_field_name("body")
            if name_node is None or method_body is None:
                continue
            factories: list[tuple[str | None, tuple[CallArgument, ...], Node]] = []
            returns: list[Node] = []
            stack = [method_body]
            while stack:
                node = stack.pop()
                if node.type == "method_invocation":
                    name = node.child_by_field_name("name")
                    if name is not None and _text(self.source, name) == "getInstance":
                        args = self._arguments(node.child_by_field_name("arguments"))
                        if any(
                            arg.kind in {ArgumentKind.LITERAL, ArgumentKind.CONSTANT}
                            and isinstance(arg.value, str)
                            and arg.value
                            for arg in args
                        ):
                            factories.append((self._assignment_target_name(node), args, node))
                elif node.type == "return_statement":
                    returns.append(node)
                stack.extend(node.named_children)
            if len(factories) != 1 or len(returns) != 1:
                continue
            target, args, factory_node = factories[0]
            returned = returns[0].named_children[0] if returns[0].named_children else None
            if returned is None:
                continue
            method_name = _text(self.source, name_node)
            if returned.id == factory_node.id or (
                returned.type == "identifier"
                and target is not None
                and _text(self.source, returned) == target
            ):
                self._delegate_factories[method_name] = args

    def _bind_delegate_factory(
        self, name: str, type_name: str | None, value_node: Node | None
    ) -> None:
        if type_name is None:
            variable = self._lookup(name)
            type_name = variable.type_name if variable is not None else None
        if type_name not in _PROJECT_FACTORY_RECEIVERS or value_node is None:
            return
        if value_node.type != "method_invocation":
            return
        method_node = value_node.child_by_field_name("name")
        if method_node is None:
            return
        args = self._delegate_factories.get(_text(self.source, method_node))
        if args is not None:
            self._factory_contexts[name] = args

    def _emit(
        self,
        rule: RuleDefinition,
        symbol: str,
        node: Node,
        *,
        args: tuple[CallArgument, ...],
        receiver: str | None,
        scope: str | None,
        context: tuple[CallArgument, ...] = (),
    ) -> None:
        excerpt = _text(self.source, node)
        if len(excerpt) > 500:
            excerpt = excerpt[:500]
        self.hits.append(
            Hit(
                rule_id=rule.rule_id,
                symbol=symbol,
                line_start=_line(node),
                line_end=_end_line(node),
                excerpt=excerpt,
                arguments=args,
                context=context,
                receiver=receiver,
                scope=scope,
                import_hints=tuple(self.imports),
            )
        )

    def _arguments(self, node: Node | None) -> tuple[CallArgument, ...]:
        if node is None:
            return ()
        arguments: list[CallArgument] = []
        for position, child in enumerate(node.named_children):
            arguments.append(self._argument(position, child))
        return tuple(arguments)

    def _argument(self, position: int, node: Node) -> CallArgument:
        kind = node.type
        text = _text(self.source, node)
        if kind == "string_literal":
            return CallArgument(
                position=position,
                kind=ArgumentKind.LITERAL,
                text=text,
                value=_decode_java_string(text),
            )
        if kind in {
            "decimal_integer_literal",
            "hex_integer_literal",
            "decimal_floating_point_literal",
            "hex_floating_point_literal",
            "true",
            "false",
        }:
            return CallArgument(
                position=position,
                kind=ArgumentKind.LITERAL,
                text=text,
                value=_literal_value(node, self.source),
            )
        if kind == "identifier":
            constant = self._constant(text)
            if constant is not None:
                return CallArgument(
                    position=position,
                    kind=ArgumentKind.CONSTANT,
                    text=text,
                    value=constant,
                )
            return CallArgument(
                position=position,
                kind=ArgumentKind.NAME,
                text=text,
                unknown_reason=f"Java 变量 {text} 的值无法静态确定",
            )
        if kind == "field_access":
            object_node = node.child_by_field_name("object")
            field_node = node.child_by_field_name("field")
            if object_node is not None and field_node is not None:
                field_receiver = _text(self.source, object_node)
                field = _text(self.source, field_node)
                if field_receiver == "this":
                    variable = self._field(field)
                    constant = (
                        self._resolve_constant(variable) if variable is not None else None
                    )
                    if constant is not None:
                        return CallArgument(
                            position=position,
                            kind=ArgumentKind.LITERAL,
                            text=field,
                            value=constant,
                        )
            # Enum/constant such as Cipher.ENCRYPT_MODE. Store the dotted
            # spelling; the semantic layer compares the last component.
            return CallArgument(
                position=position,
                kind=ArgumentKind.CONSTANT,
                text=text,
                value=text,
            )
        if kind == "object_creation_expression":
            type_node = node.child_by_field_name("type")
            type_name = _simple_type(type_node, self.source)
            return CallArgument(
                position=position,
                kind=ArgumentKind.NESTED_CALL,
                text=text,
                qualified=f"new {type_name}" if type_name else None,
                nested=self._arguments(node.child_by_field_name("arguments")),
            )
        if kind == "method_invocation":
            name_node = node.child_by_field_name("name")
            receiver_node = node.child_by_field_name("object")
            method = _text(self.source, name_node) if name_node is not None else ""
            receiver = self._receiver_text(receiver_node)
            qualified = f"{receiver}.{method}" if receiver else method
            return CallArgument(
                position=position,
                kind=ArgumentKind.NESTED_CALL,
                text=text,
                qualified=qualified,
                nested=self._arguments(node.child_by_field_name("arguments")),
            )
        if kind == "parenthesized_expression" and node.named_children:
            return self._argument(position, node.named_children[0])
        if kind == "cast_expression":
            value_node = node.child_by_field_name("value")
            if value_node is not None:
                return self._argument(position, value_node)
        constant = self._constant_value(node)
        if constant is not None:
            return CallArgument(
                position=position,
                kind=ArgumentKind.CONSTANT,
                text=text,
                value=constant,
            )
        return CallArgument(
            position=position,
            kind=ArgumentKind.EXPRESSION,
            text=text,
            unknown_reason=f"Java 表达式 {text[:60]} 未求值",
        )

    # -- resolution --------------------------------------------------------
    def _resolve_receiver(self, node: Node) -> tuple[str | None, bool]:
        text = _text(self.source, node)
        if "." in text and text.rsplit(".", 1)[-1][:1].isupper():
            simple = text.rsplit(".", 1)[-1]
            if simple in self._rule_classes and text.startswith(
                ("java.", "javax.", "org.bouncycastle.")
            ):
                return simple, True
        if node.type in {"scoped_identifier"}:
            return None, False
        if node.type == "identifier":
            name = _text(self.source, node)
            variable = self._lookup(name)
            if variable is not None:
                return variable.type_name, False
            if name == self._current_class:
                return name, True
            if name in self._known_classes:
                return name, True
            if name[:1].isupper():
                return name, True
            return None, False
        if node.type == "field_access":
            object_node = node.child_by_field_name("object")
            if object_node is not None:
                object_type, object_is_type = self._resolve_receiver(object_node)
                if object_is_type and object_type:
                    # ``Cipher.ENCRYPT_MODE``: the owner is a class.
                    return object_type, True
                if object_type:
                    # ``this.sig``: field types are tracked on the class.
                    field_name = (
                        _text(self.source, node.named_children[-1]) if node.named_children else ""
                    )
                    field = self._field(field_name)
                    if field is not None:
                        return field.type_name, False
            return None, False
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            method = _text(self.source, name_node) if name_node is not None else ""
            receiver_node = node.child_by_field_name("object")
            if receiver_node is not None:
                receiver_type, receiver_is_type = self._resolve_receiver(receiver_node)
                if method in {"getInstance", "getDefault"} and receiver_is_type:
                    return receiver_type, True
            return None, False
        if node.type == "object_creation_expression":
            return _simple_type(node.child_by_field_name("type"), self.source), False
        if node.type == "parenthesized_expression" and node.named_children:
            return self._resolve_receiver(node.named_children[0])
        if node.type == "cast_expression":
            return _simple_type(node.child_by_field_name("type"), self.source), False
        if node.type == "this":
            return self._current_class, False
        return None, False

    def _resolve_type(self, node: Node) -> str | None:
        if node.type == "object_creation_expression":
            return _simple_type(node.child_by_field_name("type"), self.source)
        if node.type == "identifier":
            name = _text(self.source, node)
            variable = self._lookup(name)
            if variable is not None:
                return variable.type_name
            if name in self._known_classes:
                return name
            return None
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            method = _text(self.source, name_node) if name_node is not None else ""
            receiver_node = node.child_by_field_name("object")
            if receiver_node is not None:
                receiver_type, receiver_is_type = self._resolve_receiver(receiver_node)
                if method in {"getInstance", "getDefault"} and receiver_is_type:
                    return receiver_type
            return None
        if node.type == "parenthesized_expression" and node.named_children:
            return self._resolve_type(node.named_children[0])
        if node.type == "cast_expression":
            return _simple_type(node.child_by_field_name("type"), self.source)
        if node.type == "this":
            return self._current_class
        return None

    def _receiver_text(self, node: Node | None) -> str | None:
        if node is None:
            return None
        if node.type in {"identifier", "field_access", "scoped_identifier"}:
            return _text(self.source, node)
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                return _text(self.source, name_node)
        return None

    # -- scope helpers -----------------------------------------------------
    def _push_scope(self) -> None:
        self._scopes.append({})

    def _pop_scope(self) -> None:
        if self._scopes:
            self._scopes.pop()

    def _bind(
        self,
        name: str,
        type_name: str | None,
        *,
        constant: str | int | float | bool | None = None,
        final: bool = False,
    ) -> None:
        if not self._scopes:
            self._push_scope()
        self._scopes[-1][name] = _Variable(
            type_name=type_name,
            constant=constant,
            final=final,
            constant_state="done",
        )
        self._call_contexts.pop(name, None)
        self._factory_contexts.pop(name, None)

    def _lookup(self, name: str) -> _Variable | None:
        for scope in reversed(self._scopes):
            if name in scope:
                return scope[name]
        if self._class_fields:
            return self._class_fields[-1].get(name)
        return None

    def _field(self, name: str) -> _Variable | None:
        if self._class_fields:
            return self._class_fields[-1].get(name)
        return None

    def _authorized_type(self, type_name: str, node: Node | None) -> bool:
        """Whether a class spelling is traceable to an import/FQN/JDK package.

        A project may declare its own ``Signature`` class. Matching it against
        ``java.security.Signature`` rules would be attribution by capitalisation,
        so a simple name without a matching import is deliberately not enough.
        Fully-qualified JCA/Bouncy Castle names and wildcard imports from those
        packages are accepted; current-project classes are not.
        """
        if node is not None:
            text = _text(self.source, node)
            if (
                "." in text
                and text.rsplit(".", 1)[-1] == type_name
                and text.startswith(("java.", "javax.", "org.bouncycastle."))
            ):
                return True
        if type_name in self._project_classes:
            return False
        if type_name in self._imported_classes:
            return True
        if self.package:
            for prefix in ("java.security", "javax.crypto", "java.math"):
                if self.package == prefix or self.package.startswith(prefix + "."):
                    return True
        if type_name in self._rule_classes:
            for wildcard in self._wildcard_packages:
                if wildcard.startswith(("java.", "javax.", "org.bouncycastle.")):
                    return True
        return False

    def _constant(self, name: str) -> str | int | float | bool | None:
        variable = self._lookup(name)
        return self._resolve_constant(variable) if variable is not None else None

    def _resolve_constant(self, variable: _Variable) -> str | int | float | bool | None:
        if variable.constant_state == "done":
            return variable.constant
        if variable.constant_state in {"evaluating", "failed"}:
            return None
        source = variable.constant_source
        if source is None:
            variable.constant_state = "done"
            return variable.constant
        # Compile-time Java constants require final fields/locals. A plain
        # variable that is assigned a literal is still accepted, preserving the
        # previous literal-only behaviour, but a mutable expression such as
        # ``String alg = prefix + "AES"`` is not propagated.
        if not variable.final and source.type not in {
            "string_literal",
            "decimal_integer_literal",
            "hex_integer_literal",
            "decimal_floating_point_literal",
            "hex_floating_point_literal",
            "true",
            "false",
        }:
            variable.constant_state = "done"
            variable.constant = None
            return None
        variable.constant_state = "evaluating"
        value = self._constant_value(source)
        variable.constant = value
        variable.constant_state = "done" if value is not None else "failed"
        return value

    def _constant_value(self, node: Node | None) -> str | int | float | bool | None:
        if node is None:
            return None
        if node.type in {
            "string_literal",
            "decimal_integer_literal",
            "hex_integer_literal",
            "decimal_floating_point_literal",
            "hex_floating_point_literal",
            "true",
            "false",
        }:
            return _literal_value(node, self.source)
        if node.type == "identifier":
            variable = self._lookup(_text(self.source, node))
            return self._resolve_constant(variable) if variable is not None else None
        if node.type == "field_access":
            object_node = node.child_by_field_name("object")
            field_node = node.child_by_field_name("field")
            if object_node is None or field_node is None:
                return None
            owner = _text(self.source, object_node)
            if owner not in {"this", self._current_class}:
                return None
            variable = self._field(_text(self.source, field_node))
            return self._resolve_constant(variable) if variable is not None else None
        if node.type == "parenthesized_expression" and node.named_children:
            return self._constant_value(node.named_children[0])
        if node.type == "cast_expression":
            return self._constant_value(node.child_by_field_name("value"))
        if node.type == "unary_expression":
            operand = self._constant_value(node.child_by_field_name("operand"))
            if not isinstance(operand, (int, float)) or isinstance(operand, bool):
                return None
            unary_operator = _text(self.source, node).lstrip()[:1]
            if unary_operator == "-":
                return -operand
            if unary_operator == "+":
                return operand
            return None
        if node.type == "binary_expression":
            left = self._constant_value(node.child_by_field_name("left"))
            right = self._constant_value(node.child_by_field_name("right"))
            if left is None or right is None:
                return None
            binary_operator = _binary_operator(node, self.source)
            if binary_operator is None:
                return None
            if binary_operator == "+":
                if isinstance(left, str) or isinstance(right, str):
                    return _java_string(left) + _java_string(right)
                if isinstance(left, bool) or isinstance(right, bool):
                    return None
                if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                    return left + right
            if isinstance(left, bool) or isinstance(right, bool):
                return None
            if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
                return None
            try:
                if binary_operator == "-":
                    return left - right
                if binary_operator == "*":
                    return left * right
                if binary_operator == "/":
                    return None if right == 0 else left / right
                if binary_operator == "%":
                    return None if right == 0 else left % right
                if binary_operator == "<<":
                    return int(left) << int(right)
                if binary_operator == ">>":
                    return int(left) >> int(right)
                if binary_operator == "&":
                    return int(left) & int(right)
                if binary_operator == "|":
                    return int(left) | int(right)
                if binary_operator == "^":
                    return int(left) ^ int(right)
            except OverflowError:
                return None
            except ValueError:
                return None
            return None
        if node.type == "conditional_expression":
            condition = self._constant_value(node.child_by_field_name("condition"))
            if not isinstance(condition, bool):
                return None
            branch = node.child_by_field_name("consequence" if condition else "alternative")
            return self._constant_value(branch)
        return None

    def _update(
        self,
        name: str,
        type_name: str | None,
        *,
        constant: str | int | float | bool | None,
    ) -> None:
        variable = self._lookup(name)
        if variable is None:
            return
        if type_name:
            variable.type_name = type_name
        if variable.final and constant is None:
            return
        variable.constant = constant
        if constant is None:
            self._call_contexts.pop(name, None)
            self._factory_contexts.pop(name, None)


def _syntax_errors(root: Node) -> tuple[str, ...]:
    errors: list[str] = []
    stack = [root]
    while stack and len(errors) < _MISSING_NODE_LIMIT:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            errors.append(f"line {_line(node)}: {node.type}")
        stack.extend(reversed(node.children))
    return tuple(errors)


def parse_java_source(text: str) -> tuple[JavaSource, Node | None, bytes]:
    """Parse one Java source string without running any build tool."""
    encoded = text.encode("utf-8")
    tree = _parser().parse(encoded)
    root = tree.root_node
    errors = _syntax_errors(root)
    source = JavaSource(
        parse_ok=not root.has_error,
        parse_error=None if not errors else "; ".join(errors[:3]),
        syntax_errors=errors,
    )
    if not root.has_error:
        walker = _JavaWalker(encoded, ())
        walker.run(root)
        source.package = walker.package
        source.imports = tuple(walker.imports)
        source.static_imports = tuple(walker.static_imports)
        source.classes = tuple(walker.classes)
        source.methods = tuple(walker.methods)
        source.object_creations = tuple(walker.object_creations)
        source.calls = tuple(walker.calls)
        source.local_variables = tuple(walker.local_variables)
    return source, root, encoded


def detect_java(text: str, rules: tuple[RuleDefinition, ...]) -> FileResult:
    """Parse Java and match only explicitly configured Java method rules."""
    encoded = text.encode("utf-8")
    tree = _parser().parse(encoded)
    root = tree.root_node
    result = FileResult(parse_ok=not root.has_error)
    if root.has_error:
        errors = _syntax_errors(root)
        result.parse_error = "; ".join(errors[:3]) if errors else "Java syntax error"
        result.error_count = len(errors)
        result.notes.append("Java 文件存在语法错误；不使用标识符回退，避免把解析失败误报为调用")
        return result
    if not rules:
        # Structural parse only. Still record the structural success so
        # scan coverage can distinguish "parsed, no rules" from "not analysed".
        return result
    walker = _JavaWalker(encoded, rules)
    walker.run(root)
    result.hits = walker.hits
    result.notes = walker.notes
    result.includes = tuple(walker.imports)
    return result
