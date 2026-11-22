"""External tool adapters (P0 placeholder).

Planned scope (PROJECT_PLAN §0.9, §4.4): optional adapters for tools such as
OpenSSL, GmSSL, Tongsuo and liboqs. Adapters must detect availability and
version and degrade with an explicit message when a tool is absent; they must
never assume a tool exists because it exists on the developer machine.

Status in P0: boundary only.
"""

from __future__ import annotations

LAYER_STATUS = "p0-placeholder"
