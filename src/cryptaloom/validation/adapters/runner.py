"""Bounded, redacted external-command execution for validation adapters."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from cryptaloom.validation.models import CommandOutcome, CommandRecord

_OUTPUT_LIMIT = 500
_LOG_DIGEST_PREFIX = "sha256:"


def digest_bytes(value: bytes) -> str:
    return _LOG_DIGEST_PREFIX + hashlib.sha256(value).hexdigest()


def digest_text(value: str) -> str:
    return digest_bytes(value.encode("utf-8", errors="replace"))


def _bounded(value: str) -> str:
    text = re.sub(r"\s+", " ", value).strip()
    if len(text) <= _OUTPUT_LIMIT:
        return text
    return text[: _OUTPUT_LIMIT - 3] + "..."


def _redact(
    argv: Sequence[str],
    temp_dir: str | None,
    redact_values: tuple[str, ...] = (),
) -> tuple[str, ...]:
    redacted: list[str] = []
    for part in argv:
        item = str(part)
        if temp_dir:
            item = item.replace(temp_dir, "<tmp>")
        for secret in redact_values:
            if secret:
                item = item.replace(secret, "<redacted>")
        redacted.append(item[:_OUTPUT_LIMIT])
    return tuple(redacted)


def _redact_text(value: str, temp_dir: str | None, redact_values: tuple[str, ...]) -> str:
    text = value
    if temp_dir:
        text = text.replace(temp_dir, "<tmp>")
    for secret in redact_values:
        if secret:
            text = text.replace(secret, "<redacted>")
    return _bounded(text)


@dataclass(frozen=True, slots=True)
class ExecutedCommand:
    record: CommandRecord
    stdout: str
    stderr: str
    returncode: int | None
    timed_out: bool

    @property
    def succeeded(self) -> bool:
        return self.record.outcome is CommandOutcome.SUCCESS

    @property
    def matched_expectation(self) -> bool:
        return self.record.outcome in {
            CommandOutcome.SUCCESS,
            CommandOutcome.EXPECTED_FAILURE,
        }

    @property
    def combined_output(self) -> str:
        return (self.stdout + "\n" + self.stderr).strip()


class CommandRunner:
    """Run a fixed argv with ``shell=False``, a timeout and no shared state."""

    def __init__(
        self,
        *,
        timeout_seconds: int = 20,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        if timeout_seconds < 1 or timeout_seconds > 120:
            raise ValueError("command timeout must be between 1 and 120 seconds")
        self._timeout = timeout_seconds
        base = dict(os.environ if environment is None else environment)
        # An inherited OPENSSL_CONF can load arbitrary modules; validation must
        # test the discovered binary, not a developer's shell configuration.
        for key in ("OPENSSL_CONF", "OPENSSL_MODULES", "GMSSL_CONF"):
            base.pop(key, None)
        base.setdefault("LC_ALL", "C")
        self._environment = base

    def run(
        self,
        argv: Sequence[str],
        *,
        purpose: str,
        expected_exit_code: int | None = None,
        expect_failure: bool = False,
        temp_dir: str | None = None,
        stdin_bytes: bytes | None = None,
        redact_values: tuple[str, ...] = (),
    ) -> ExecutedCommand:
        command = [str(part) for part in argv]
        timed_out = False
        execution_error = False
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, shell disabled
                command,
                shell=False,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout,
                input=(
                    None if stdin_bytes is None else stdin_bytes.decode("utf-8", errors="replace")
                ),
                stdin=subprocess.DEVNULL if stdin_bytes is None else None,
                env=self._environment,
            )
            stdout = completed.stdout or ""
            stderr = completed.stderr or ""
            returncode: int | None = completed.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = None
            stdout = _text_of(exc.stdout)
            stderr = _text_of(exc.stderr)
        except OSError as exc:
            returncode = None
            execution_error = True
            stdout = ""
            stderr = str(exc)

        if timed_out:
            outcome = CommandOutcome.TIMEOUT
        elif execution_error:
            outcome = CommandOutcome.UNEXPECTED_FAILURE
        elif expect_failure:
            outcome = (
                CommandOutcome.UNEXPECTED_FAILURE
                if returncode == 0
                else CommandOutcome.EXPECTED_FAILURE
            )
        elif returncode == 0:
            outcome = CommandOutcome.SUCCESS
        else:
            outcome = CommandOutcome.UNEXPECTED_FAILURE
        if expected_exit_code is None:
            expected_exit_code = None if expect_failure else 0
        record = CommandRecord(
            purpose=purpose,
            argv=_redact(command, temp_dir, redact_values),
            exit_code=returncode,
            expected_exit_code=expected_exit_code,
            outcome=outcome,
            timed_out=timed_out,
            stdout_digest=digest_text(stdout),
            stderr_digest=digest_text(stderr),
            stdout_summary=_redact_text(stdout, temp_dir, redact_values),
            stderr_summary=_redact_text(stderr, temp_dir, redact_values),
        )
        return ExecutedCommand(record, stdout, stderr, returncode, timed_out)


def _text_of(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def write_message(temp_dir: Path, name: str, content: bytes) -> Path:
    target = temp_dir / name
    target.write_bytes(content)
    return target


def read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def flip_first_byte(source: Path, destination: Path) -> Path:
    data = bytearray(read_bytes(source))
    if not data:
        raise ValueError(f"cannot tamper an empty file: {source}")
    data[0] ^= 0x01
    destination.write_bytes(bytes(data))
    return destination
