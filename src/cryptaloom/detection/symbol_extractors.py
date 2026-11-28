"""Per-language symbol and call-site extraction.

Only declarations and call expressions are collected here. Whether a call
targets a function in this project is decided later by
:mod:`cryptaloom.detection.call_resolver`; a detector must never guess across
files.
"""

from __future__ import annotations

import ast
import re
from dataclasses import replace
from typing import Any

from cryptaloom.core.enums import ArgumentKind, SourceLanguage
from cryptaloom.detection.models import CallArgument
from cryptaloom.detection.symbols import (
    CallSiteRecord,
    FieldBridge,
    FileSymbols,
    ImportRecord,
    ParameterRecord,
    SymbolKind,
    SymbolRecord,
    callsite_key,
    java_propagation_configuration,
    normalise_path,
    normalise_propagated_value,
    signature_fingerprint,
    symbol_key,
)

__all__ = ["extract_c", "extract_java", "extract_python"]

_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:/-]+$")
_STRING_LIMIT = 64


def _module_name(path: str) -> str:
    value = normalise_path(path)
    if value.endswith(".py"):
        value = value[:-3]
    elif value.endswith(".pyi"):
        value = value[:-4]
    parts = [part for part in value.split("/") if part]
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _safe_text(text: str, limit: int = _STRING_LIMIT) -> str:
    cleaned = " ".join(text.split())
    return cleaned[:limit]


def _literal_argument(node: Any, position: int, keyword: str | None = None) -> CallArgument:
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, str):
            normalised = normalise_propagated_value(value)
            text = "<string>" if normalised is None else str(normalised)
            return CallArgument(
                position=position,
                kind=ArgumentKind.LITERAL,
                text=text,
                value=normalised,
                keyword=keyword,
            )
        if isinstance(value, (int, float, bool)):
            return CallArgument(
                position=position,
                kind=ArgumentKind.LITERAL,
                text=str(value),
                value=value,
                keyword=keyword,
            )
        if value is None:
            return CallArgument(
                position=position, kind=ArgumentKind.LITERAL, text="None", keyword=keyword
            )
        return CallArgument(
            position=position,
            kind=ArgumentKind.UNKNOWN,
            text="<literal>",
            keyword=keyword,
            unknown_reason="unsupported literal",
        )
    if isinstance(node, ast.Name):
        return CallArgument(
            position=position, kind=ArgumentKind.NAME, text=node.id, keyword=keyword
        )
    if isinstance(node, ast.Call):
        return CallArgument(
            position=position,
            kind=ArgumentKind.NESTED_CALL,
            text=_safe_text(ast.unparse(node.func)),
            keyword=keyword,
        )
    if isinstance(node, ast.Attribute):
        return CallArgument(
            position=position,
            kind=ArgumentKind.EXPRESSION,
            text=_safe_text(ast.unparse(node)),
            keyword=keyword,
        )
    if isinstance(node, ast.Starred):
        return CallArgument(
            position=position,
            kind=ArgumentKind.UNKNOWN,
            text="*",
            keyword=keyword,
            unknown_reason="star expansion is not bindable",
        )
    return CallArgument(
        position=position,
        kind=ArgumentKind.EXPRESSION,
        text="<expression>",
        keyword=keyword,
    )


def _python_parameters(arguments: ast.arguments) -> tuple[ParameterRecord, ...]:
    records: list[ParameterRecord] = []
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults_at = len(positional) - len(arguments.defaults)
    for index, argument in enumerate(positional):
        type_hint = (
            None
            if argument.annotation is None
            else _safe_text(ast.unparse(argument.annotation), 80)
        )
        default_kind = None
        if index >= defaults_at:
            default_kind = (
                "literal"
                if isinstance(arguments.defaults[index - defaults_at], ast.Constant)
                else "expression"
            )
        records.append(
            ParameterRecord(
                name=argument.arg,
                position=index,
                type_hint=type_hint,
                default_kind=default_kind,
            )
        )
    if arguments.vararg is not None:
        records.append(
            ParameterRecord(
                name=arguments.vararg.arg,
                position=len(positional),
                kind="varargs",
            )
        )
    for offset, argument in enumerate(arguments.kwonlyargs):
        default_kind = None
        default = arguments.kw_defaults[offset]
        if default is not None:
            default_kind = "literal" if isinstance(default, ast.Constant) else "expression"
        records.append(
            ParameterRecord(
                name=argument.arg,
                position=len(records),
                type_hint=None
                if argument.annotation is None
                else _safe_text(ast.unparse(argument.annotation), 80),
                default_kind=default_kind,
                kind="keyword_only",
            )
        )
    if arguments.kwarg is not None:
        records.append(
            ParameterRecord(
                name=arguments.kwarg.arg,
                position=len(records),
                kind="kwargs",
            )
        )
    return tuple(records)


def _strip_implicit_receiver(
    parameters: tuple[ParameterRecord, ...],
) -> tuple[ParameterRecord, ...]:
    """Drop ``self``/``cls`` so call arity matches the visible arguments."""
    if not parameters or parameters[0].name not in {"self", "cls"}:
        return parameters
    return tuple(
        replace(parameter, position=index) for index, parameter in enumerate(parameters[1:])
    )


