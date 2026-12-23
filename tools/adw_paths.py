"""Locate the installed libadwaita files. Shared by the tools in this directory."""

import subprocess
from pathlib import Path

PREFIXES = [Path("/usr"), Path("/usr/local"), Path("/opt/homebrew")]


def pkg_config(*args: str) -> str:
    """The output of `pkg-config ARGS`, or an empty string if it fails."""
    try:
        result = subprocess.run(
            ["pkg-config", *args], capture_output=True, text=True, check=False
        )
    except OSError:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def find_header_dir() -> Path | None:
    """The directory with the installed adw-*.h headers."""
    candidates = [prefix / "include" for prefix in PREFIXES]
    if includedir := pkg_config("--variable=includedir", "libadwaita-1"):
        candidates.insert(0, Path(includedir))
    for candidate in candidates:
        if (candidate / "libadwaita-1").is_dir():
            return candidate / "libadwaita-1"
    return None
