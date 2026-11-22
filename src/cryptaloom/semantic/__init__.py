"""Semantic layer: normalised purpose, parameters and evidence (v0.3).

The layer converts exact API hits into explainable verdicts. It does not
execute scanned code and does not turn static evidence into a risk grade.
"""

from __future__ import annotations

from cryptaloom.semantic.evaluator import STATIC_RUNTIME_LIMITATION, evaluate_semantics

__all__ = ["STATIC_RUNTIME_LIMITATION", "evaluate_semantics"]