def _python_decorator_kind(node: ast.FunctionDef | ast.AsyncFunctionDef) -> SymbolKind:
    for decorator in node.decorator_list:
        name = (
            decorator.id
            if isinstance(decorator, ast.Name)
            else (decorator.attr if isinstance(decorator, ast.Attribute) else "")
        )
        if name == "staticmethod":
            return SymbolKind.STATIC_METHOD
        if name == "classmethod":
            return SymbolKind.CLASS_METHOD
    if node.name == "__init__":
        return SymbolKind.CONSTRUCTOR
    return SymbolKind.METHOD


class _PythonCallCollector:
    def __init__(
        self,
        path: str,
        module: str,
        caller: str | None,
        owner: str | None,
    ) -> None:
        self.path = path
        self.module = module
        self.caller = caller
        self.owner = owner
        self.calls: list[CallSiteRecord] = []
        self._line_ordinal: dict[tuple[int, str], int] = {}

    def collect(self, body: list[ast.stmt]) -> None:
        for statement in body:
            self._walk(statement)

    def _walk(self, node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Call):
            self._record(node)
        for child in ast.iter_child_nodes(node):
            self._walk(child)

    def _record(self, node: ast.Call) -> None:
        expression = _safe_text(ast.unparse(node.func), 200)
        arguments: list[CallArgument] = []
        for index, argument in enumerate(node.args):
            arguments.append(_literal_argument(argument, index))
        for keyword in node.keywords:
            name = keyword.arg
            arguments.append(_literal_argument(keyword.value, len(arguments), keyword=name))
        receiver: str | None = None
        call_kind = "direct"
        if isinstance(node.func, ast.Attribute):
            call_kind = "method"
            value = node.func.value
            if isinstance(value, ast.Name):
                if value.id == "self" and self.owner:
                    receiver = self.owner
                elif value.id and value.id[:1].isupper():
                    receiver = value.id
            elif isinstance(value, ast.Call):
                receiver = _call_type_name(value)
        key = (node.lineno, expression)
        ordinal = self._line_ordinal.get(key, 0)
        self._line_ordinal[key] = ordinal + 1
        self.calls.append(
            CallSiteRecord(
                callsite_key=callsite_key(self.path, node.lineno, self.caller, expression, ordinal),
                path=self.path,
                line_start=node.lineno,
                line_end=getattr(node, "end_lineno", None) or node.lineno,
                caller_symbol_key=self.caller,
                callee_expression=expression,
                receiver_type_hint=receiver,
                arguments=tuple(arguments),
                call_kind=call_kind,
            )
        )


