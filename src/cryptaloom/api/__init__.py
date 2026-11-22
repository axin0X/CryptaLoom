"""Local HTTP API shared by the CLI and the Web UI.

The service binds to ``127.0.0.1`` by default and has no authentication,
because it is not meant to be reachable from a network (PROJECT_PLAN §11.1).
"""

from __future__ import annotations

from cryptaloom.api.app import create_app, default_static_dir, is_loopback, warn_if_public

__all__ = ["create_app", "default_static_dir", "is_loopback", "warn_if_public"]
