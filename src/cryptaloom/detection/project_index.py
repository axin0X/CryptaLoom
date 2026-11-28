"""Project-level symbol index construction and module lookup helpers."""

from __future__ import annotations

from cryptaloom.detection.symbols import FileSymbols, SymbolIndex

__all__ = ["build_symbol_index"]


def build_symbol_index(files: list[FileSymbols]) -> SymbolIndex:
    """Build the deterministic index shared by call resolution and graph build."""
    return SymbolIndex(files)