def _call_type_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def extract_python(text: str, path: str) -> FileSymbols:
    normalised = normalise_path(path)
    module = _module_name(normalised)
    package = module.rsplit(".", 1)[0] if "." in module else ""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, MemoryError) as exc:
        return FileSymbols(
            path=normalised,
            language=SourceLanguage.PYTHON,
            module_name=module,
            package=package,
            limitations=(f"parse failed: {type(exc).__name__}",),
        )

    imports: list[ImportRecord] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(
                    ImportRecord(module=alias.name, alias=alias.asname or alias.name.split(".")[0])
                )
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            for alias in node.names:
                imports.append(
                    ImportRecord(
                        module=base,
                        name=None if alias.name == "*" else alias.name,
                        alias=alias.asname or (None if alias.name == "*" else alias.name),
                        level=node.level,
                        wildcard=alias.name == "*",
                    )
                )

    symbols: list[SymbolRecord] = []
    calls: list[CallSiteRecord] = []
    ordinal: dict[tuple[str, str], int] = {}

    def visit(
        statements: list[ast.stmt],
        class_stack: tuple[str, ...],
        function_stack: tuple[str, ...],
        in_class_body: bool = False,
    ) -> None:
        for statement in statements:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parameters = _python_parameters(statement.args)
                if in_class_body:
                    parameters = _strip_implicit_receiver(parameters)
                return_type = (
                    None
                    if statement.returns is None
                    else _safe_text(ast.unparse(statement.returns), 80)
                )
                qualified = ".".join(
                    [
                        part
                        for part in (*((module,) if module else ()), *class_stack, statement.name)
                        if part
                    ]
                )
                kind = _python_decorator_kind(statement) if in_class_body else SymbolKind.FUNCTION
                fingerprint = signature_fingerprint(statement.name, parameters, return_type)
                duplicate = ordinal.get((qualified, fingerprint), 0)
                ordinal[(qualified, fingerprint)] = duplicate + 1
                key = symbol_key(
                    SourceLanguage.PYTHON,
                    normalised,
                    qualified,
                    fingerprint,
                    duplicate,
                )
                owner = class_stack[-1] if in_class_body else None
                symbols.append(
                    SymbolRecord(
                        symbol_key=key,
                        language=SourceLanguage.PYTHON,
                        symbol_kind=kind,
                        name=statement.name,
                        qualified_name=qualified,
                        path=normalised,
                        line_start=statement.lineno,
                        line_end=getattr(statement, "end_lineno", None) or statement.lineno,
                        parameters=parameters,
                        return_type=return_type,
                        parent_symbol_key=function_stack[-1] if function_stack else None,
                        owner_name=owner,
                        signature_fingerprint=fingerprint,
                        resolution_hints=tuple(f"module:{module}" for _ in (0,) if module),
                    )
                )
                collector = _PythonCallCollector(normalised, module, key, owner)
                collector.collect(statement.body)
                calls.extend(collector.calls)
                visit(statement.body, class_stack, (*function_stack, key), False)
            elif isinstance(statement, ast.ClassDef):
                visit(statement.body, (*class_stack, statement.name), function_stack, True)

    # Module-level calls are collected separately so a function body is never
    # counted twice (once for the module and once for the function).
    module_calls = _PythonCallCollector(normalised, module, None, None)
    module_body = [
        statement
        for statement in tree.body
        if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    module_calls.collect(module_body)
    calls.extend(module_calls.calls)
    visit(tree.body, (), ())

    return FileSymbols(
        path=normalised,
        language=SourceLanguage.PYTHON,
        module_name=module,
        package=package,
        symbols=tuple(symbols),
        calls=tuple(calls),
        imports=tuple(imports),
    )


# --------------------------------------------------------------------------- #
# Java
# --------------------------------------------------------------------------- #


def _java_text(source: bytes, node: Any) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _java_string(node: Any, source: bytes) -> str | None:
    if node is None:
        return None
    text = _java_text(source, node).strip()
    return text or None


def _java_package_and_imports(source: bytes, root: Any) -> tuple[str, list[ImportRecord]]:
    package = ""
    imports: list[ImportRecord] = []
    for node in root.children:
        if node.type == "package_declaration":
            package = _java_text(source, node).removeprefix("package").strip().rstrip(";").strip()
        elif node.type == "import_declaration":
            raw = _java_text(source, node).strip().rstrip(";")
            static = raw.startswith("import static ")
            body = raw.removeprefix("import static " if static else "import ").strip()
            wildcard = body.endswith(".*")
            if wildcard:
                body = body[:-2]
            if not body:
                continue
            if static:
                owner, _, member = body.rpartition(".")
                imports.append(
                    ImportRecord(
                        module=owner,
                        name=member or None,
                        alias=member or None,
                        static=True,
                    )
                )
            else:
                imports.append(
                    ImportRecord(
                        module=body,
                        wildcard=wildcard,
                        alias=body.rsplit(".", 1)[-1] if not wildcard else None,
                    )
                )
    return package, imports


def _java_parameters(source: bytes, node: Any) -> tuple[ParameterRecord, ...]:
    parameters_node = node.child_by_field_name("parameters")
    if parameters_node is None:
        return ()
    records: list[ParameterRecord] = []
    for child in parameters_node.named_children:
        if child.type != "formal_parameter":
            continue
        type_node = child.child_by_field_name("type")
        name_node = child.child_by_field_name("name")
        records.append(
            ParameterRecord(
                name=_java_string(name_node, source) or f"arg{len(records)}",
                position=len(records),
                type_hint=_java_string(type_node, source),
                default_kind=None,
            )
        )
    return tuple(records)


def _java_local_types(source: bytes, body: Any) -> dict[str, str]:
    types: dict[str, str] = {}
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type == "local_variable_declaration":
            type_text = _java_string(node.child_by_field_name("type"), source)
            for declarator in node.named_children:
                if declarator.type == "variable_declarator":
                    name = _java_string(declarator.child_by_field_name("name"), source)
                    if name and type_text:
                        types[name] = type_text
        if node.type not in {"method_declaration", "constructor_declaration", "class_declaration"}:
            stack.extend(node.named_children)
    return types


def _java_field_constants(source: bytes, body: Any) -> dict[str, str]:
    """Collect same-class ``static final String`` literal initializers."""
    constants: dict[str, str] = {}
    for child in body.named_children:
        if child.type != "field_declaration":
            continue
        modifiers = child.child_by_field_name("modifiers")
        if modifiers is None:
            modifiers = next(
                (candidate for candidate in child.named_children if candidate.type == "modifiers"),
                None,
            )
        modifier_text = _java_text(source, modifiers) if modifiers is not None else ""
        if not {"static", "final"}.issubset(modifier_text.split()):
            continue
        type_text = _java_string(child.child_by_field_name("type"), source) or ""
        if type_text not in {"String", "java.lang.String"}:
            continue
        for declarator in child.named_children:
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            value_node = declarator.child_by_field_name("value")
            if name_node is None or value_node is None or value_node.type != "string_literal":
                continue
            name = _java_string(name_node, source)
            raw = _java_text(source, value_node).strip()
            if name and len(raw) >= 2 and raw[0] == raw[-1] == '"':
                constants[name] = raw[1:-1]
    return constants


def _java_constant_text(
    source: bytes,
    node: Any,
    constants: dict[str, str],
    class_names: tuple[str, ...],
    instance_constants: dict[str, str] | None = None,
) -> str | None:
    if node.type == "identifier":
        name = _java_string(node, source)
        if name in constants:
            return constants[name]
        return (instance_constants or {}).get(name or "")
    if node.type == "field_access":
        field_node = node.child_by_field_name("field")
        object_node = node.child_by_field_name("object")
        field = _java_string(field_node, source)
        receiver = _java_string(object_node, source)
        if field and receiver == "this":
            return constants.get(field) or (instance_constants or {}).get(field)
        if field and receiver in class_names:
            return constants.get(field)
    return None


def _java_modifier_text(source: bytes, node: Any) -> str:
    modifiers = node.child_by_field_name("modifiers")
    if modifiers is None:
        modifiers = next(
            (candidate for candidate in node.named_children if candidate.type == "modifiers"),
            None,
        )
    return _java_text(source, modifiers) if modifiers is not None else ""


def _java_instance_field_constants(
    source: bytes,
    body: Any,
    constants: dict[str, str],
    class_names: tuple[str, ...],
) -> dict[str, str]:
    """Collect final String fields with one provable class-local value.

    This is deliberately narrower than general field tracking: only a literal
    initializer or a single constructor assignment (``this.field = ...``) is
    accepted. Mutable fields and fields with competing values stay unknown.
    """
    final_fields: set[str] = set()
    values: dict[str, set[str]] = {}
    for child in body.named_children:
        if child.type != "field_declaration":
            continue
        modifier_text = _java_modifier_text(source, child)
        if "final" not in modifier_text.split() or "static" in modifier_text.split():
            continue
        type_text = _java_string(child.child_by_field_name("type"), source) or ""
        if type_text not in {"String", "java.lang.String"}:
            continue
        for declarator in child.named_children:
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            value_node = declarator.child_by_field_name("value")
            name = _java_string(name_node, source)
            if not name:
                continue
            final_fields.add(name)
            if value_node is None or value_node.type != "string_literal":
                continue
            raw = _java_text(source, value_node).strip()
            if len(raw) >= 2 and raw[0] == raw[-1] == '"':
                values.setdefault(name, set()).add(raw[1:-1])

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
                field = None
                if left is not None and left.type == "field_access":
                    object_node = left.child_by_field_name("object")
                    if _java_string(object_node, source) == "this":
                        field = _java_string(left.child_by_field_name("field"), source)
                if field in final_fields and right is not None:
                    if right.type == "string_literal":
                        raw = _java_text(source, right).strip()
                        constant = (
                            raw[1:-1]
                            if len(raw) >= 2 and raw[0] == raw[-1] == '"'
                            else None
                        )
                    else:
                        constant = _java_constant_text(source, right, constants, class_names)
                    if constant is not None:
                        values.setdefault(field, set()).add(constant)
            if node.type not in {"class_declaration", "interface_declaration", "enum_declaration"}:
                stack.extend(node.named_children)

    return {
        name: next(iter(field_values))
        for name, field_values in values.items()
        if name in final_fields and len(field_values) == 1
    }


def _java_argument(
    source: bytes,
    node: Any,
    position: int,
    constants: dict[str, str],
    class_names: tuple[str, ...],
    instance_constants: dict[str, str] | None = None,
    type_env: dict[str, str] | None = None,
) -> CallArgument:
    env = type_env or {}
    constant = _java_constant_text(
        source, node, constants, class_names, instance_constants
    )
    if constant is not None:
        normalised = normalise_propagated_value(constant, language=SourceLanguage.JAVA)
        configuration = java_propagation_configuration(constant)
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text="<constant>" if normalised is None else str(normalised),
            value=normalised,
            configuration=configuration,
            type_hint="String",
        )
    if node.type == "string_literal":
        raw = _java_text(source, node).strip()
        raw_value = raw[1:-1] if len(raw) >= 2 and raw[0] == raw[-1] == '"' else raw
        normalised = normalise_propagated_value(raw_value, language=SourceLanguage.JAVA)
        configuration = java_propagation_configuration(raw_value)
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text="<string>" if normalised is None else str(normalised),
            value=normalised,
            configuration=configuration,
            type_hint="String",
        )
    if node.type in {
        "decimal_integer_literal",
        "hex_integer_literal",
        "decimal_floating_point_literal",
        "true",
        "false",
    }:
        text = _java_text(source, node).strip()
        literal_value: Any = text
        if node.type == "true":
            literal_value = True
            literal_type = "boolean"
        elif node.type == "false":
            literal_value = False
            literal_type = "boolean"
        elif node.type == "decimal_floating_point_literal":
            literal_type = "float" if text[-1:] in {"f", "F"} else "double"
            try:
                literal_value = float(text.rstrip("fFdD"))
            except ValueError:
                literal_value = text
        else:
            literal_type = "long" if text[-1:] in {"l", "L"} else "int"
            try:
                literal_value = int(text.rstrip("lL"), 0)
            except ValueError:
                literal_value = text
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text=_safe_text(str(literal_value)),
            value=literal_value,
            type_hint=literal_type,
        )
    if node.type == "identifier":
        name = _safe_text(_java_text(source, node))
        return CallArgument(
            position=position,
            kind=ArgumentKind.NAME,
            text=name,
            type_hint=env.get(name),
        )
    if node.type == "object_creation_expression":
        type_name = _java_string(node.child_by_field_name("type"), source)
        return CallArgument(
            position=position,
            kind=ArgumentKind.NESTED_CALL,
            text="<call>",
            type_hint=type_name,
        )
    if node.type == "method_invocation":
        return CallArgument(
            position=position,
            kind=ArgumentKind.NESTED_CALL,
            text="<call>",
        )
    if node.type == "this":
        return CallArgument(
            position=position,
            kind=ArgumentKind.EXPRESSION,
            text="<expression>",
            type_hint=env.get("this"),
        )
    return CallArgument(position=position, kind=ArgumentKind.EXPRESSION, text="<expression>")


