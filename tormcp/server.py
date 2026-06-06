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

    Most clicks (SPA controls, dropdowns, buttons that don't trigger a full
    navigation) do NOT wait for navigation. We give navigation a short
    grace window (1.5s) — if it starts, we wait for it; if not, we move on
    immediately. This avoids burning the full action timeout (15s) on every
    non-navigating click.
    """
    b = await _get_browser()
    selector = f'[data-tormcp-id="{element_id}"]'
    try:
        navigated = False
        try:
            async with b.page.expect_navigation(wait_until="domcontentloaded", timeout=1500):
                await b.page.click(selector, button=button)
            navigated = True
        except Exception:
            # Not a navigation click — that's fine, just continue.
            pass
        if not navigated:
            # Already clicked inside the expect_navigation block; if we got here
            # the click did not start a nav. Just give the SPA a tick to settle.
            try:
                await b.page.wait_for_timeout(250)
            except Exception:
                pass
    except Exception as e:
        return _err(f"click on element {element_id} failed: {e}")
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
    Type text into an input/textarea/contenteditable identified by its snapshot ID.
    Set press_enter=True to submit. clear_first=True wipes existing content first.

    Detects contenteditable elements (used by modern chat UIs like ChatGPT, Perplexity,
    Notion) and switches to a keyboard-based path: focus + Ctrl+A + Delete, then
    keystroke-by-keystroke typing. This works for both plain contenteditable and
    React/Vue controlled editors.
    """
    b = await _get_browser()
    selector = f'[data-tormcp-id="{element_id}"]'
    try:
        is_ce = await b.page.evaluate(
            f"""() => {{
                const el = document.querySelector('{selector}');
                if (!el) return false;
                if (el.isContentEditable) return true;
                const v = el.getAttribute('contenteditable');
                return v === '' || v === 'true' || v === 'plaintext-only';
            }}"""
        )
        if is_ce:
            # Focus the contenteditable. Use focus() (not click) to avoid scroll
            # jank and to work on elements that have 0 size when empty. Many
            # SPAs attach input handlers on focus.
            try:
                await b.page.focus(selector, timeout=b.config.action_timeout_ms)
            except Exception:
                # Fall back to click if focus fails (some sites block programmatic focus)
                try:
                    await b.page.click(selector, force=True, timeout=b.config.action_timeout_ms)
                except Exception:
                    await b.page.evaluate(
                        f"() => document.querySelector('{selector}')?.focus()"
                    )
            if clear_first:
                # Select-all + delete works for both contenteditable and
                # nested React controlled components.
                await b.page.keyboard.press("ControlOrMeta+A")
                await b.page.keyboard.press("Delete")
            # Real keystrokes — React/Vue controlled inputs need this, not
            # value/innerHTML assignment.
            await b.page.keyboard.type(text, delay=5)
        else:
            if clear_first:
                await b.page.fill(selector, "", timeout=b.config.action_timeout_ms)
            await b.page.type(selector, text, timeout=b.config.action_timeout_ms)
        if press_enter:
            await b.page.keyboard.press("Enter")
    except Exception as e:
        return _err(f"type_text on element {element_id} failed: {e}")
    await b.page.wait_for_timeout(200)
    return _ok({
        "typed_into": element_id,
        "text": text,
        "press_enter": press_enter,
        "contenteditable": bool(is_ce),
    })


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


# ─────────────────────────── content extraction ───────────────────────────


@mcp.tool()
async def extract_links(text_filter: Optional[str] = None) -> str:
    """
    Get all links on the current page as structured data.
    If text_filter is given, only return links whose text or href contains it (case-insensitive).
    """
    b = await _get_browser()
    try:
        links = await b.page.evaluate(
            """(filter) => {
                const out = [];
                document.querySelectorAll('a[href]').forEach(a => {
                    const text = (a.innerText || a.getAttribute('aria-label') || '').trim();
                    const href = a.href;
                    if (filter) {
                        const f = filter.toLowerCase();
                        if (!text.toLowerCase().includes(f) && !href.toLowerCase().includes(f)) return;
                    }
                    out.push({text: text.slice(0, 200), href, rel: a.rel || null, target: a.target || null});
                });
                return out;
            }""",
            text_filter or "",
        )
    except Exception as e:
        return _err(f"extract_links failed: {e}")
    return _ok({"count": len(links), "links": links})


@mcp.tool()
async def extract_images() -> str:
    """Get all images on the current page as structured data."""
    b = await _get_browser()
    try:
        imgs = await b.page.evaluate(
            """() => {
                const out = [];
                document.querySelectorAll('img').forEach(img => {
                    const r = img.getBoundingClientRect();
                    out.push({
                        src: img.src || null,
                        alt: img.alt || null,
                        title: img.title || null,
                        width: r.width || img.naturalWidth,
                        height: r.height || img.naturalHeight,
                        visible: r.width > 0 && r.height > 0,
                    });
                });
                return out;
            }"""
        )
    except Exception as e:
        return _err(f"extract_images failed: {e}")
    return _ok({"count": len(imgs), "images": imgs})


