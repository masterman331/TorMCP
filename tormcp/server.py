"""FastMCP server exposing Tor Browser tools to the agent."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from .browser import TorBrowser
from .config import load_config
from .snapshot import format_snapshot, get_snapshot


mcp = FastMCP("tormcp")
_browser: Optional[TorBrowser] = None


async def _get_browser() -> TorBrowser:
    global _browser
    if _browser is None:
        _browser = TorBrowser()
        await _browser.start()
    return _browser


def _err(msg: str) -> str:
    return f"ERROR: {msg}"


def _ok(payload: Any) -> str:
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)


# ─────────────────────────── lifecycle ───────────────────────────


@mcp.tool()
async def open_browser() -> str:
    """Open Tor Browser (visible, not headless). Call this once at the start of a session."""
    try:
        b = await _get_browser()
        return _ok({"status": "open", "url": b.page.url, "title": await b.page.title()})
    except Exception as e:
        return _err(f"failed to open Tor Browser: {e}")


@mcp.tool()
async def close_browser() -> str:
    """Close Tor Browser."""
    global _browser
    if _browser is None:
        return _ok({"status": "already_closed"})
    await _browser.close()
    _browser = None
    return _ok({"status": "closed"})


# ─────────────────────────── navigation ───────────────────────────


@mcp.tool()
async def navigate(url: str) -> str:
    """
    Navigate to a URL. 15s timeout — if it takes longer, you get a 'too long' error.
    Returns a page snapshot (url, title, text, interactable element map).
    """
    b = await _get_browser()
    cfg = b.config
    if not (url.startswith("http://") or url.startswith("https://") or url.startswith("about:") or url.startswith("file:")):
        url = "https://" + url
    try:
        await b.page.goto(url, timeout=cfg.page_load_timeout_ms, wait_until="domcontentloaded")
    except asyncio.TimeoutError:
        return _err(f"navigate to {url} took longer than {cfg.page_load_timeout_ms / 1000}s — it is taking too long")
    except Exception as e:
        return _err(f"navigate failed: {e}")

    # Apply highlighter and snapshot
    try:
        count = await b.apply_highlighter()
    except Exception:
        count = 0
    snap = await get_snapshot(b.page, max_chars=cfg.max_snapshot_chars)
    return _ok({
        "loaded": True,
        "url": snap["url"],
        "title": snap["title"],
        "element_count": count,
        "snapshot": format_snapshot(snap, include_text=True),
    })


@mcp.tool()
async def reload(wait: bool = True) -> str:
    """Reload the current page."""
    b = await _get_browser()
    await b.page.reload(wait_until="domcontentloaded" if wait else "commit")
    await b.apply_highlighter()
    return _ok({"reloaded": True, "url": b.page.url})


@mcp.tool()
async def go_back() -> str:
    """Go back in history."""
    b = await _get_browser()
    try:
        await b.page.go_back(timeout=b.config.navigation_timeout_ms)
    except Exception as e:
        return _err(f"go_back: {e}")
    await b.apply_highlighter()
    return _ok({"url": b.page.url})


@mcp.tool()
async def go_forward() -> str:
    """Go forward in history."""
    b = await _get_browser()
    try:
        await b.page.go_forward(timeout=b.config.navigation_timeout_ms)
    except Exception as e:
        return _err(f"go_forward: {e}")
    await b.apply_highlighter()
    return _ok({"url": b.page.url})


# ─────────────────────────── observation ───────────────────────────


@mcp.tool()
async def snapshot(include_text: bool = True) -> str:
    """
    Re-snapshot the current page. Returns the live element map (with IDs) and visible text.
    Use this whenever the DOM may have changed, or to refresh element IDs after a click/load.
    """
    b = await _get_browser()
    await b.apply_highlighter()
    snap = await get_snapshot(b.page, max_chars=b.config.max_snapshot_chars)
    return _ok(format_snapshot(snap, include_text=include_text))


@mcp.tool()
async def screenshot(path: Optional[str] = None, full_page: bool = False) -> str:
    """Take a screenshot. Saves to ./screenshots/ if no path given. Returns the saved path."""
    b = await _get_browser()
    if path is None:
        out = b.config.screenshot_dir / f"shot_{int(asyncio.get_event_loop().time() * 1000)}.png"
    else:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
    await b.page.screenshot(path=str(out), full_page=full_page)
    return _ok({"saved": str(out)})


@mcp.tool()
async def get_url() -> str:
    """Get the current URL."""
    b = await _get_browser()
    return _ok({"url": b.page.url, "title": await b.page.title()})


# ─────────────────────────── interaction ───────────────────────────


@mcp.tool()
async def click(element_id: int, button: str = "left") -> str:
    """
    Click an interactable element by its ID (from the snapshot).
    After clicking, the page is auto-snapshotted so you get the new state.
    """
    b = await _get_browser()
    try:
        async with b.page.expect_navigation(wait_until="domcontentloaded", timeout=b.config.action_timeout_ms):
            await b.page.click(
                f'[data-tormcp-id="{element_id}"]',
                button=button,
            )
    except Exception as nav_exc:
        # Non-navigation clicks (e.g. dropdowns, SPA tab switches) won't trigger
        # expect_navigation. Fall back to a small wait + highlighter.
        try:
            await b.page.wait_for_timeout(400)
        except Exception:
            pass
        if "element" in str(nav_exc).lower() or "timeout" in str(nav_exc).lower():
            # Try without expect_navigation — element may have been a SPA control
            try:
                await b.page.click(
                    f'[data-tormcp-id="{element_id}"]',
                    button=button,
                    timeout=b.config.action_timeout_ms,
                )
                await b.page.wait_for_timeout(400)
            except Exception as e:
                return _err(f"click on element {element_id} failed: {e}")
        else:
            return _err(f"click on element {element_id} failed: {nav_exc}")
    # Apply highlighter and snapshot
    try:
        count = await b.apply_highlighter()
    except Exception:
        count = 0
    snap = await get_snapshot(b.page, max_chars=b.config.max_snapshot_chars)
    return _ok({"clicked": element_id, "element_count": count, "snapshot": format_snapshot(snap, include_text=False)})


@mcp.tool()
async def type_text(element_id: int, text: str, press_enter: bool = False, clear_first: bool = True) -> str:
    """
    Type text into an input/textarea identified by its snapshot ID.
    Set press_enter=True to submit. clear_first=True wipes existing content first.
    """
    b = await _get_browser()
    selector = f'[data-tormcp-id="{element_id}"]'
    try:
        if clear_first:
            await b.page.fill(selector, "", timeout=b.config.action_timeout_ms)
        await b.page.type(selector, text, timeout=b.config.action_timeout_ms)
        if press_enter:
            await b.page.keyboard.press("Enter")
    except Exception as e:
        return _err(f"type_text on element {element_id} failed: {e}")
    await b.page.wait_for_timeout(200)
    return _ok({"typed_into": element_id, "text": text, "press_enter": press_enter})


@mcp.tool()
async def press_key(key: str) -> str:
    """
    Press a keyboard key. Examples: 'Enter', 'Escape', 'Tab', 'ArrowDown',
    'Control+a', 'Control+Shift+Delete', 'PageDown'.
    """
    b = await _get_browser()
    try:
        await b.page.keyboard.press(key)
    except Exception as e:
        return _err(f"press_key '{key}' failed: {e}")
    await b.page.wait_for_timeout(200)
    return _ok({"pressed": key})


@mcp.tool()
async def hover(element_id: int) -> str:
    """Hover an element by ID."""
    b = await _get_browser()
    try:
        await b.page.hover(
            f'[data-tormcp-id="{element_id}"]',
            timeout=b.config.action_timeout_ms,
        )
    except Exception as e:
        return _err(f"hover on element {element_id} failed: {e}")
    return _ok({"hovered": element_id})


@mcp.tool()
async def scroll(direction: str = "down", amount: int = 500) -> str:
    """Scroll the page. direction: up/down/left/right. amount: pixels."""
    b = await _get_browser()
    dx, dy = 0, 0
    if direction == "down":
        dy = amount
    elif direction == "up":
        dy = -amount
    elif direction == "right":
        dx = amount
    elif direction == "left":
        dx = -amount
    else:
        return _err(f"unknown direction '{direction}' (use up/down/left/right)")
    await b.page.evaluate(f"window.scrollBy({dx}, {dy})")
    await b.apply_highlighter()
    return _ok({"scrolled": direction, "amount": amount})


@mcp.tool()
async def scroll_to_element(element_id: int) -> str:
    """Scroll the given element into view."""
    b = await _get_browser()
    try:
        await b.page.evaluate(
            f"document.querySelector('[data-tormcp-id=\"{element_id}\"]')?.scrollIntoView({{block:'center'}})"
        )
    except Exception as e:
        return _err(f"scroll_to_element {element_id} failed: {e}")
    return _ok({"scrolled_to": element_id})


@mcp.tool()
async def select_option(element_id: int, value: Optional[str] = None, label: Optional[str] = None) -> str:
    """Select an option in a <select> by value or visible label."""
    b = await _get_browser()
    selector = f'[data-tormcp-id="{element_id}"]'
    try:
        if value is not None:
            await b.page.select_option(selector, value=value)
        elif label is not None:
            await b.page.select_option(selector, label=label)
        else:
            return _err("select_option needs 'value' or 'label'")
    except Exception as e:
        return _err(f"select_option failed: {e}")
    return _ok({"selected": element_id, "value": value, "label": label})


@mcp.tool()
async def check(element_id: int, checked: bool = True) -> str:
    """Check or uncheck a checkbox/radio by ID."""
    b = await _get_browser()
    try:
        await b.page.set_checked(
            f'[data-tormcp-id="{element_id}"]',
            checked=checked,
            timeout=b.config.action_timeout_ms,
        )
    except Exception as e:
        return _err(f"check failed: {e}")
    return _ok({"element": element_id, "checked": checked})


# ─────────────────────────── files ───────────────────────────


@mcp.tool()
async def download(element_id: int, save_path: Optional[str] = None) -> str:
    """Click a download link/button and save the file."""
    b = await _get_browser()
    if save_path is None:
        save_path = str(b.config.download_dir)
    save_dir = Path(save_path)
    if save_dir.is_dir() or save_path.endswith(("/", "\\")):
        save_dir.mkdir(parents=True, exist_ok=True)
    try:
        async with b.page.expect_download(timeout=b.config.action_timeout_ms) as dl_info:
            await b.page.click(f'[data-tormcp-id="{element_id}"]', timeout=b.config.action_timeout_ms)
        download = await dl_info.value
        if save_dir.is_dir():
            target = save_dir / download.suggested_filename
        else:
            target = save_dir
        target.parent.mkdir(parents=True, exist_ok=True)
        await download.save_as(str(target))
    except Exception as e:
        return _err(f"download failed: {e}")
    return _ok({"saved_to": str(target), "filename": download.suggested_filename})


@mcp.tool()
async def upload(element_id: int, file_paths: list[str]) -> str:
    """Upload files via a file input identified by ID. Provide one or more absolute paths."""
    b = await _get_browser()
    try:
        await b.page.set_input_files(
            f'[data-tormcp-id="{element_id}"]',
            file_paths,
            timeout=b.config.action_timeout_ms,
        )
    except Exception as e:
        return _err(f"upload failed: {e}")
    return _ok({"uploaded": file_paths})


# ─────────────────────────── tabs ───────────────────────────


@mcp.tool()
async def new_tab(url: Optional[str] = None) -> str:
    """Open a new tab. Optionally navigate to a URL."""
    b = await _get_browser()
    page = await b._context.new_page()  # noqa: SLF001
    if url:
        try:
            await page.goto(url, timeout=b.config.navigation_timeout_ms, wait_until="domcontentloaded")
        except Exception as e:
            return _err(f"new_tab navigation failed: {e}")
    # Switch the active page to the new one
    b._page = page  # noqa: SLF001
    await b.apply_highlighter()
    return _ok({"opened": url, "url": page.url})


@mcp.tool()
async def list_tabs() -> str:
    """List all open tabs/pages."""
    b = await _get_browser()
    pages = b._context.pages  # noqa: SLF001
    return _ok([
        {"index": i, "url": p.url, "title": await p.title(), "active": p is b._page}  # noqa: SLF001
        for i, p in enumerate(pages)
    ])


@mcp.tool()
async def switch_tab(index: int) -> str:
    """Switch the active tab to the given index (from list_tabs)."""
    b = await _get_browser()
    pages = b._context.pages  # noqa: SLF001
    if index < 0 or index >= len(pages):
        return _err(f"tab index {index} out of range (0..{len(pages) - 1})")
    b._page = pages[index]  # noqa: SLF001
    await pages[index].bring_to_front()
    await b.apply_highlighter()
    return _ok({"active": index, "url": pages[index].url})


@mcp.tool()
async def close_tab(index: Optional[int] = None) -> str:
    """Close a tab by index, or the current tab if index is None."""
    b = await _get_browser()
    pages = b._context.pages  # noqa: SLF001
    if not pages:
        return _err("no tabs open")
    if index is None:
        page = b._page
    else:
        if index < 0 or index >= len(pages):
            return _err(f"tab index {index} out of range")
        page = pages[index]
    await page.close()
    # Set active to the first remaining page
    remaining = b._context.pages  # noqa: SLF001
    if remaining:
        b._page = remaining[0]  # noqa: SLF001
        await b.apply_highlighter()
    return _ok({"closed": index, "remaining": len(remaining)})


# ─────────────────────────── raw escape hatches ───────────────────────────


@mcp.tool()
async def evaluate(js: str) -> str:
    """
    Run arbitrary JavaScript in the current page. Returns the result as JSON if possible.
    Use this for escape-hatch operations not covered by other tools.
    """
    b = await _get_browser()
    try:
        result = await b.page.evaluate(js)
    except Exception as e:
        return _err(f"evaluate failed: {e}")
    return _ok({"result": result})


@mcp.tool()
async def wait_for(text: Optional[str] = None, selector: Optional[str] = None, timeout_ms: int = 15_000) -> str:
    """Wait until some text appears on the page, or a CSS selector matches, or just sleep."""
    b = await _get_browser()
    if text:
        try:
            await b.page.get_by_text(text, exact=False).first.wait_for(timeout=timeout_ms)
        except Exception as e:
            return _err(f"wait_for text '{text}' failed: {e}")
    elif selector:
        try:
            await b.page.wait_for_selector(selector, timeout=timeout_ms)
        except Exception as e:
            return _err(f"wait_for selector '{selector}' failed: {e}")
    else:
        await b.page.wait_for_timeout(min(timeout_ms, 15_000))
    return _ok({"waited": True})


@mcp.tool()
async def rehighlight() -> str:
    """Force a re-pass of the element highlighter (useful after heavy DOM changes)."""
    b = await _get_browser()
    count = await b.apply_highlighter()
    return _ok({"count": count})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