def _java_assignment_target(source: bytes, node: Any) -> tuple[str | None, bool]:
    """Return (assigned variable/field, is_direct_return) for a call node."""
    parent = node.parent
    if parent is None:
        return None, False
    if parent.type == "variable_declarator":
        name_node = parent.child_by_field_name("name")
        if name_node is not None and name_node.type == "identifier":
            return _java_string(name_node, source), False
    if parent.type == "assignment_expression":
        right = parent.child_by_field_name("right")
        if right is not None and right.id == node.id:
            left = parent.child_by_field_name("left")
            if left is not None:
                if left.type == "identifier":
                    return _java_string(left, source), False
                if left.type == "field_access":
                    obj = left.child_by_field_name("object")
                    fld = left.child_by_field_name("field")
                    if obj is not None and _java_string(obj, source) == "this":
                        field = _java_string(fld, source)
                        if field:
                            return f"this.{field}", False
    if parent.type == "return_statement":
        return None, True
    return None, False


def _java_constructor_field_assignments(
    source: bytes, body: Any, param_names: set[str]
) -> list[tuple[str, str]]:
    """Direct ``this.field = parameter`` assignments in a constructor body."""
    found: list[tuple[str, str]] = []
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type == "assignment_expression":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            if (
                left is not None
                and left.type == "field_access"
                and right is not None
                and right.type == "identifier"
            ):
                obj = left.child_by_field_name("object")
                fld = left.child_by_field_name("field")
                param = _java_string(right, source)
                if (
                    obj is not None
                    and _java_string(obj, source) == "this"
                    and param in param_names
                ):
                    field_name = _java_string(fld, source)
                    if field_name:
                        found.append((field_name, param))
        stack.extend(node.named_children)
    return found