@mcp.tool()
async def extract_headings() -> str:
    """Get all h1-h6 headings with their text content, in document order."""
    b = await _get_browser()
    try:
        hs = await b.page.evaluate(
            """() => {
                const out = [];
                document.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach(h => {
                    out.push({level: parseInt(h.tagName.slice(1)), text: (h.innerText || '').trim().slice(0, 300)});
                });
                return out;
            }"""
        )
    except Exception as e:
        return _err(f"extract_headings failed: {e}")
    return _ok({"count": len(hs), "headings": hs})


@mcp.tool()
async def get_metadata() -> str:
    """
    Get page metadata: title, meta description, OpenGraph tags, Twitter card,
    canonical link, favicon, lang, charset.
    """
    b = await _get_browser()
    try:
        meta = await b.page.evaluate(
            """() => {
                const get = (sel, attr) => {
                    const el = document.querySelector(sel);
                    return el ? (attr ? el.getAttribute(attr) : el.content) : null;
                };
                const og = {};
                document.querySelectorAll('meta[property^="og:"]').forEach(m => {
                    og[m.getAttribute('property').slice(3)] = m.getAttribute('content');
                });
                const tw = {};
                document.querySelectorAll('meta[name^="twitter:"]').forEach(m => {
                    tw[m.getAttribute('name').slice(8)] = m.getAttribute('content');
                });
                const canonical = document.querySelector('link[rel="canonical"]');
                const icon = document.querySelector('link[rel*="icon"]');
                return {
                    title: document.title,
                    description: get('meta[name="description"]', 'content'),
                    keywords: get('meta[name="keywords"]', 'content'),
                    author: get('meta[name="author"]', 'content'),
                    lang: document.documentElement.lang || null,
                    charset: document.characterSet,
                    canonical: canonical ? canonical.href : null,
                    favicon: icon ? icon.href : null,
                    og, twitter: tw,
                };
            }"""
        )
    except Exception as e:
        return _err(f"get_metadata failed: {e}")
    return _ok(meta)


@mcp.tool()
async def find_text(text: str) -> str:
    """
    Find elements containing the given text. Returns their tormcp IDs and kinds.
    Useful when you know the text but not the element ID.
    """
    b = await _get_browser()
    try:
        matches = await b.page.evaluate(
            """(needle) => {
                const out = [];
                const lower = needle.toLowerCase();
                document.querySelectorAll('[data-tormcp-id]').forEach(el => {
                    const t = (el.innerText || el.value || el.placeholder || '').toLowerCase();
                    if (t.includes(lower)) {
                        out.push({id: parseInt(el.dataset.tormcpId), tag: el.tagName.toLowerCase(), text: (el.innerText || el.value || '').trim().slice(0, 120)});
                    }
                });
                return out;
            }""",
            text,
        )
    except Exception as e:
        return _err(f"find_text failed: {e}")
    return _ok({"count": len(matches), "matches": matches})


@mcp.tool()
async def find_links_with(text: str) -> str:
    """
    Find links whose text or href contains the given substring (case-insensitive).
    Returns link data + tormcp ID of the anchor when available.
    """
    b = await _get_browser()
    try:
        matches = await b.page.evaluate(
            """(needle) => {
                const out = [];
                const lower = needle.toLowerCase();
                document.querySelectorAll('a[href]').forEach(a => {
                    const t = (a.innerText || a.getAttribute('aria-label') || '').toLowerCase();
                    if (t.includes(lower) || a.href.toLowerCase().includes(lower)) {
                        out.push({
                            id: a.dataset.tormcpId ? parseInt(a.dataset.tormcpId) : null,
                            text: (a.innerText || '').trim().slice(0, 200),
                            href: a.href,
                        });
                    }
                });
                return out;
            }""",
            text,
        )
    except Exception as e:
        return _err(f"find_links_with failed: {e}")
    return _ok({"count": len(matches), "matches": matches})


# ─────────────────────────── element inspection ───────────────────────────


@mcp.tool()
async def get_element_text(element_id: int) -> str:
    """Get the cleaned text content of a specific element."""
    b = await _get_browser()
    try:
        text = await b.page.evaluate(
            f"() => document.querySelector('[data-tormcp-id=\"{element_id}\"]')?.innerText?.trim() || ''"
        )
    except Exception as e:
        return _err(f"get_element_text failed: {e}")
    return _ok({"id": element_id, "text": text})


