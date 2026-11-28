"""Bounded interprocedural propagation of crypto configuration literals.

Only whitelisted configuration fields cross a call boundary. The pass never
tracks arbitrary variables, secret material or return values; a fact exists
only when a caller passes a literal (or a parameter that already carries a
fact) into a callee parameter whose name maps to a crypto configuration field.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cryptaloom.core.enums import ArgumentKind, EvidenceType, SourceLanguage
from cryptaloom.core.models import ExtractedParameter, Finding
from cryptaloom.detection.models import CallArgument
from cryptaloom.detection.symbols import (
    PROPAGATION_FIELDS,
    CallSiteRecord,
    FlowFact,
    FlowStatus,
    ParameterRecord,
    SymbolIndex,
    SymbolRecord,
    fact_key,
    normalise_propagated_value,
)

__all__ = ["PropagationResult", "propagate_crypto_context"]

MAX_FACTS = 20_000
MAX_FINDING_UPDATES = 20_000
MAX_DEPTH = {SourceLanguage.PYTHON: 3}
DEFAULT_MAX_DEPTH = 1


@dataclass
class _Fact:
    callee: str
    field_name: str
    parameter: str
    value_sets: dict[str | int, set[tuple[str | None, str]]] = field(default_factory=dict)
    depth: int = 1


@dataclass
class PropagationResult:
    findings: list[Finding]
    facts: list[FlowFact]
    edges: list[tuple[str, str]]
    unique: int
    conflict: int
    truncated: bool


def _argument_field(parameter_name: str) -> str | None:
    return PROPAGATION_FIELDS.get(parameter_name)


def _bind_parameter(
    parameters: tuple[ParameterRecord, ...], argument: CallArgument
) -> ParameterRecord | None:
    keyword = argument.keyword
    if keyword:
        return next(
            (parameter for parameter in parameters if parameter.name == keyword),
            None,
        )
    position = argument.position
    if position is None or position >= len(parameters):
        return None
    return parameters[position]


def _literal_value(argument: CallArgument) -> str | int | None:
    return normalise_propagated_value(getattr(argument, "value", None))


def _name_argument(argument: CallArgument) -> str | None:
    kind = getattr(argument, "kind", None)
    if kind is None or getattr(kind, "value", None) != "name":
        return None
    text = getattr(argument, "text", "")
    return text if isinstance(text, str) and text else None


def _max_depth(language: SourceLanguage) -> int:
    return MAX_DEPTH.get(language, DEFAULT_MAX_DEPTH)


def _add_fact(
    facts: dict[tuple[str, str, str], _Fact],
    *,
    callee: SymbolRecord,
    parameter_name: str,
    value: object,
    source_symbol: str | None,
    source_callsite: str,
    depth: int,
) -> bool:
    field_name = _argument_field(parameter_name)
    if field_name is None:
        return False
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return False
    key = (callee.symbol_key, field_name, parameter_name)
    fact = facts.get(key)
    if fact is None:
        if len(facts) >= MAX_FACTS:
            return False
        fact = _Fact(callee=callee.symbol_key, field_name=field_name, parameter=parameter_name)
        facts[key] = fact
    fact.value_sets.setdefault(value, set()).add((source_symbol, source_callsite))
    fact.depth = max(fact.depth, depth)
    return True


def _fact_lookup(
    facts: dict[tuple[str, str, str], _Fact],
    symbol_key: str,
    parameter_name: str,
) -> _Fact | None:
    for key, fact in facts.items():
        if key[0] == symbol_key and key[2] == parameter_name:
            return fact
    return None


def _finding_symbol(index: SymbolIndex, finding: Finding) -> SymbolRecord | None:
    line = finding.location.line_start
    containing = [
        symbol
        for symbol in index.symbols_in(finding.location.path)
        if symbol.line_start <= line <= symbol.line_end
    ]
    if not containing:
        return None
    return min(containing, key=lambda symbol: symbol.line_end - symbol.line_start)


def _merge_finding(
    finding: Finding,
    unique: dict[str, tuple[str, str | int, int, set[tuple[str | None, str]], str]],
    conflicts: dict[str, str],
) -> Finding:
    if not unique and not conflicts:
        return finding
    parameters = list(finding.parameters)
    unknown_fields = list(finding.unknown_fields)
    basis = list(finding.semantic_basis)
    limitations = list(finding.limitations)
    algorithm = finding.algorithm
    for field_name, (
        parameter_name,
        value,
        depth,
        _sources,
        caller_label,
    ) in unique.items():
        parameters = [item for item in parameters if item.name != parameter_name]
        parameters.append(
            ExtractedParameter(
                name=parameter_name,
                value=value,
                kind=ArgumentKind.LITERAL,
            )
        )
        unknown_fields = [item for item in unknown_fields if item != field_name]
        basis.append(
            f"跨函数传播（深度 {depth}）：{caller_label} 向参数 {parameter_name} 传入 {value}"
        )
        if field_name == "algorithm":
            algorithm = str(value)
    for field_name, parameter_name in conflicts.items():
        basis.append(f"跨函数传播：参数 {parameter_name} 收到多个不同值，{field_name} 保持 unknown")
    if conflicts:
        limitations.append("跨函数传播存在冲突，未采用任一候选值")
    if unique:
        limitations.append("跨函数传播只覆盖白名单配置字面量，不代表运行时取值")
    evidence_types = {*finding.evidence_types}
    if unique:
        evidence_types.add(EvidenceType.DATA_FLOW)
    payload = finding.model_dump()
    payload.update(
        {
            "algorithm": algorithm,
            "parameters": tuple(parameters),
            "unknown_fields": tuple(unknown_fields),
            "semantic_basis": tuple(basis),
            "limitations": tuple(limitations),
            "evidence_types": tuple(sorted(evidence_types, key=lambda item: item.value)),
        }
    )
    return Finding.model_validate(payload)


def propagate_crypto_context(
    index: SymbolIndex,
    callsites: list[CallSiteRecord],
    findings: list[Finding],
) -> PropagationResult:
    facts: dict[tuple[str, str, str], _Fact] = {}
    truncated = False
    # Fixed point: each pass can extend a chain by one call edge.
    for _round in range(5):
        changed = False
        for call in callsites:
            if call.target_symbol_key is None or call.resolution_status.value != "resolved":
                continue
            callee = index.get(call.target_symbol_key)
            if callee is None:
                continue
            caller = index.get(call.caller_symbol_key) if call.caller_symbol_key else None
            limit = _max_depth(callee.language)
            for argument in call.arguments:
                parameter = _bind_parameter(callee.parameters, argument)
                if parameter is None:
                    continue
                if _argument_field(parameter.name) is None:
                    continue
                value = _literal_value(argument)
                source_symbol = caller.symbol_key if caller else None
                if value is not None:
                    changed |= _add_fact(
                        facts,
                        callee=callee,
                        parameter_name=parameter.name,
                        value=value,
                        source_symbol=source_symbol,
                        source_callsite=call.callsite_key,
                        depth=1,
                    )
                    continue
                name = _name_argument(argument)
                if name is None or caller is None:
                    continue
                source_fact = _fact_lookup(facts, caller.symbol_key, name)
                if source_fact is None:
                    continue
                for previous in source_fact.value_sets:
                    depth = source_fact.depth + 1
                    if depth > limit:
                        truncated = True
                        continue
                    if _add_fact(
                        facts,
                        callee=callee,
                        parameter_name=parameter.name,
                        value=previous,
                        source_symbol=source_symbol,
                        source_callsite=call.callsite_key,
                        depth=depth,
                    ):
                        changed = True
        if not changed:
            break

    per_finding: dict[str, dict[str, list[_Fact]]] = {}
    edges: set[tuple[str, str]] = set()
    flow_facts: list[FlowFact] = []
    unique = 0
    conflict = 0
    for fact in facts.values():
        status = FlowStatus.UNIQUE if len(fact.value_sets) == 1 else FlowStatus.CONFLICT
        if status is FlowStatus.UNIQUE:
            unique += 1
        else:
            conflict += 1
        sources = next(iter(fact.value_sets.values()), set())
        representative = next(iter(fact.value_sets), None)
        source_callsite = next(iter(sources))[1] if sources else ""
        flow_facts.append(
            FlowFact(
                fact_key=fact_key(fact.field_name, fact.callee, fact.parameter, source_callsite),
                field=fact.field_name,
                callee_symbol_key=fact.callee,
                parameter_name=fact.parameter,
                value=representative if status is FlowStatus.UNIQUE else None,
                source_callsite_key=source_callsite,
                depth=fact.depth,
                status=status,
                limitations=("interprocedural whitelist only",),
            )
        )
        callee = index.get(fact.callee)
        if callee is None:
            continue
        matched = [
            finding
            for finding in findings
            if fact.field_name in finding.unknown_fields
            and (symbol := _finding_symbol(index, finding)) is not None
            and symbol.symbol_key == callee.symbol_key
        ]
        for finding in matched:
            per_finding.setdefault(finding.finding_id, {}).setdefault(fact.field_name, []).append(
                fact
            )

    replacements: dict[str, Finding] = {}
    touched = 0
    for finding in findings:
        grouped = per_finding.get(finding.finding_id)
        if not grouped:
            continue
        unique_updates: dict[str, tuple[str, str | int, int, set[tuple[str | None, str]], str]] = {}
        conflicts: dict[str, str] = {}
        for field_name, exhausted in grouped.items():
            values = {value for fact in exhausted for value in fact.value_sets}
            if len(values) > 1:
                conflicts[field_name] = exhausted[0].parameter
                continue
            value = next(iter(values))
            fact = exhausted[0]
            sources = {
                source
                for source_fact in exhausted
                for source in source_fact.value_sets.get(value, set())
            }
            label = "调用者"
            for source_symbol, _callsite in sorted(sources, key=lambda item: item[0] or ""):
                record = index.get(source_symbol) if source_symbol else None
                if record is not None:
                    label = record.qualified_name
                    break
            unique_updates[field_name] = (
                fact.parameter,
                value,
                max(item.depth for item in exhausted),
                sources,
                label,
            )
            for source_symbol, _callsite in sources:
                if source_symbol:
                    edges.add((source_symbol, fact.callee))
        if unique_updates or conflicts:
            replacements[finding.finding_id] = _merge_finding(finding, unique_updates, conflicts)
            touched += 1
            if touched >= MAX_FINDING_UPDATES:
                truncated = True
                break

    final = [replacements.get(finding.finding_id, finding) for finding in findings]
    return PropagationResult(
        findings=final,
        facts=flow_facts,
        edges=sorted(edges),
        unique=unique,
        conflict=conflict,
        truncated=truncated,
    )
