"""Find Tor Browser install location on Windows (and other OSes)."""
from __future__ import annotations

import os
import platform
from pathlib import Path
from typing import Optional


def _windows_candidates() -> list[Path]:
    """Common Tor Browser install locations on Windows."""
    candidates: list[Path] = []
    user = os.environ.get("USERPROFILE", "")
    home = os.environ.get("HOMEDRIVE", "") + os.environ.get("HOMEPATH", "")

    bases = [
        Path(user) / "Desktop" / "Tor Browser" / "Browser" / "firefox.exe",
        Path(user) / "Tor Browser" / "Browser" / "firefox.exe",
        Path("C:/Program Files/Tor Browser/Browser/firefox.exe"),
        Path("C:/Program Files (x86)/Tor Browser/Browser/firefox.exe"),
        Path(home) / "Desktop" / "Tor Browser" / "Browser" / "firefox.exe",
    ]

    for base in bases:
        if base.exists():
            candidates.append(base)

    # Fallback: search Desktop / common dirs
    try:
        desktop = Path(user) / "Desktop"
        if desktop.exists():
            for child in desktop.iterdir():
                if child.name.lower().startswith("tor browser"):
                    ff = child / "Browser" / "firefox.exe"
                    if ff.exists():
                        candidates.append(ff)
    except Exception:
        pass

    return candidates


def _mac_candidates() -> list[Path]:
    return [
        Path("/Applications/Tor Browser.app/Contents/MacOS/firefox"),
        Path.home() / "Applications" / "Tor Browser.app" / "Contents" / "MacOS" / "firefox",
    ]


def _linux_candidates() -> list[Path]:
    return [
        Path.home() / "tor-browser" / "Browser" / "firefox",
        Path("/opt/tor-browser/Browser/firefox"),
        Path("/usr/bin/tor-browser"),
    ]


def find_tor_browser() -> Optional[Path]:
    """Find the Tor Browser firefox executable."""
    if platform.system() == "Windows":
        cands = _windows_candidates()
    elif platform.system() == "Darwin":
        cands = _mac_candidates()
    else:
        cands = _linux_candidates()

    for c in cands:
        if c.exists():
            return c
    return None


def find_tor_profile(tor_browser: Path) -> Optional[Path]:
    """Find the Tor Browser profile directory (usually 'Browser/TorBrowser/Data/Browser/profile.default')."""
    parent = tor_browser.parent  # Browser/
    profile = parent / "TorBrowser" / "Data" / "Browser" / "profile.default"
    if profile.exists():
        return profile

    # Try to find any profile.default
    data_browser = parent / "TorBrowser" / "Data" / "Browser"
    if data_browser.exists():
        for child in data_browser.iterdir():
            if child.is_dir() and child.name.startswith("profile"):
                return child
    return None


def find_tor_daemon(tor_browser: Path) -> Optional[Path]:
    """Find the tor.exe (the Tor daemon) bundled with Tor Browser.

    Typical path: <Tor Browser>/Browser/TorBrowser/Tor/tor.exe
    """
    parent = tor_browser.parent  # Browser/
    candidates = [
        parent / "TorBrowser" / "Tor" / "tor.exe",
        parent / "TorBrowser" / "Tor" / "tor",
        parent / "tor.exe",
    ]
    for c in candidates:
        if c.exists():
            return c

    # Walk down looking for tor.exe
    for path in parent.rglob("tor.exe"):
        return path
    for path in parent.rglob("tor"):
        if path.is_file():
            return path
    return None