def _java_call_sites(
    source: bytes,
    body: Any,
    path: str,
    caller: str,
    owner: str,
    constants: dict[str, str],
    class_names: tuple[str, ...],
    instance_constants: dict[str, str] | None = None,
    param_types: dict[str, str] | None = None,
) -> list[CallSiteRecord]:
    local_types = _java_local_types(source, body)
    type_env = {**(param_types or {}), **local_types}
    if owner:
        type_env["this"] = owner
    calls: list[CallSiteRecord] = []
    ordinaries: dict[tuple[int, str], int] = {}
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type == "method_invocation":
            name_node = node.child_by_field_name("name")
            name = _java_string(name_node, source) or ""
            object_node = node.child_by_field_name("object")
            receiver_text = _java_string(object_node, source) if object_node is not None else None
            receiver_type = None
            if object_node is not None:
                if object_node.type == "this":
                    receiver_type = owner
                elif object_node.type == "object_creation_expression":
                    receiver_type = _java_string(object_node.child_by_field_name("type"), source)
                elif object_node.type == "identifier":
                    receiver_type = local_types.get(receiver_text or "")
                    if receiver_type is None and receiver_text and receiver_text[:1].isupper():
                        receiver_type = receiver_text
            expression = f"{receiver_text}.{name}" if receiver_text else name
            arguments_node = node.child_by_field_name("arguments")
            arguments = (
                tuple(
                    _java_argument(
                        source, child, index, constants, class_names, instance_constants, type_env
                    )
                    for index, child in enumerate(arguments_node.named_children)
                )
                if arguments_node is not None
                else ()
            )
            assigned_to, is_return = _java_assignment_target(source, node)
            key = (node.start_point[0] + 1, expression)
            ordinal = ordinaries.get(key, 0)
            ordinaries[key] = ordinal + 1
            calls.append(
                CallSiteRecord(
                    callsite_key=callsite_key(
                        path, node.start_point[0] + 1, caller, expression, ordinal
                    ),
                    path=path,
                    line_start=node.start_point[0] + 1,
                    line_end=node.end_point[0] + 1,
                    caller_symbol_key=caller,
                    callee_expression=expression[:200],
                    receiver_type_hint=receiver_type,
                    arguments=arguments,
                    call_kind="method" if object_node is not None else "direct",
                    assigned_to=assigned_to,
                    is_return_value=is_return,
                )
            )
        elif node.type == "object_creation_expression":
            type_node = node.child_by_field_name("type")
            type_name = _java_string(type_node, source) or ""
            arguments_node = node.child_by_field_name("arguments")
            arguments = (
                tuple(
                    _java_argument(
                        source, child, index, constants, class_names, instance_constants, type_env
                    )
                    for index, child in enumerate(arguments_node.named_children)
                )
                if arguments_node is not None
                else ()
            )
            assigned_to, is_return = _java_assignment_target(source, node)
            expression = f"new {type_name}"
            key = (node.start_point[0] + 1, expression)
            ordinal = ordinaries.get(key, 0)
            ordinaries[key] = ordinal + 1
            calls.append(
                CallSiteRecord(
                    callsite_key=callsite_key(
                        path, node.start_point[0] + 1, caller, expression, ordinal
                    ),
                    path=path,
                    line_start=node.start_point[0] + 1,
                    line_end=node.end_point[0] + 1,
                    caller_symbol_key=caller,
                    callee_expression=expression[:200],
                    receiver_type_hint=type_name or None,
                    arguments=arguments,
                    call_kind="constructor",
                    assigned_to=assigned_to,
                    is_return_value=is_return,
                )
            )
        if node.type not in {"class_declaration", "interface_declaration", "enum_declaration"}:
            stack.extend(node.named_children)
    return calls


