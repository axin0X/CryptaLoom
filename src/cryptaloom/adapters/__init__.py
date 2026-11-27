"""External tool adapters for TLCP configuration and Guomi tool evidence.

Adapters probe external tools (OpenSSL, GmSSL, Tongsuo, liboqs) for
availability and version, normalise their output into project evidence, and
degrade with an explicit message when a tool is absent. They never assume a
tool exists because it exists on the developer machine.
"""

from __future__ import annotations

from cryptaloom.adapters.guomi_tools import (
    GuomiToolReport,
    ToolCapability,
    probe_guomi_tools,
    probe_tool,
)
from cryptaloom.adapters.tlcp import (
    TlcpConfigReport,
    TlcpFinding,
    TlcpValue,
    parse_tlcp_config,
)

__all__ = [
    "GuomiToolReport",
    "TlcpConfigReport",
    "TlcpFinding",
    "TlcpValue",
    "ToolCapability",
    "parse_tlcp_config",
    "probe_guomi_tools",
    "probe_tool",
]
