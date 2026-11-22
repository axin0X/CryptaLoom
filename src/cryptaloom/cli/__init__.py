"""Command line interface.

Entry point: :func:`cryptaloom.cli.main.main`, also exposed as the
``cryptaloom`` console script and via ``python -m cryptaloom``.
"""

from __future__ import annotations

from cryptaloom.cli.main import build_parser, main

__all__ = ["build_parser", "main"]
