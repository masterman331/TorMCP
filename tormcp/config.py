"""Configuration for tormcp."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class TorMCPConfig:
    """Runtime configuration for tormcp."""

    # Timeouts
    page_load_timeout_ms: int = 15_000
    action_timeout_ms: int = 15_000
    navigation_timeout_ms: int = 15_000

    # Highlight colors per element type (CSS color values)
    highlight_colors: dict[str, str] = field(
        default_factory=lambda: {
            "link": "#3b82f6",       # blue
            "button": "#10b981",     # green
            "submit": "#10b981",     # green
            "input": "#f59e0b",      # amber
            "textarea": "#f97316",   # orange
            "select": "#a855f7",     # purple
            "checkbox": "#06b6d4",   # cyan
            "radio": "#06b6d4",      # cyan
            "clickable": "#ec4899",  # pink
            "tabindex": "#8b5cf6",   # violet
        }
    )

    # Paths
    project_root: Path = field(
        default_factory=lambda: Path(__file__).resolve().parent.parent
    )
    download_dir: Path = field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "downloads"
    )
    screenshot_dir: Path = field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "screenshots"
    )

    # Tor Browser
    tor_browser_path: Optional[Path] = None  # auto-detected
    tor_profile_dir: Optional[Path] = None   # auto-detected
    tor_socks_port: int = 9150               # local tor daemon SOCKS port
    tor_control_port: int = 9151

    # Behavior
    headless: bool = False  # ALWAYS visible so user can watch
    auto_highlight: bool = True
    highlight_enabled: bool = True  # toggled by set_highlight tool
    auto_snapshot_on_navigate: bool = True
    max_snapshot_chars: int = 20_000
    viewport_width: int = 1280
    viewport_height: int = 800

    # Safety
    block_trackers: bool = True  # keep NoScript-like defaults
    warn_on_login: bool = True

    def ensure_dirs(self) -> None:
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)


def load_config() -> TorMCPConfig:
    """Load config from env vars, with sensible defaults."""
    cfg = TorMCPConfig()

    if t := os.environ.get("TORMCP_PAGE_TIMEOUT"):
        cfg.page_load_timeout_ms = int(t)
    if t := os.environ.get("TORMCP_ACTION_TIMEOUT"):
        cfg.action_timeout_ms = int(t)
    if p := os.environ.get("TORMCP_TOR_BROWSER_PATH"):
        cfg.tor_browser_path = Path(p)
    if p := os.environ.get("TORMCP_TOR_PROFILE_DIR"):
        cfg.tor_profile_dir = Path(p)
    if h := os.environ.get("TORMCP_HEADLESS"):
        cfg.headless = h.lower() in ("1", "true", "yes")

    cfg.ensure_dirs()
    return cfg
