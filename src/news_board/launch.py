"""Write or remove the Windows logon command for the local console."""

from __future__ import annotations

import sys
from pathlib import Path

LAUNCH_NAME = "news-board-admin.cmd"


def apply_login_launch(root, enabled, startup_dir) -> None:
    """Create or delete startup_dir / news-board-admin.cmd. Tests pass a temp dir."""
    script = Path(startup_dir) / LAUNCH_NAME
    if not enabled:
        script.unlink(missing_ok=True)
        return
    script.parent.mkdir(parents=True, exist_ok=True)
    repo = Path(root)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    body = "\n".join(
        [
            "@echo off",
            f'cd /d "{repo}"',
            f'"{pythonw}" -m news_board admin',
            "",
        ]
    )
    script.write_text(body, encoding="utf-8-sig", newline="\r\n")


def launch_at_login(overlay) -> bool:
    """Missing settings.launch_at_login means the console starts at logon."""
    settings = overlay.get("settings") if isinstance(overlay, dict) else None
    if not isinstance(settings, dict) or "launch_at_login" not in settings:
        return True
    return bool(settings["launch_at_login"])