def extract_java(text: str, path: str) -> FileSymbols:
    normalised = normalise_path(path)
    encoded = text.encode("utf-8")
    try:
        import tree_sitter_java
        from tree_sitter import Language, Parser

        parser = Parser(Language(tree_sitter_java.language()))
        tree = parser.parse(encoded)
    except Exception as exc:  # pragma: no cover - optional runtime dependency
        return FileSymbols(
            path=normalised,
            language=SourceLanguage.JAVA,
            module_name="",
            package="",
            limitations=(f"parser unavailable: {type(exc).__name__}",),
        )
    root = tree.root_node
    package, imports = _java_package_and_imports(encoded, root)
    symbols: list[SymbolRecord] = []
    calls: list[CallSiteRecord] = []
    ordinal: dict[tuple[str, str], int] = {}
    ctor_counts: dict[str, int] = {}
    bridge_candidates: dict[tuple[str, str], list[tuple[str, str]]] = {}

    def visit(
        node: Any,
        classes: tuple[str, ...],
        constants: dict[str, str],
        instance_constants: dict[str, str],
    ) -> None:
        for child in node.named_children:
            if child.type in {
                "class_declaration",
                "interface_declaration",
                "enum_declaration",
                "record_declaration",
            }:
                name = _java_string(child.child_by_field_name("name"), encoded)
                if name:
                    body = child.child_by_field_name("body")
                    body_node = body if body is not None else child
                    own_constants = _java_field_constants(encoded, body_node)
                    own_instance_constants = _java_instance_field_constants(
                        encoded,
                        body_node,
                        {**constants, **own_constants},
                        (*classes, name),
                    )
                    visit(
                        body_node,
                        (*classes, name),
                        {**constants, **own_constants},
                        own_instance_constants,
                    )
                else:
                    visit(child, classes, constants, instance_constants)
            elif child.type in {"method_declaration", "constructor_declaration"}:
                name = _java_string(child.child_by_field_name("name"), encoded) or "<anonymous>"
                parameters = _java_parameters(encoded, child)
                return_type = (
                    None
                    if child.type == "constructor_declaration"
                    else _java_string(child.child_by_field_name("type"), encoded)
                )
                qualified = ".".join([part for part in (package, *classes, name) if part])
                modifier_text = _java_modifier_text(encoded, child)
                kind = (
                    SymbolKind.CONSTRUCTOR
                    if child.type == "constructor_declaration"
                    else SymbolKind.STATIC_METHOD
                    if "static" in modifier_text.split()
                    else SymbolKind.METHOD
                )
                fingerprint = signature_fingerprint(name, parameters, return_type)
                duplicate = ordinal.get((qualified, fingerprint), 0)
                ordinal[(qualified, fingerprint)] = duplicate + 1
                key = symbol_key(SourceLanguage.JAVA, normalised, qualified, fingerprint, duplicate)
                owner = classes[-1] if classes else None
                symbols.append(
                    SymbolRecord(
                        symbol_key=key,
                        language=SourceLanguage.JAVA,
                        symbol_kind=kind,
                        name=name,
                        qualified_name=qualified,
                        path=normalised,
                        line_start=child.start_point[0] + 1,
                        line_end=child.end_point[0] + 1,
                        parameters=parameters,
                        return_type=return_type,
                        owner_name=owner,
                        signature_fingerprint=fingerprint,
                        resolution_hints=tuple(
                            part for part in (f"package:{package}" if package else "",) if part
                        ),
                    )
                )
                body = child.child_by_field_name("body")
                if kind is SymbolKind.CONSTRUCTOR and owner and body is not None:
                    ctor_counts[owner] = ctor_counts.get(owner, 0) + 1
                    param_names = {parameter.name for parameter in parameters}
                    for field_name, param in _java_constructor_field_assignments(
                        encoded, body, param_names
                    ):
                        bridge_candidates.setdefault((owner, field_name), []).append((param, key))
                if body is not None:
                    param_types = {
                        parameter.name: parameter.type_hint
                        for parameter in parameters
                        if parameter.type_hint
                    }
                    calls.extend(
                        _java_call_sites(
                            encoded,
                            body,
                            normalised,
                            key,
                            owner or "",
                            constants,
                            classes,
                            instance_constants if kind is not SymbolKind.STATIC_METHOD else {},
                            param_types,
                        )
                    )
            else:
                visit(child, classes, constants, instance_constants)

    visit(root, (), {}, {})
    bridges: list[FieldBridge] = []
    for (owner, field_name), candidates in bridge_candidates.items():
        if ctor_counts.get(owner) != 1 or len(candidates) != 1:
            continue
        param, ctor_key = candidates[0]
        bridges.append(
            FieldBridge(
                owner_name=owner,
                field_name=field_name,
                parameter_name=param,
                constructor_symbol_key=ctor_key,
            )
        )
    return FileSymbols(
        path=normalised,
        language=SourceLanguage.JAVA,
        module_name=package,
        package=package,
        symbols=tuple(symbols),
        calls=tuple(calls),
        imports=tuple(imports),
        field_bridges=tuple(bridges),
    )


# --------------------------------------------------------------------------- #
# C / C++
# --------------------------------------------------------------------------- #


