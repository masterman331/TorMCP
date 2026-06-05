"""Playwright wrapper for a Tor-routed browser.

Approach: start a local `tor.exe` daemon (bundled with Tor Browser) on
127.0.0.1:9150, then launch Playwright's Firefox with a SOCKS5 proxy
pointing at it. The window stays visible (`headless=False`) so the user
can watch the agent work.
"""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from .config import TorMCPConfig, load_config
from .highlighter import get_highlighter_js
from .tor_paths import find_tor_browser, find_tor_daemon


class TorDaemon:
    """Manages a local `tor.exe` process."""

    def __init__(self, tor_exe: Path, socks_port: int = 9150, control_port: int = 9151):
        self.tor_exe = tor_exe
        self.socks_port = socks_port
        self.control_port = control_port
        self._proc: Optional[subprocess.Popen] = None
        self._log_path: Optional[Path] = None

    @property
    def is_running(self) -> bool:
        if self._proc is None:
            return False
        return self._proc.poll() is None

    def start(self, log_dir: Path) -> None:
        """Start the tor daemon. Returns once SOCKS port is accepting connections."""
        if self.is_running:
            return
        log_dir.mkdir(parents=True, exist_ok=True)
        self._log_path = log_dir / f"tor_{int(time.time())}.log"
        # tor.exe supports -f <torrc> but for defaults we can just run it.
        # The SOCKS port is configured via env or torrc; default is 9050.
        # We'll set the ports via command-line DataDirectory/etc not needed;
        # instead we pass -SOCKSPort and -ControlPort via the torrc-style flags.
        cmd = [
            str(self.tor_exe),
            f"SOCKSPort", str(self.socks_port),
            f"ControlPort", str(self.control_port),
            f"DataDirectory", str(log_dir / "tor_data"),
            "Log", "notice stdout",
        ]
        # On Windows, detach so it doesn't tie to our console
        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NO_WINDOW
        self._proc = subprocess.Popen(
            cmd,
            stdout=open(self._log_path, "w"),
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )
        # Wait for SOCKS port to be ready (tor bootstrap can take 5-30s)
        self._wait_for_port(timeout=60.0)

    def _wait_for_port(self, timeout: float = 60.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.socks_port), timeout=1.0):
                    return  # SOCKS is up
            except (OSError, ConnectionRefusedError):
                if self._proc and self._proc.poll() is not None:
                    raise RuntimeError(
                        f"tor daemon exited early (code {self._proc.returncode}); see {self._log_path}"
                    )
                time.sleep(0.5)
        raise TimeoutError(f"tor SOCKS port {self.socks_port} not ready after {timeout}s")

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self._proc = None


class TorBrowser:
    """Manages a single Tor-routed Firefox session."""

    def __init__(self, config: Optional[TorMCPConfig] = None):
        self.config = config or load_config()
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._daemon: Optional[TorDaemon] = None
        self._lock = asyncio.Lock()

    async def start(self) -> Page:
        """Start tor daemon + launch firefox with the SOCKS5 proxy."""
        async with self._lock:
            if self._page is not None:
                return self._page

            # Find tor binaries
            tor_exe = self.config.tor_browser_path or find_tor_browser()
            if tor_exe is None or not tor_exe.exists():
                raise FileNotFoundError(
                    "Tor Browser not found. Install it from https://www.torproject.org/ "
                    "and put it in your Desktop, or set TORMCP_TOR_BROWSER_PATH env var."
                )
            tor_daemon_exe = find_tor_daemon(tor_exe)
            if tor_daemon_exe is None:
                raise FileNotFoundError(
                    f"tor.exe not found alongside {tor_exe}. "
                    "Set TORMCP_TOR_BROWSER_PATH to your Tor Browser install dir's Browser/TorBrowser/Tor/."
                )

            # Start the tor daemon
            if not self._daemon or not self._daemon.is_running:
                self._daemon = TorDaemon(tor_daemon_exe, socks_port=self.config.tor_socks_port)
                log_dir = self.config.project_root / ".tormcp" / "logs"
                self._daemon.start(log_dir)

            # Launch Playwright Firefox with SOCKS5 proxy
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.firefox.launch(
                headless=self.config.headless,
                proxy={
                    "server": f"socks5://127.0.0.1:{self.config.tor_socks_port}",
                },
                args=["-no-remote"],
            )
            self._context = await self._browser.new_context(
                viewport={
                    "width": self.config.viewport_width,
                    "height": self.config.viewport_height,
                },
                accept_downloads=True,
            )
            self._page = await self._context.new_page()
            self._page.set_default_timeout(self.config.action_timeout_ms)
            self._page.set_default_navigation_timeout(self.config.navigation_timeout_ms)

            return self._page

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("Browser not started. Call start() first.")
        return self._page

    async def apply_highlighter(self) -> int:
        """Inject the highlighter JS. Returns element count."""
        if not self.config.highlight_enabled:
            # Clear any existing highlights and bail
            await self.page.evaluate(
                """() => {
                    document.querySelectorAll('.tormcp-highlight').forEach(el => {
                        el.classList.remove('tormcp-highlight');
                        el.removeAttribute('data-tormcp-id');
                    });
                    document.querySelectorAll('.tormcp-badge, .tormcp-tooltip').forEach(el => el.remove());
                    if (window.__tormcp_observer) { try { window.__tormcp_observer.disconnect(); } catch(e){} }
                }"""
            )
            return 0
        js = get_highlighter_js()
        result = await self.page.evaluate(js)
        if isinstance(result, dict):
            return int(result.get("count", 0))
        return 0

    def set_highlight_enabled(self, enabled: bool) -> None:
        self.config.highlight_enabled = enabled

    async def close(self) -> None:
        async with self._lock:
            try:
                if self._context:
                    await self._context.close()
            except Exception:
                pass
            try:
                if self._browser:
                    await self._browser.close()
            except Exception:
                pass
            try:
                if self._playwright:
                    await self._playwright.stop()
            except Exception:
                pass
            if self._daemon:
                self._daemon.stop()
            self._context = None
            self._browser = None
            self._playwright = None
            self._page = None
            self._daemon = None
