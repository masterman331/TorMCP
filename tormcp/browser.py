"""Playwright wrapper for Tor Browser."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from .config import TorMCPConfig, load_config
from .highlighter import get_highlighter_js
from .tor_paths import find_tor_browser, find_tor_profile


class TorBrowser:
    """Manages a single Tor Browser session."""

    def __init__(self, config: Optional[TorMCPConfig] = None):
        self.config = config or load_config()
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._lock = asyncio.Lock()

    async def start(self) -> Page:
        """Launch Tor Browser and return the first page."""
        async with self._lock:
            if self._page is not None:
                return self._page

            tor_exe = self.config.tor_browser_path or find_tor_browser()
            if tor_exe is None or not tor_exe.exists():
                raise FileNotFoundError(
                    "Tor Browser not found. Install it from https://www.torproject.org/ "
                    "and put it in your Desktop, or set TORMCP_TOR_BROWSER_PATH env var."
                )

            tor_profile = self.config.tor_profile_dir or find_tor_profile(tor_exe)

            self._playwright = await async_playwright().start()

            # Tor Browser is a hardened Firefox fork. We launch it as Firefox with the
            # Tor binary, in a fresh Tor-managed profile so it boots its own Tor daemon.
            launch_kwargs: dict = dict(
                headless=self.config.headless,
                args=[
                    "-no-remote",
                ],
            )
            if tor_exe:
                launch_kwargs["executable_path"] = str(tor_exe)
            # Note: when launching Tor Browser, we DON'T pass a custom profile — it
            # has its own bundled one that starts the Tor daemon. Reusing the bundled
            # profile is essential for Tor routing to work.

            self._browser = await self._playwright.firefox.launch(**launch_kwargs)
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
        js = get_highlighter_js()
        result = await self.page.evaluate(js)
        if isinstance(result, dict):
            return int(result.get("count", 0))
        return 0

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
            self._context = None
            self._browser = None
            self._playwright = None
            self._page = None
