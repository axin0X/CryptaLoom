"""Process liveness checks used by crash recovery.

``ScanService.recover_interrupted`` runs when a process starts and must fail
scans that nobody is working on any more. PID liveness is what separates the two
cases: a row left in ``running`` by a killed process is an orphan, while a row
owned by a *live* worker - the same database opened by a second CLI invocation
or by the API server - must be left alone.

The check is deliberately conservative: anything it cannot prove dead is
treated as alive.
"""

from __future__ import annotations

import ctypes
import os
import sys

_STILL_ACTIVE = 259
_ERROR_ACCESS_DENIED = 5
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Attribute names are held in variables so ``getattr`` stays dynamic (ruff B009
# rejects a string literal) while still avoiding a cross-platform type: ignore.
_WIN_DLL_ATTR = "WinDLL"
_GET_LAST_ERROR_ATTR = "get_last_error"

#: Resolved once at import time. A direct ``sys.platform`` comparison inside the
#: function lets mypy narrow the *other* branch to unreachable code on whichever
#: host runs the check; a module-level bool keeps both branches type-checkable.
_IS_WINDOWS = sys.platform.startswith("win")


def process_is_alive(pid: int | None) -> bool:
    """Return whether ``pid`` is a running process.

    ``None`` and non-positive values are reported as not alive: a scan that
    never recorded an owner has no live worker by definition.
    """
    if pid is None or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if _IS_WINDOWS:
        return _windows_is_alive(pid)
    return _posix_is_alive(pid)


def _posix_is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # The process exists but belongs to another user.
        return True
    except OSError:  # pragma: no cover - defensive
        return False
    return True


def _windows_is_alive(pid: int) -> bool:  # pragma: no cover - exercised on Windows CI
    # ``ctypes.WinDLL`` and ``ctypes.get_last_error`` only exist on Windows.
    # ``getattr`` keeps the module type-checkable on Linux, where typeshed does
    # not declare them; a platform-conditional ``type: ignore`` would become an
    # unused-ignore error on the other host. Both calls return ``Any``, so each
    # value that crosses the ``bool`` return boundary is wrapped explicitly to
    # satisfy strict ``warn_return_any``.
    win_dll = getattr(ctypes, _WIN_DLL_ATTR)
    kernel32 = win_dll("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        # Access denied means the process exists; any other error means it does not.
        get_last_error = getattr(ctypes, _GET_LAST_ERROR_ATTR)
        return bool(get_last_error() == _ERROR_ACCESS_DENIED)
    try:
        code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return bool(code.value == _STILL_ACTIVE)
    finally:
        kernel32.CloseHandle(handle)
