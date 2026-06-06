"""Take structured page snapshots (text + element map)."""
from __future__ import annotations

from typing import Any


async def get_element_map(page) -> list[dict[str, Any]]:
    """Read the live element map produced by the highlighter JS."""
    return await page.evaluate(
        "() => (window.__tormcp_elements || []).slice()"
    )


async def get_visible_text(page, max_chars: int = 20_000) -> str:
    """Extract visible page text, truncated."""
    text = await page.evaluate(
        """() => {
            function visibleText(node) {
                if (!node) return '';
                if (node.nodeType === Node.TEXT_NODE) {
                    return node.textContent.trim();
                }
                if (node.nodeType !== Node.ELEMENT_NODE) {
                    return '';
                }
                const cs = window.getComputedStyle(node);
                if (!cs || cs.display === 'none' || cs.visibility === 'hidden') return '';
                let out = '';
                for (const child of node.childNodes) {
                    out += ' ' + visibleText(child);
                }
                return out;
            }
            return visibleText(document.body).replace(/\\s+/g, ' ').trim();
        }"""
    )
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n... [truncated, {max_chars} chars shown] ..."
    return text


async def get_snapshot(page, max_chars: int = 20_000) -> dict[str, Any]:
    """Build a full page snapshot: url, title, text, elements, page state."""
    url = page.url
    title = await page.title()
    text = await get_visible_text(page, max_chars=max_chars)
    elements = await get_element_map(page)
    page_state = await page.evaluate("() => window.__tormcp_page || null")
    return {
        "url": url,
        "title": title,
        "text": text,
        "element_count": len(elements),
        "elements": elements,
        "page_state": page_state,
    }


def format_snapshot(snap: dict[str, Any], include_text: bool = True, max_elements: int = 200) -> str:
    """Pretty-print a snapshot for LLM consumption."""
    lines: list[str] = []
    lines.append(f"URL:   {snap['url']}")
    lines.append(f"Title: {snap['title']}")
    lines.append(f"Elements visible: {snap['element_count']}")
    lines.append("")

    # Page state block — orient the agent
    state = snap.get("page_state") or {}
    if state:
        flags = []
        if state.get("cookieBanner"):
            flags.append("🍪 cookie banner detected")
        if state.get("openDialogs", 0) > 0:
            flags.append(f"💬 {state['openDialogs']} open dialog(s)")
        if state.get("iframeCount", 0) > 0:
            flags.append(f"🪟 {state['iframeCount']} iframe(s)")
        rs = state.get("readyState", "?")
        sy = state.get("scrollY", 0)
        doc_h = state.get("docH", 0)
        vh = state.get("viewportH", 0)
        scroll_pct = int(100 * sy / max(doc_h - vh, 1)) if doc_h > vh else 0
        lines.append(
            f"Page: readyState={rs} | scrollY={sy}/{doc_h} ({scroll_pct}%) | "
            f"viewport={state.get('viewportW')}x{state.get('viewportH')}"
        )
        if flags:
            lines.append("Flags: " + " | ".join(flags))
        lines.append("")

    elements = snap.get("elements", [])[:max_elements]
    if elements:
        lines.append("Interactable elements (id: kind — text):")
        for el in elements:
            desc = el.get("text") or el.get("placeholder") or el.get("ariaLabel") or ""
            desc = desc.replace("\n", " ").strip()[:80]
            extra = ""
            if el.get("href"):
                extra = f" -> {el['href'][:60]}"
            if el.get("contenteditable"):
                extra += " [contenteditable]"
            if el.get("disabled"):
                extra += " [disabled]"
            # ARIA state — small, useful for dropdowns/toggles
            aria = el.get("ariaState") or {}
            if aria:
                bits = []
                if "aria-expanded" in aria: bits.append(f"expanded={aria['aria-expanded']}")
                if "aria-pressed" in aria: bits.append(f"pressed={aria['aria-pressed']}")
                if "aria-selected" in aria: bits.append(f"selected={aria['aria-selected']}")
                if "aria-checked" in aria: bits.append(f"checked={aria['aria-checked']}")
                if "aria-current" in aria: bits.append(f"current={aria['aria-current']}")
                if "aria-haspopup" in aria: bits.append(f"popup={aria['aria-haspopup']}")
                if bits:
                    extra += " {" + ", ".join(bits) + "}"
            if el.get("kind") == "scrollable":
                s = el.get("scroll") or {}
                extra += f" (vscroll={s.get('v', 0)}, hscroll={s.get('h', 0)})"
            lines.append(f"  [{el['id']}] {el['kind']} — {desc}{extra}")

    if include_text and snap.get("text"):
        lines.append("")
        lines.append("Page text:")
        lines.append(snap["text"][:8000])

    return "\n".join(lines)
