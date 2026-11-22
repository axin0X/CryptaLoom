"""Capability discovery and explicit degradation for Guomi external tools.

Probes only local executables via ``--version``; it never downloads tools,
installs libraries, or opens network connections. Capability flags are
conservative metadata and are not a substitute for running a real operation.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

ToolStatus = Literal["available", "version_unknown", "absent"]

_VERSION_TOKEN = re.compile(r"\b(\d+\.\d+(?:\.\d+)?)\b")


@dataclass(frozen=True, slots=True)
class ToolCapability:
    name: str
    status: ToolStatus
    path: str | None
    version: str | None
    version_output: str
    capabilities: tuple[str, ...]
    capability_basis: str
    limitations: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("tool name must be non-empty")
        if self.status == "available" and not self.capability_basis.strip():
            raise ValueError("available tool requires a capability basis")


@dataclass(frozen=True, slots=True)
class GuomiToolReport:
    tools: tuple[ToolCapability, ...]
    scope_note: str = (
        "仅探测本机可执行文件的版本和能力元数据，未下载/安装工具、未执行密码运算、"
        "未发起网络连接，也不构成对第三方库的认证。"
    )
    limitations: tuple[str, ...] = field(
        default=(
            "外部工具不可用时国密评估会降级为规则/配置/证书静态证据，不执行运行时验证。",
            "版本输出由工具自身声明，可能被包装脚本或自定义构建覆盖。",
        )
    )

    def __post_init__(self) -> None:
        if not self.tools:
            raise ValueError("Guomi tool report must include at least one probe")

    @property
    def available(self) -> tuple[ToolCapability, ...]:
        return tuple(tool for tool in self.tools if tool.status == "available")

    @property
    def missing_names(self) -> tuple[str, ...]:
        return tuple(tool.name for tool in self.tools if tool.status == "absent")

    def describe(self) -> str:
        return "；".join(
            f"{tool.name}={tool.status}"
            + (f" ({tool.version})" if tool.version else "")
            + (f" @ {tool.path}" if tool.path else "")
            for tool in self.tools
        )


def _extract_version(text: str) -> str | None:
    without_build = re.sub(
        r"\b(?:sha|build|rev)[:=-]?[0-9a-f]{6,}\b", " ", text, flags=re.IGNORECASE
    )
    match = _VERSION_TOKEN.search(without_build)
    return match.group(1) if match else None


def _run_version(path: str) -> tuple[str | None, str]:
    try:
        completed = subprocess.run(  # noqa: S603 - resolved local path, shell disabled
            (path, "--version"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None, ""
    output = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
    version = _extract_version(output)
    return version, output


def _capabilities_for(name: str) -> tuple[str, ...]:
    first = name.casefold()
    if first.startswith("gmssl"):
        return ("sm2", "sm3", "sm4", "sm9", "zuc", "tlcp", "x509", "sm4_aead", "sm9_kem")
    if first.startswith("tongsuo"):
        return ("sm2", "sm3", "sm4", "tlcp", "x509", "sm4_aead")
    if first.startswith("openssl"):
        return ("sm2", "sm3", "sm4", "x509", "sm4_aead")
    return ()


def _limitations_for(name: str, status: ToolStatus) -> tuple[str, ...]:
    if status == "absent":
        return ("可执行文件未找到；相关运行时检查不可用，结论必须降级。",)
    if status == "version_unknown":
        return ("可执行文件存在但未能解析版本；能力范围 unknown，需人工确认。",)
    first = name.casefold()
    if first.startswith("gmssl"):
        return ("能力标记来自工具名称/版本元数据，未逐项执行 SM9/ZUC/TLCP API 验证。",)
    if first.startswith("tongsuo"):
        return ("Tongsuo 的国密能力可能随发行版裁剪，未执行逐项能力测试。",)
    if first.startswith("openssl"):
        return ("OpenSSL 未必提供 TLCP/SM9/ZUC；不能将 OpenSSL 视为国密全能力栈。",)
    return ("未建立能力映射，运行时检查应视为 unknown。",)


def probe_tool(name: str, *, path: str | None = None) -> ToolCapability:
    # An explicit path is evidence the caller chose. It must resolve to an
    # existing file or be reported absent; never fall back to PATH lookup for
    # either ``path`` or ``name``.
    resolved = (path if Path(path).is_file() else None) if path is not None else shutil.which(name)
    if resolved is None:
        return ToolCapability(
            name=name,
            status="absent",
            path=None,
            version=None,
            version_output="",
            capabilities=(),
            capability_basis="executable not found",
            limitations=_limitations_for(name, "absent"),
        )
    version, output = _run_version(resolved)
    status: ToolStatus = "available" if version else "version_unknown"
    return ToolCapability(
        name=name,
        status=status,
        path=resolved,
        version=version,
        version_output=output[:500],
        capabilities=_capabilities_for(name) if version else (),
        capability_basis="静态名称/版本推断，未执行能力测试",
        limitations=_limitations_for(name, status),
    )


def probe_guomi_tools(*, include_openssl: bool = True) -> GuomiToolReport:
    names = ["gmssl", "tongsuo"]
    if include_openssl:
        names.append("openssl")
    return GuomiToolReport(tools=tuple(probe_tool(name) for name in names))