def _c_text(source: bytes, node: Any) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _c_declarator_name(node: Any, source: bytes) -> str | None:
    if node is None:
        return None
    if node.type in {
        "identifier",
        "field_identifier",
        "type_identifier",
        "namespace_identifier",
    }:
        return _c_text(source, node).strip() or None
    if node.type == "qualified_identifier":
        return _c_text(source, node).strip() or None
    for field_name in ("declarator", "name"):
        found = _c_declarator_name(node.child_by_field_name(field_name), source)
        if found:
            return found
    for child in node.named_children:
        found = _c_declarator_name(child, source)
        if found:
            return found
    return None


def _c_parameters(source: bytes, declarator: Any) -> tuple[ParameterRecord, ...]:
    parameters = None
    stack = [declarator]
    while stack:
        node = stack.pop()
        if node.type == "parameter_list":
            parameters = node
            break
        stack.extend(node.named_children)
    if parameters is None:
        return ()
    if (
        len(parameters.named_children) == 1
        and _c_text(source, parameters.named_children[0]).strip() == "void"
    ):
        return ()
    records: list[ParameterRecord] = []
    for child in parameters.named_children:
        if child.type == "parameter_declaration":
            type_node = child.child_by_field_name("type")
            declarator = child.child_by_field_name("declarator")
            records.append(
                ParameterRecord(
                    name=_c_declarator_name(declarator, source) or f"arg{len(records)}",
                    position=len(records),
                    type_hint=_c_text(source, type_node).strip() if type_node is not None else None,
                )
            )
        elif child.type == "variadic_parameter":
            records.append(ParameterRecord(name="...", position=len(records), kind="varargs"))
    return tuple(records)


def _c_local_types(source: bytes, body: Any) -> dict[str, str]:
    types: dict[str, str] = {}
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type == "declaration":
            type_node = node.child_by_field_name("type")
            type_text = _c_text(source, type_node).strip() if type_node is not None else None
            for child in node.named_children:
                if child.type in {
                    "init_declarator",
                    "identifier",
                    "pointer_declarator",
                    "reference_declarator",
                }:
                    name = _c_declarator_name(
                        child.child_by_field_name("declarator")
                        if child.type == "init_declarator"
                        else child,
                        source,
                    )
                    if name and type_text:
                        types[name] = type_text
        if node.type not in {"function_definition", "lambda_expression"}:
            stack.extend(node.named_children)
    return types


def _c_argument(source: bytes, node: Any, position: int) -> CallArgument:
    if node.type == "string_literal":
        raw = _c_text(source, node).strip()
        raw_value = raw[1:-1] if len(raw) >= 2 and raw[0] == raw[-1] == '"' else raw
        normalised = normalise_propagated_value(raw_value)
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text="<string>" if normalised is None else str(normalised),
            value=normalised,
        )
    if node.type in {"number_literal", "true", "false", "null"}:
        text = _c_text(source, node).strip()
        literal_value: Any = text
        if node.type in {"true", "false"}:
            literal_value = node.type == "true"
        elif node.type == "null":
            literal_value = None
        elif text.isdigit():
            literal_value = int(text)
        return CallArgument(
            position=position,
            kind=ArgumentKind.LITERAL,
            text=_safe_text(str(literal_value)),
            value=literal_value,
        )
    if node.type == "identifier":
        return CallArgument(
            position=position, kind=ArgumentKind.NAME, text=_safe_text(_c_text(source, node))
        )
    if node.type == "call_expression":
        return CallArgument(position=position, kind=ArgumentKind.NESTED_CALL, text="<call>")
    if node.type == "field_expression":
        return CallArgument(
            position=position,
            kind=ArgumentKind.EXPRESSION,
            text=_safe_text(_c_text(source, node)),
        )
    return CallArgument(position=position, kind=ArgumentKind.EXPRESSION, text="<expression>")


def _c_call_sites(
    source: bytes,
    body: Any,
    path: str,
    caller: str,
) -> list[CallSiteRecord]:
    local_types = _c_local_types(source, body)
    calls: list[CallSiteRecord] = []
    ordinaries: dict[tuple[int, str], int] = {}
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type == "call_expression":
            function = node.child_by_field_name("function")
            if function is not None:
                expression = _safe_text(_c_text(source, function), 200)
                receiver_type = None
                call_kind = "direct"
                if function.type == "field_expression":
                    call_kind = "method"
                    argument = function.child_by_field_name("argument")
                    if argument is not None and argument.type == "identifier":
                        receiver_type = local_types.get(_c_text(source, argument).strip())
                arguments_node = node.child_by_field_name("arguments")
                arguments = (
                    tuple(
                        _c_argument(source, child, index)
                        for index, child in enumerate(arguments_node.named_children)
                    )
                    if arguments_node is not None
                    else ()
                )
                key = (node.start_point[0] + 1, expression)
                ordinal = ordinaries.get(key, 0)
                ordinaries[key] = ordinal + 1
                calls.append(
                    CallSiteRecord(
                        callsite_key=callsite_key(path, key[0], caller, expression, ordinal),
                        path=path,
                        line_start=key[0],
                        line_end=node.end_point[0] + 1,
                        caller_symbol_key=caller,
                        callee_expression=expression,
                        receiver_type_hint=receiver_type,
                        arguments=arguments,
                        call_kind=call_kind,
                    )
                )
        if node.type not in {"function_definition", "lambda_expression"}:
            stack.extend(node.named_children)
    return calls


