"""Discover optional crypto tools and their real capabilities.

Detection is deliberately conservative: a found binary is version-probed, then
algorithm lists/help output decide which templates it may run. Absence or an
unreadable capability list yields a recorded limitation, never a fabricated
test result.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import os
import platform
import re
import shutil
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from cryptaloom.core.config import env_value
from cryptaloom.validation.adapters.runner import CommandRunner
from cryptaloom.validation.models import (
    CommandRecord,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationTestType,
)

_ALGORITHM_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9._:/-]{1,80}")
_ENV_KEYS = {
    ValidationAdapterId.OPENSSL: "CRYPTALOOM_OPENSSL",
    ValidationAdapterId.GMSSL: "CRYPTALOOM_GMSSL",
    ValidationAdapterId.TONGSUO: "CRYPTALOOM_TONGSUO",
    ValidationAdapterId.LIBOQS: "CRYPTALOOM_LIBOQS",
}


class ToolDetector:
    def __init__(
        self,
        *,
        executable_overrides: Mapping[ValidationAdapterId, str] | None = None,
        which: Callable[[str], str | None] | None = None,
        runner: CommandRunner | None = None,
        environment: Mapping[str, str] | None = None,
        clock: Callable[[], datetime] | None = None,
        timeout_seconds: int = 10,
    ) -> None:
        self._overrides = dict(executable_overrides or {})
        self._which = which or shutil.which
        self._environment = dict(os.environ if environment is None else environment)
        self._runner = runner or CommandRunner(timeout_seconds=timeout_seconds)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._cache: tuple[ToolCapability, ...] | None = None

    def detect(self, *, refresh: bool = False) -> tuple[ToolCapability, ...]:
        with self._lock:
            if self._cache is not None and not refresh:
                return self._cache
            capabilities = (
                self._detect_openssl_like(ValidationAdapterId.OPENSSL),
                self._detect_gmssl(),
                self._detect_openssl_like(ValidationAdapterId.TONGSUO),
                self._detect_liboqs(),
            )
            self._cache = capabilities
            return capabilities

    def get(self, adapter_id: ValidationAdapterId, *, refresh: bool = False) -> ToolCapability:
        for capability in self.detect(refresh=refresh):
            if capability.adapter_id is adapter_id:
                return capability
        raise LookupError(f"no capability record for {adapter_id.value}")

    # -- executable discovery --------------------------------------------
    def _find(self, adapter_id: ValidationAdapterId, names: tuple[str, ...]) -> str | None:
        override = self._overrides.get(adapter_id)
        env_override = env_value(self._environment, _ENV_KEYS[adapter_id])
        if override:
            return override if Path(override).exists() else None
        if env_override:
            return env_override if Path(env_override).exists() else None
        for name in names:
            found = self._which(name)
            if found:
                return found
        for candidate in self._known_paths(adapter_id):
            if candidate.exists() and candidate.is_file():
                return str(candidate)
        return None

    def _known_paths(self, adapter_id: ValidationAdapterId) -> tuple[Path, ...]:
        system = platform.system().casefold()
        if system == "windows":
            program_files = Path(self._environment.get("ProgramFiles", r"C:\Program Files"))
            program_files_x86 = Path(
                self._environment.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
            )
            git = program_files / "Git"
            if adapter_id is ValidationAdapterId.OPENSSL:
                return (
                    git / "usr" / "bin" / "openssl.exe",
                    git / "mingw64" / "bin" / "openssl.exe",
                    program_files / "OpenSSL-Win64" / "bin" / "openssl.exe",
                    program_files_x86 / "OpenSSL-Win32" / "bin" / "openssl.exe",
                )
            if adapter_id is ValidationAdapterId.GMSSL:
                return (
                    program_files / "GmSSL" / "bin" / "gmssl.exe",
                    program_files_x86 / "GmSSL" / "bin" / "gmssl.exe",
                )
            if adapter_id is ValidationAdapterId.TONGSUO:
                return (
                    program_files / "Tongsuo" / "bin" / "tongsuo.exe",
                    program_files / "Tongsuo" / "bin" / "openssl.exe",
                )
            return ()
        if adapter_id is ValidationAdapterId.OPENSSL:
            return (
                Path("/usr/bin/openssl"),
                Path("/usr/local/bin/openssl"),
                Path("/opt/openssl/bin/openssl"),
                Path("/usr/local/opt/openssl@3/bin/openssl"),
                Path("/opt/homebrew/bin/openssl"),
            )
        if adapter_id is ValidationAdapterId.GMSSL:
            return (
                Path("/usr/bin/gmssl"),
                Path("/usr/local/bin/gmssl"),
                Path("/opt/gmssl/bin/gmssl"),
            )
        if adapter_id is ValidationAdapterId.TONGSUO:
            return (
                Path("/usr/bin/tongsuo"),
                Path("/usr/local/bin/tongsuo"),
                Path("/opt/tongsuo/bin/tongsuo"),
            )
        return ()

    # -- OpenSSL / Tongsuo ------------------------------------------------
    def _detect_openssl_like(self, adapter_id: ValidationAdapterId) -> ToolCapability:
        display = "OpenSSL" if adapter_id is ValidationAdapterId.OPENSSL else "Tongsuo"
        names = ("openssl",) if adapter_id is ValidationAdapterId.OPENSSL else ("tongsuo",)
        executable = self._find(adapter_id, names)
        if executable is None:
            return self._missing(adapter_id, display)
        version_command = self._runner.run(
            [executable, "version"], purpose=f"{display} 版本探测", temp_dir=None
        )
        if not version_command.succeeded:
            return self._error(
                adapter_id,
                display,
                executable,
                "版本命令失败："
                + (version_command.record.stderr_summary or f"exit={version_command.returncode}"),
                (version_command.record,),
            )
        version = (version_command.stdout or version_command.stderr).splitlines()[0].strip()
        if not version:
            return self._error(
                adapter_id,
                display,
                executable,
                "版本命令无输出",
                (version_command.record,),
            )
        probes: list[CommandRecord] = [version_command.record]
        signature = self._probe_algorithms(executable, "-signature-algorithms", probes)
        kem = self._probe_algorithms(executable, "-kem-algorithms", probes)
        pkeyutl_help = self._runner.run(
            [executable, "pkeyutl", "-help"],
            purpose=f"{display} pkeyutl 能力探测",
            temp_dir=None,
        )
        probes.append(pkeyutl_help.record)
        s_client_help = self._runner.run(
            [executable, "s_client", "-help"],
            purpose=f"{display} s_client 能力探测",
            temp_dir=None,
        )
        probes.append(s_client_help.record)
        supported: list[ValidationTestType] = []
        if any(
            token.casefold()
            in {
                "ml-dsa-44",
                "ml-dsa-65",
                "ml-dsa-87",
                "slh-dsa-shake-128s",
                "slh-dsa-shake-128f",
                "slh-dsa-shake-256s",
                "slh-dsa-shake-256f",
                "sm2",
                "rsa",
                "ecdsa",
                "ed25519",
            }
            for token in signature
        ):
            supported.append(ValidationTestType.SIGNATURE)
        if any(token.casefold().startswith("ml-kem-") for token in kem):
            supported.append(ValidationTestType.KEM)
        help_text = (pkeyutl_help.stdout + pkeyutl_help.stderr).casefold()
        has_rsa_or_sm2 = any(token.casefold() in {"rsa", "sm2"} for token in signature)
        if "-encrypt" in help_text and "-decrypt" in help_text and has_rsa_or_sm2:
            supported.append(ValidationTestType.ENCRYPTION)
        sclient_text = (s_client_help.stdout + s_client_help.stderr).casefold()
        if "-connect" in sclient_text:
            supported.append(ValidationTestType.PROTOCOL_HANDSHAKE)
        limitations: list[str] = []
        if not signature and not kem:
            limitations.append("算法能力列表不可读；未假定任何算法可执行。")
        limitations.append("能力来自版本与算法/帮助探测；实际用例仍可能因构建差异失败。")
        if adapter_id is ValidationAdapterId.TONGSUO:
            limitations.append("Tongsuo 复用 OpenSSL 风格 CLI；仅探测到的能力会被执行。")
        return ToolCapability(
            adapter_id=adapter_id,
            display_name=display,
            executable=executable,
            version=version[:200],
            status=ToolStatus.AVAILABLE,
            signature_algorithms=signature,
            kem_algorithms=kem,
            supported_tests=tuple(supported),
            probe_commands=tuple(probes),
            limitations=tuple(limitations),
            detected_at=self._clock(),
        )

    def _probe_algorithms(
        self, executable: str, option: str, probes: list[CommandRecord]
    ) -> tuple[str, ...]:
        command = self._runner.run(
            [executable, "list", option],
            purpose=f"探测 {option.lstrip('-')}",
            temp_dir=None,
        )
        probes.append(command.record)
        if not command.succeeded:
            return ()
        tokens: list[str] = []
        for line in command.combined_output.splitlines():
            body = line.split("@", 1)[0].strip()
            if not body:
                continue
            if body.startswith("{") and body.endswith("}"):
                body = body.strip("{}")
            for part in body.split(","):
                token = part.strip().strip("{}")
                if _ALGORITHM_TOKEN.fullmatch(token) and token not in {"default"}:
                    tokens.append(token)
        return tuple(dict.fromkeys(tokens))

    # -- GmSSL ------------------------------------------------------------
    def _detect_gmssl(self) -> ToolCapability:
        executable = self._find(ValidationAdapterId.GMSSL, ("gmssl",))
        if executable is None:
            return self._missing(ValidationAdapterId.GMSSL, "GmSSL")
        version_command = self._runner.run(
            [executable, "version"], purpose="GmSSL 版本探测", temp_dir=None
        )
        if not version_command.succeeded:
            return self._error(
                ValidationAdapterId.GMSSL,
                "GmSSL",
                executable,
                "版本命令失败："
                + (version_command.record.stderr_summary or f"exit={version_command.returncode}"),
                (version_command.record,),
            )
        version = (version_command.stdout or version_command.stderr).splitlines()[0].strip()
        if not version:
            return self._error(
                ValidationAdapterId.GMSSL,
                "GmSSL",
                executable,
                "版本命令无输出",
                (version_command.record,),
            )
        help_command = self._runner.run(
            [executable, "help"], purpose="GmSSL 命令能力探测", temp_dir=None
        )
        text = (help_command.stdout + help_command.stderr).casefold()
        supported: list[ValidationTestType] = []
        if "sm2sign" in text and "sm2verify" in text:
            supported.append(ValidationTestType.SIGNATURE)
        if "sm2encrypt" in text and "sm2decrypt" in text:
            supported.append(ValidationTestType.ENCRYPTION)
        limitations = ["GmSSL 命令序列来自其 SM2 CLI；实际失败会如实记录。"]
        if not supported:
            limitations.append("GmSSL help 未列出本适配器所需的 SM2 命令，未假定能力。")
        return ToolCapability(
            adapter_id=ValidationAdapterId.GMSSL,
            display_name="GmSSL",
            executable=executable,
            version=version[:200],
            status=ToolStatus.AVAILABLE,
            signature_algorithms=("SM2",) if supported else (),
            kem_algorithms=(),
            supported_tests=tuple(supported),
            probe_commands=(version_command.record, help_command.record),
            limitations=tuple(limitations),
            detected_at=self._clock(),
        )

    # -- liboqs -----------------------------------------------------------
    def _detect_liboqs(self) -> ToolCapability:
        if importlib.util.find_spec("oqs") is None:
            return self._missing(ValidationAdapterId.LIBOQS, "liboqs-python")
        try:
            module = importlib.import_module("oqs")
        except Exception as exc:  # pragma: no cover - environment dependent
            return self._error(
                ValidationAdapterId.LIBOQS, "liboqs-python", None, f"导入失败：{exc}", ()
            )
        version = getattr(module, "__version__", None)
        if not version:
            try:
                version = importlib.metadata.version("liboqs-python")
            except importlib.metadata.PackageNotFoundError:
                version = "unknown"
        try:
            mechanisms = tuple(str(item) for item in module.get_enabled_kem_mechanisms())
        except Exception as exc:  # pragma: no cover - environment dependent
            return self._error(
                ValidationAdapterId.LIBOQS,
                "liboqs-python",
                getattr(module, "__file__", None),
                f"KEM 能力查询失败：{exc}",
                (),
            )
        kem = tuple(item for item in mechanisms if item.casefold().startswith("ml-kem"))
        limitations: list[str] = []
        if version == "unknown":
            limitations.append("liboqs-python 未暴露版本，只能记录模块存在。")
        if not kem:
            limitations.append("liboqs 未启用 ML-KEM 机制；未假定 KEM 能力。")
        return ToolCapability(
            adapter_id=ValidationAdapterId.LIBOQS,
            display_name="liboqs-python",
            executable=getattr(module, "__file__", None),
            version=str(version)[:200],
            status=ToolStatus.AVAILABLE,
            signature_algorithms=(),
            kem_algorithms=kem,
            supported_tests=(ValidationTestType.KEM,) if kem else (),
            probe_commands=(),
            limitations=tuple(limitations) or ("仅覆盖 liboqs 暴露的 KEM 机制。",),
            detected_at=self._clock(),
        )

    # -- fallbacks --------------------------------------------------------
    def _missing(self, adapter_id: ValidationAdapterId, display: str) -> ToolCapability:
        limitations = (f"未在 PATH、环境变量或常见安装位置发现 {display}；未执行任何功能测试。",)
        return ToolCapability(
            adapter_id=adapter_id,
            display_name=display,
            executable=None,
            version=None,
            status=ToolStatus.MISSING,
            limitations=limitations,
            detected_at=self._clock(),
        )

    def _error(
        self,
        adapter_id: ValidationAdapterId,
        display: str,
        executable: str | None,
        message: str,
        probes: tuple[CommandRecord, ...],
    ) -> ToolCapability:
        return ToolCapability(
            adapter_id=adapter_id,
            display_name=display,
            executable=executable,
            version=None,
            status=ToolStatus.ERROR,
            probe_commands=probes,
            limitations=(message[:200],),
            detected_at=self._clock(),
        )