@mcp.tool()
async def get_element_html(element_id: int) -> str:
    """Get the inner HTML of a specific element (for debugging structure)."""
    b = await _get_browser()
    try:
        html = await b.page.evaluate(
            f"() => document.querySelector('[data-tormcp-id=\"{element_id}\"]')?.innerHTML || ''"
        )
    except Exception as e:
        return _err(f"get_element_html failed: {e}")
    return _ok({"id": element_id, "html": html[:50_000]})


@mcp.tool()
async def get_element_attrs(element_id: int) -> str:
    """Get all attributes of a specific element as a dict."""
    b = await _get_browser()
    try:
        attrs = await b.page.evaluate(
            f"""() => {{
                const el = document.querySelector('[data-tormcp-id="{element_id}"]');
                if (!el) return null;
                const out = {{}};
                for (const a of el.attributes) out[a.name] = a.value;
                out._tag = el.tagName.toLowerCase();
                out._id = el.id || null;
                out._className = el.className || null;
                return out;
            }}"""
        )
    except Exception as e:
        return _err(f"get_element_attrs failed: {e}")
    if attrs is None:
        return _err(f"no element with id {element_id}")
    return _ok(attrs)


@mcp.tool()
async def get_computed_style(element_id: int, property: Optional[str] = None) -> str:
    """
    Get the computed CSS style of an element. If `property` is given, returns just that
    one (e.g. 'color', 'background-color', 'font-family'). Otherwise returns a curated set
    of design-relevant properties.
    """
    b = await _get_browser()
    curated = [
        "display", "visibility", "position",
        "color", "background-color", "background-image",
        "font-family", "font-size", "font-weight", "line-height",
        "padding", "margin", "border", "border-radius",
        "width", "height", "max-width", "min-height",
        "opacity", "transform", "transition", "animation",
        "box-shadow", "text-align", "text-decoration",
    ]
    try:
        style = await b.page.evaluate(
            f"""(props) => {{
                const el = document.querySelector('[data-tormcp-id="{element_id}"]');
                if (!el) return null;
                const cs = window.getComputedStyle(el);
                const out = {{}};
                for (const p of props) out[p] = cs.getPropertyValue(p);
                return out;
            }}""",
            [property] if property else curated,
        )
    except Exception as e:
        return _err(f"get_computed_style failed: {e}")
    if style is None:
        return _err(f"no element with id {element_id}")
    return _ok({"id": element_id, "style": style})


# ─────────────────────────── element screenshot & highlighter control ───────────────────────────


@mcp.tool()
async def screenshot_element(element_id: int, path: Optional[str] = None) -> str:
    """Take a screenshot of a single element (not the full page)."""
    b = await _get_browser()
    if path is None:
        out = b.config.screenshot_dir / f"element_{element_id}_{int(asyncio.get_event_loop().time() * 1000)}.png"
    else:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
    try:
        await b.page.locator(f'[data-tormcp-id="{element_id}"]').screenshot(path=str(out), timeout=b.config.action_timeout_ms)
    except Exception as e:
        return _err(f"screenshot_element failed: {e}")
    return _ok({"saved": str(out), "element": element_id})


@mcp.tool()
async def set_highlight(enabled: bool) -> str:
    """
    Toggle the live element highlighter. When disabled, all badges/outlines are
    removed and won't re-appear on navigation. Useful for clean screenshots.
    """
    b = await _get_browser()
    b.set_highlight_enabled(enabled)
    count = await b.apply_highlighter()
    return _ok({"highlight_enabled": enabled, "elements_visible": count})


# ─────────────────────────── viewport & scroll ───────────────────────────


@mcp.tool()
async def set_viewport(width: int, height: int) -> str:
    """
    Resize the browser viewport (in CSS pixels). Useful for responsive/mobile testing.
    Page content will reflow but won't auto-reload.
    """
    b = await _get_browser()
    try:
        await b.page.set_viewport_size({"width": int(width), "height": int(height)})
    except Exception as e:
        return _err(f"set_viewport failed: {e}")
    return _ok({"width": width, "height": height})


@mcp.tool()
async def scroll_to(percent: int) -> str:
    """Scroll the page to a given percentage of its total height (0..100)."""
    b = await _get_browser()
    if percent < 0 or percent > 100:
        return _err("percent must be 0..100")
    await b.page.evaluate(
        f"window.scrollTo({{top: (document.documentElement.scrollHeight - window.innerHeight) * {percent / 100}, behavior: 'auto'}})"
    )
    await b.apply_highlighter()
    return _ok({"scrolled_to": f"{percent}%" })


@mcp.tool()
async def scroll_to_top() -> str:
    """Scroll to the top of the page."""
    b = await _get_browser()
    await b.page.evaluate("window.scrollTo(0, 0)")
    return _ok({"scrolled_to": "top"})


@mcp.tool()
async def scroll_to_bottom() -> str:
    """Scroll to the bottom of the page."""
    b = await _get_browser()
    await b.page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    return _ok({"scrolled_to": "bottom"})