def _c_has_function_declarator(declarator: Any) -> bool:
    stack = [declarator]
    while stack:
        node = stack.pop()
        if node.type == "function_declarator":
            return True
        stack.extend(node.named_children)
    return False


def extract_c(text: str, path: str, language: SourceLanguage) -> FileSymbols:
    normalised = normalise_path(path)
    encoded = text.encode("utf-8")
    try:
        from tree_sitter import Language, Parser

        if language is SourceLanguage.CPP:
            import tree_sitter_cpp

            parser = Parser(Language(tree_sitter_cpp.language()))
        else:
            import tree_sitter_c

            parser = Parser(Language(tree_sitter_c.language()))
        tree = parser.parse(encoded)
    except Exception as exc:  # pragma: no cover - optional runtime dependency
        return FileSymbols(
            path=normalised,
            language=language,
            module_name=normalised,
            package="",
            limitations=(f"parser unavailable: {type(exc).__name__}",),
        )
    root = tree.root_node
    symbols: list[SymbolRecord] = []
    calls: list[CallSiteRecord] = []
    ordinal: dict[tuple[str, str], int] = {}

    def visit(node: Any, namespaces: tuple[str, ...], classes: tuple[str, ...]) -> None:
        for child in node.named_children:
            if child.type == "namespace_definition":
                name = _c_declarator_name(child.child_by_field_name("name"), encoded)
                body = child.child_by_field_name("body")
                visit(
                    body if body is not None else child,
                    (*namespaces, name) if name else namespaces,
                    classes,
                )
            elif child.type == "class_specifier":
                name = _c_declarator_name(child.child_by_field_name("name"), encoded)
                body = child.child_by_field_name("body")
                visit(
                    body if body is not None else child,
                    namespaces,
                    (*classes, name) if name else classes,
                )
            elif child.type == "function_definition":
                declarator = child.child_by_field_name("declarator")
                raw_name = _c_declarator_name(declarator, encoded) or "<anonymous>"
                parameters = _c_parameters(encoded, declarator)
                return_type_node = child.child_by_field_name("type")
                return_type = (
                    _safe_text(_c_text(encoded, return_type_node), 80)
                    if return_type_node is not None
                    else None
                )
                if "::" in raw_name:
                    qualified = raw_name.replace("::", ".")
                    owner: str | None = raw_name.rsplit("::", 1)[0].split("::")[-1]
                else:
                    qualified = ".".join(
                        [part for part in (*namespaces, *classes, raw_name) if part]
                    )
                    owner = classes[-1] if classes else None
                kind = SymbolKind.METHOD if owner else SymbolKind.FUNCTION
                fingerprint = signature_fingerprint(
                    raw_name.rsplit("::", 1)[-1], parameters, return_type
                )
                duplicate = ordinal.get((qualified, fingerprint), 0)
                ordinal[(qualified, fingerprint)] = duplicate + 1
                key = symbol_key(language, normalised, qualified, fingerprint, duplicate)
                symbols.append(
                    SymbolRecord(
                        symbol_key=key,
                        language=language,
                        symbol_kind=kind,
                        name=raw_name.rsplit("::", 1)[-1],
                        qualified_name=qualified,
                        path=normalised,
                        line_start=child.start_point[0] + 1,
                        line_end=child.end_point[0] + 1,
                        parameters=parameters,
                        return_type=return_type,
                        owner_name=owner,
                        signature_fingerprint=fingerprint,
                        limitations=("same translation unit only",),
                    )
                )
                body = child.child_by_field_name("body")
                if body is not None:
                    calls.extend(_c_call_sites(encoded, body, normalised, key))
            elif child.type in {"declaration", "field_declaration"}:
                declarator = child.child_by_field_name("declarator")
                if declarator is None or not _c_has_function_declarator(declarator):
                    visit(child, namespaces, classes)
                    continue
                raw_name = _c_declarator_name(declarator, encoded) or "<anonymous>"
                parameters = _c_parameters(encoded, declarator)
                return_type_node = child.child_by_field_name("type")
                return_type = (
                    _safe_text(_c_text(encoded, return_type_node), 80)
                    if return_type_node is not None
                    else None
                )
                qualified = ".".join([part for part in (*namespaces, *classes, raw_name) if part])
                owner = classes[-1] if classes else None
                kind = SymbolKind.METHOD if owner else SymbolKind.FUNCTION
                fingerprint = signature_fingerprint(raw_name, parameters, return_type)
                duplicate = ordinal.get((qualified, fingerprint), 0)
                ordinal[(qualified, fingerprint)] = duplicate + 1
                symbols.append(
                    SymbolRecord(
                        symbol_key=symbol_key(
                            language, normalised, qualified, fingerprint, duplicate
                        ),
                        language=language,
                        symbol_kind=kind,
                        name=raw_name,
                        qualified_name=qualified,
                        path=normalised,
                        line_start=child.start_point[0] + 1,
                        line_end=child.end_point[0] + 1,
                        parameters=parameters,
                        return_type=return_type,
                        owner_name=owner,
                        signature_fingerprint=fingerprint,
                        limitations=(
                            "declaration without definition",
                            "same translation unit only",
                        ),
                        has_body=False,
                    )
                )
            else:
                visit(child, namespaces, classes)

    visit(root, (), ())
    return FileSymbols(
        path=normalised,
        language=language,
        module_name=normalised,
        package="",
        symbols=tuple(symbols),
        calls=tuple(calls),
    )
