"""Hatch build hook: bundle the built Web UI into the wheel when available.

The source checkout serves ``apps/web/dist`` directly, so developer builds do
not need to copy assets into the Python tree. A release wheel must carry the
same UI, otherwise ``cryptaloom serve`` installs as an API-only service. The
sdist ships ``apps/web/dist`` via include/artifacts patterns so a wheel
rebuilt from the sdist keeps the UI. ``scripts/package.py`` sets
``CRYPTALOOM_REQUIRE_WEB=1`` to turn a missing build into a release failure
instead of a silently degraded wheel or sdist.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class WebAssetBuildHook(BuildHookInterface):
    PLUGIN_NAME = "cryptaloom-web-assets"

    def initialize(self, _version: str, build_data: dict[str, Any]) -> None:
        if self.target_name not in {"wheel", "sdist"}:
            return
        static_dir = Path(self.root) / "apps" / "web" / "dist"
        if not static_dir.is_dir() or not (static_dir / "index.html").is_file():
            if os.environ.get("CRYPTALOOM_REQUIRE_WEB") == "1":
                raise RuntimeError(
                    "CRYPTALOOM_REQUIRE_WEB=1 but apps/web/dist/index.html is missing; "
                    "run `npm run build` before packaging"
                )
            return
        if self.target_name == "wheel":
            build_data.setdefault("force_include", {})[str(static_dir)] = "cryptaloom/web"
        # For the sdist the assets are picked up by the include/artifacts
        # patterns in pyproject.toml; the guard above still fails a release
        # build loudly when the Web UI was never built.