@mcp.tool()
async def dismiss_cookie_banner() -> str:
    """
    Try to find and click a cookie-consent / GDPR banner accept button.
    Tries a bunch of common patterns (OneTrust, Cookiebot, CookieConsent, generic).
    Returns which pattern matched (or that nothing was found).
    """
    b = await _get_browser()
    tried = []
    # Common selectors in priority order
    selectors = [
        'button:has-text("Accept all")',
        'button:has-text("Accept All")',
        'button:has-text("Accept")',
        'button:has-text("I agree")',
        'button:has-text("I Accept")',
        'button:has-text("Allow all")',
        'button:has-text("Allow All")',
        'button:has-text("OK")',
        'button:has-text("Got it")',
        'button[aria-label*="Accept" i]',
        'button[title*="Accept" i]',
        'a:has-text("Accept")',
        '#onetrust-accept-btn-handler',
        '.onetrust-close-btn-handler',
        '#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll',
        '#CybotCookiebotDialogBodyButtonAccept',
        '.cc-allow', '.cc-dismiss', '.cc-accept',
        '[data-testid="cookie-accept"]',
        '[data-action="accept"]',
        'button.js-cookie-consent-accept',
        'button.cookie-accept',
        '#cookie-accept', '#accept-cookies',
    ]
    for sel in selectors:
        tried.append(sel)
        try:
            loc = b.page.locator(sel).first
            if await loc.count() > 0 and await loc.is_visible():
                await loc.click(timeout=2000)
                await b.apply_highlighter()
                return _ok({"clicked": sel, "tried": tried})
        except Exception:
            continue
    return _ok({"clicked": None, "tried": tried, "note": "no cookie banner found"})


# ─────────────────────────── search & nav helpers ───────────────────────────


@mcp.tool()
async def search(query: str, engine: str = "duckduckgo") -> str:
    """
    Quick search shortcut. Goes to the search engine's results page for `query`.
    Supported engines: duckduckgo (default), google, bing, brave, startpage, kagi, mojeek, yandex, ecosia.
    Returns a snapshot of the results page.
    """
    engines = {
        "duckduckgo": "https://duckduckgo.com/?q={q}",
        "google": "https://www.google.com/search?q={q}",
        "bing": "https://www.bing.com/search?q={q}",
        "brave": "https://search.brave.com/search?q={q}",
        "startpage": "https://www.startpage.com/do/search?q={q}",
        "kagi": "https://kagi.com/search?q={q}",
        "mojeek": "https://www.mojeek.com/search?q={q}",
        "yandex": "https://yandex.com/search/?text={q}",
        "ecosia": "https://www.ecosia.org/search?q={q}",
    }
    engine = (engine or "duckduckgo").lower()
    if engine not in engines:
        return _err(f"unknown engine '{engine}'. Supported: {', '.join(engines.keys())}")
    import urllib.parse
    url = engines[engine].format(q=urllib.parse.quote_plus(query))
    return await navigate(url)


@mcp.tool()
async def open_in_new_tab(element_id: int) -> str:
    """Open a link in a new tab (simulates a middle-click or ctrl+click)."""
    b = await _get_browser()
    try:
        async with b._context.expect_page(timeout=b.config.action_timeout_ms) as new_page_info:  # noqa: SLF001
            await b.page.click(
                f'[data-tormcp-id="{element_id}"]',
                modifiers=["Control"],
            )
        new_page = await new_page_info.value
        await new_page.wait_for_load_state("domcontentloaded", timeout=b.config.navigation_timeout_ms)
    except Exception as e:
        return _err(f"open_in_new_tab failed: {e}")
    # Don't switch to the new page — keep current active. Just register it.
    pages = b._context.pages  # noqa: SLF001
    return _ok({"opened_in_new_tab": True, "new_tab_url": new_page.url, "total_tabs": len(pages)})


@mcp.tool()
async def wait_for_element(element_id: int, timeout_ms: int = 15_000) -> str:
    """Wait until an element with the given tormcp-id appears (or timeout)."""
    b = await _get_browser()
    try:
        await b.page.wait_for_selector(
            f'[data-tormcp-id="{element_id}"]',
            timeout=timeout_ms,
        )
    except Exception as e:
        return _err(f"wait_for_element {element_id} failed: {e}")
    return _ok({"appeared": element_id})


@mcp.tool()
async def reload_bypass_cache() -> str:
    """Reload the current page, bypassing the HTTP cache (hard reload)."""
    b = await _get_browser()
    try:
        await b.page.reload(wait_until="domcontentloaded", bypass_cache=True)
    except Exception as e:
        return _err(f"reload_bypass_cache failed: {e}")
    await b.apply_highlighter()
    return _ok({"reloaded": True, "url": b.page.url})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
