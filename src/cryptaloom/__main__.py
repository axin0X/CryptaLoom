"""``python -m cryptaloom`` delegates to the product CLI.

Kept as a thin shim so both entry points behave identically; there is no
second, reduced command set to drift out of sync.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from cryptaloom.cli.main import main as cli_main


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    return cli_main(list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":  # pragma: no cover - exercised via subprocess only
    raise SystemExit(main())
