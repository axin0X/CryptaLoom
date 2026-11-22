"""Static TLS/TLCP configuration evidence extraction (no network probes).

Supported shapes include OpenSSL-style ``key = value`` configuration,
nginx/apache-style directives and TLCP-related settings. The parser records
where each value came from and never asserts that a static file is the runtime
configuration, that certificates match private keys, or that the endpoint is
actually reachable.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Literal

from cryptaloom.core.ids import stable_id

TlcpSeverity = Literal["info", "warning", "needs_review", "unknown"]

_KEY_ALIASES: dict[str, str] = {
    "ssl_protocols": "protocols",
    "ssl_protocol": "protocols",
    "protocols": "protocols",
    "min_protocol": "protocols",
    "max_protocol": "protocols",
    "ssl_min_protocol_version": "protocols",
    "ssl_max_protocol_version": "protocols",
    "sslprotocol": "protocols",
    "ssl_ciphers": "ciphers",
    "ciphers": "ciphers",
    "cipher_list": "ciphers",
    "ssl_cipher_list": "ciphers",
    "sslciphersuite": "ciphers",
    "ssl_ciphersuites": "ciphers",
    "ciphersuites": "ciphers",
    "tls_ciphers": "ciphers",
    "cipher_suites": "ciphers",
    "tls13_ciphersuites": "ciphers",
    "ssl_ecdh_curve": "curves",
    "ecdh_curve": "curves",
    "groups": "curves",
    "ssl_groups": "curves",
    "curves": "curves",
    "ssl_certificate": "certificate",
    "certificate": "certificate",
    "cert": "certificate",
    "certificate_file": "certificate",
    "ssl_cert": "certificate",
    "cert_file": "certificate",
    "ssl_certificate_file": "certificate",
    "sslcertificatefile": "certificate",
    "ssl_certificate_key": "private_key",
    "private_key": "private_key",
    "key": "private_key",
    "certificate_key": "private_key",
    "ssl_key": "private_key",
    "key_file": "private_key",
    "ssl_private_key_file": "private_key",
    "sslcertificatekeyfile": "private_key",
    "ssl_verify_client": "verify_client",
    "verify_client": "verify_client",
    "client_verify": "verify_client",
    "ssl_client_verify": "verify_client",
    "sslverifyclient": "verify_client",
    "verify": "verify_client",
    "ssl_verify_depth": "verify_depth",
    "verify_depth": "verify_depth",
    "ssl_conf_command": "conf_command",
    "sslconfcmd": "conf_command",
}

_TLS_PREFIX = re.compile(
    r"^(?:ssl|tls|tlcp|cert|cipher|curve|group|protocol|verify|key)", re.IGNORECASE
)
_PROTOCOL_TOKEN = re.compile(
    r"^[+-]?(?:SSLv[23]|TLSv1(?:\.\d)?|TLS1(?:\.\d)?|TLCPv?(?:\d(?:\.\d)?)?|DTLSv?\d?(?:\.\d)?)$",
    re.IGNORECASE,
)
_DEPRECATED_PROTOCOLS = {
    "sslv3",
    "sslv2",
    "tlsv1",
    "tlsv1.0",
    "tlsv1.1",
    "tls1",
    "tls1.0",
    "tls1.1",
}


@dataclass(frozen=True, slots=True)
class TlcpValue:
    key: str
    raw_key: str
    value: str
    source: str
    section: str
    known: bool


@dataclass(frozen=True, slots=True)
class TlcpFinding:
    code: str
    severity: TlcpSeverity
    message: str

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValueError("TLCP finding code must be non-empty")
        if not self.message.strip():
            raise ValueError("TLCP finding message must be non-empty")


@dataclass(frozen=True, slots=True)
class TlcpConfigReport:
    report_id: str
    source: str
    content_sha256: str
    values: tuple[TlcpValue, ...]
    findings: tuple[TlcpFinding, ...]
    section_count: int
    unknown_keys: tuple[str, ...]
    scope_note: str = (
        "仅分析静态 TLS/TLCP 配置文本；未建立网络连接、未验证运行时生效值、"
        "未验证证书与私钥匹配，也不构成配置合规认证。"
    )

    def __post_init__(self) -> None:
        if not self.report_id.startswith("gmtlcp_"):
            raise ValueError("TLCP report_id must start with gmtlcp_")
        if not self.source.strip():
            raise ValueError("TLCP source must be non-empty")
        expected = re.compile(r"sha256:[0-9a-f]{64}$")
        if expected.fullmatch(self.content_sha256) is None:
            raise ValueError("content_sha256 must be a full sha256: digest")

    @property
    def protocols(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "protocols")

    @property
    def ciphers(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "ciphers")

    @property
    def curves(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "curves")

    @property
    def certificate_paths(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "certificate")

    @property
    def private_key_paths(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "private_key")

    @property
    def verify_values(self) -> tuple[str, ...]:
        return tuple(v.value for v in self.values if v.key == "verify_client")

    @property
    def has_tlcp_evidence(self) -> bool:
        haystack = " ".join([*self.protocols, *self.ciphers]).upper()
        return "TLCP" in haystack or "SM2" in haystack or "SM4" in haystack or "GMSSL" in haystack

    @property
    def needs_review(self) -> bool:
        return any(
            finding.severity in {"warning", "needs_review", "unknown"} for finding in self.findings
        )


def _clean_value(raw: str, *, quoted: bool = False) -> str:
    value = raw.strip()
    if value.endswith(";"):
        value = value[:-1].rstrip()
    if value.endswith("\\"):
        value = value[:-1].rstrip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    elif quoted:
        value = value.strip("'\"")
    return value


def _strip_comment(line: str) -> str:
    in_quote: str | None = None
    for index, char in enumerate(line):
        if in_quote:
            if char == in_quote:
                in_quote = None
            continue
        if char in {"'", '"'}:
            in_quote = char
            continue
        if char == "#" and (index == 0 or line[index - 1].isspace()):
            return line[:index]
    return line


def _section_name(stack: list[str]) -> str:
    return "/".join(stack) if stack else "global"


def _append_value(
    values: list[TlcpValue],
    *,
    raw_key: str,
    raw_value: str,
    source: str,
    section: str,
    quoted: bool,
) -> None:
    key = raw_key.strip()
    normalized = key.casefold()
    canonical = _KEY_ALIASES.get(normalized)
    if canonical is None and (
        normalized.startswith("ssl")
        or normalized.startswith("tls")
        or normalized.startswith("tlcp")
    ):
        canonical = "unknown"
    if canonical is None:
        if not _TLS_PREFIX.match(normalized):
            return
        canonical = "unknown"
    value = _clean_value(raw_value, quoted=quoted)
    if canonical == "conf_command":
        conf_parts = value.split(None, 1)
        if len(conf_parts) == 2:
            command_key, command_value = conf_parts
            nested = _KEY_ALIASES.get(command_key.casefold())
            if nested in {"ciphers", "curves", "protocols"}:
                canonical = nested
                value = _clean_value(command_value, quoted=False)
    values.append(
        TlcpValue(
            key=canonical,
            raw_key=key,
            value=value,
            source=source,
            section=section,
            known=canonical != "unknown",
        )
    )


def _split_assignment(line: str) -> tuple[str, str] | None:
    """Split an OpenSSL-style assignment or an nginx directive.

    A colon is a key/value separator only when the left side is a single TLS
    key token. Windows values such as ``ssl_certificate C:\\cert.pem`` contain a
    colon inside the path, and must not be split at that colon.
    """
    if "=" in line:
        left, right = line.split("=", 1)
        return left, right
    if ":" not in line or line.startswith("http"):
        return None
    head, tail = line.split(":", 1)
    key = head.strip()
    if not key or any(character.isspace() for character in key):
        return None
    normalized = key.casefold()
    if _KEY_ALIASES.get(normalized) is None and _TLS_PREFIX.match(normalized) is None:
        return None
    return head, tail


def parse_tlcp_config(content: str, *, source: str = "inline") -> TlcpConfigReport:
    values: list[TlcpValue] = []
    stack: list[str] = ["global"]
    sections: set[str] = {"global"}
    for line_number, raw_line in enumerate(content.splitlines(), start=1):
        stripped = _strip_comment(raw_line).strip()
        if not stripped:
            continue
        this_source = f"{source}:{line_number}"
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip()
            if not section:
                continue
            stack = [section]
            sections.add(section)
            continue
        if stripped.endswith("{"):
            block = stripped[:-1].strip().split()[-1] if stripped[:-1].strip() else ""
            if block:
                stack.append(block)
                sections.add(_section_name(stack))
            continue
        if stripped.startswith("}"):
            if len(stack) > 1:
                stack.pop()
            continue
        # nginx-style multi-line directives without '=' are ignored unless they
        # are a known TLS directive followed by a value.
        assignment = _split_assignment(stripped)
        if assignment:
            raw_key, raw_value = assignment
            quoted = raw_value.lstrip().startswith(("'", '"'))
            _append_value(
                values,
                raw_key=raw_key,
                raw_value=raw_value,
                source=this_source,
                section=_section_name(stack),
                quoted=quoted,
            )
            continue
        tokens = stripped.split(None, 1)
        if len(tokens) == 2:
            normalized_key = tokens[0].casefold()
            if _KEY_ALIASES.get(normalized_key) is not None or _TLS_PREFIX.match(normalized_key):
                _append_value(
                    values,
                    raw_key=tokens[0],
                    raw_value=tokens[1],
                    source=this_source,
                    section=_section_name(stack),
                    quoted=False,
                )
    content_digest = "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
    unknown = tuple(v.raw_key for v in values if not v.known)
    findings: list[TlcpFinding] = []
    if not values:
        findings.append(
            TlcpFinding(
                code="tlcp.none_detected",
                severity="needs_review",
                message="未发现可识别的 TLS/TLCP 配置项",
            )
        )
    if values and not any(
        v.key in {"protocols", "ciphers", "certificate", "private_key", "curves"} for v in values
    ):
        findings.append(
            TlcpFinding(
                code="tlcp.partial_settings",
                severity="needs_review",
                message="仅发现部分 TLS 设置，缺少协议/密码套件/证书等关键证据",
            )
        )
    if any(v.key == "certificate" for v in values) and not any(
        v.key == "private_key" for v in values
    ):
        findings.append(
            TlcpFinding(
                code="tlcp.certificate_without_key",
                severity="warning",
                message="配置中提供了证书但未发现私钥路径；无法确认密钥配对",
            )
        )
    for value in values:
        if value.key != "protocols":
            continue
        for token in re.split(r"[\s,]+", value.value):
            normalized = token.strip("[]").strip()
            if not normalized:
                continue
            bare = normalized.lstrip("+-").casefold()
            if bare in _DEPRECATED_PROTOCOLS:
                findings.append(
                    TlcpFinding(
                        code="tlcp.deprecated_protocol",
                        severity="warning",
                        message=f"{value.source} 声明了已淘汰协议 {token}",
                    )
                )
            elif bare == "all":
                continue
            elif _PROTOCOL_TOKEN.match(normalized) is None:
                findings.append(
                    TlcpFinding(
                        code="tlcp.unknown_protocol",
                        severity="unknown",
                        message=f"{value.source} 的协议标记 {token} 未识别",
                    )
                )
    for value in values:
        if (
            value.key == "ciphers"
            and value.value.strip()
            and not any(
                token in value.value.upper()
                for token in ("SM2", "SM4", "SM9", "ECC-SM", "ECDHE-SM", "GM")
            )
        ):
            findings.append(
                TlcpFinding(
                    code="tlcp.no_sm_cipher_evidence",
                    severity="needs_review",
                    message=f"{value.source} 的密码套件未包含可识别的国密标记",
                )
            )
    if values and not any(value.key in {"protocols", "ciphers"} for value in values):
        findings.append(
            TlcpFinding(
                code="tlcp.protocol_evidence_missing",
                severity="needs_review",
                message="未发现协议或密码套件配置，无法判定是否启用 TLCP",
            )
        )
    if values and not any(value.key == "curves" for value in values):
        findings.append(
            TlcpFinding(
                code="tlcp.curve_evidence_missing",
                severity="needs_review",
                message="未发现曲线/群配置；SM2 曲线启用情况 unknown",
            )
        )
    return TlcpConfigReport(
        report_id=stable_id("gmtlcp", source, content_digest),
        source=source,
        content_sha256=content_digest,
        values=tuple(values),
        findings=tuple(findings),
        section_count=len(sections),
        unknown_keys=unknown,
    )
