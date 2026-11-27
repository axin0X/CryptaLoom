"""Package-level smoke tests: the install is importable and honest about scope."""

from __future__ import annotations

import re

import pytest

import cryptaloom
from cryptaloom import __main__ as smoke
from cryptaloom.core.enums import SourceLanguage, UsageType

#: Layers that are still boundaries only. They must stay importable so the
#: architecture in PROJECT_PLAN §4 is discoverable from the code.
PLACEHOLDER_LAYERS = [
    "cryptaloom.adapters",
]

#: Layers that are implemented. Each must export a public surface and must no
#: longer advertise itself as a placeholder.
IMPLEMENTED_LAYERS = [
    "cryptaloom.api",
    "cryptaloom.cli",
    "cryptaloom.discovery",
    "cryptaloom.inventory",
    "cryptaloom.migration",
    "cryptaloom.policies",
    "cryptaloom.semantic",
    "cryptaloom.services",
    "cryptaloom.storage",
    "cryptaloom.validation",
]


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", cryptaloom.__version__)


@pytest.mark.parametrize("module_name", PLACEHOLDER_LAYERS)
def test_placeholder_layer_is_still_a_boundary(module_name: str) -> None:
    module = __import__(module_name, fromlist=["LAYER_STATUS"])
    assert module.LAYER_STATUS == "p0-placeholder"


@pytest.mark.parametrize("module_name", IMPLEMENTED_LAYERS)
def test_implemented_layer_exports_its_surface(module_name: str) -> None:
    """A v0.1 layer exposes real symbols and is no longer a placeholder."""
    module = __import__(module_name, fromlist=["__all__"])
    exported = list(module.__all__)
    assert exported, f"{module_name} exports nothing"
    for name in exported:
        assert hasattr(module, name), f"{module_name} advertises missing symbol {name}"
    assert not hasattr(module, "LAYER_STATUS"), f"{module_name} is implemented; drop LAYER_STATUS"


def test_usage_and_language_vocabularies_contain_unknown() -> None:
    """``unknown`` must be representable so absence of evidence stays expressible."""
    assert "unknown" in {member.value for member in SourceLanguage}
    assert UsageType.UNKNOWN.value == "unknown"


def test_cli_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"cryptaloom {cryptaloom.__version__}"


def test_bare_invocation_prints_help_and_declares_scope(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No arguments is a help request, not an error - and the help is honest."""
    assert smoke.main([]) == 0
    out = capsys.readouterr().out
    # argparse hard-wraps the description, so compare on collapsed whitespace.
    flat = " ".join(out.split())
    assert "usage: cryptaloom" in flat
    assert "Scans a codebase for cryptographic API usage in Python, C, C++ and Java" in flat
    assert "produces an evidence-backed inventory" in flat
    assert "assigns no risk level and issues no compliance verdict" in flat


def test_unknown_command_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke.main(["frobnicate"]) == 2
    captured = capsys.readouterr()
    assert "invalid choice" in captured.err
    assert captured.out == ""


def test_missing_subcommand_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """``project`` needs a verb; silently succeeding would hide a typo."""
    assert smoke.main(["project"]) == 2
    assert "required" in capsys.readouterr().err
