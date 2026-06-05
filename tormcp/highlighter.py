"""JS/CSS for live element highlighting injected into the page."""
from __future__ import annotations

HIGHLIGHTER_JS = r"""
(() => {
  // Tormcp element highlighter
  // Tags every interactable element with a numbered, color-coded badge.

  const STYLE_ID = 'tormcp-style';
  const BADGES_ID = 'tormcp-badges';

  // Inject CSS once
  if (!document.getElementById(STYLE_ID)) {
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
      .tormcp-highlight {
        outline: 3px solid var(--tormcp-color, #ec4899) !important;
        outline-offset: 2px !important;
        position: relative !important;
        cursor: pointer !important;
        transition: outline-color 0.15s ease;
      }
      .tormcp-highlight:hover {
        outline-width: 4px !important;
        filter: brightness(1.05);
      }
      .tormcp-badge {
        position: fixed !important;
        background: var(--tormcp-color, #ec4899) !important;
        color: #fff !important;
        font: bold 11px/1.2 ui-monospace, Menlo, Consolas, monospace !important;
        padding: 3px 6px !important;
        border-radius: 4px !important;
        border: 1.5px solid #fff !important;
        box-shadow: 0 2px 6px rgba(0,0,0,0.45) !important;
        z-index: 2147483647 !important;
        pointer-events: none !important;
        white-space: nowrap !important;
        text-shadow: 0 1px 1px rgba(0,0,0,0.4) !important;
      }
      .tormcp-tooltip {
        position: fixed !important;
        background: rgba(15, 23, 42, 0.96) !important;
        color: #f8fafc !important;
        font: 11px/1.4 ui-monospace, Menlo, Consolas, monospace !important;
        padding: 5px 8px !important;
        border-radius: 4px !important;
        border: 1px solid #334155 !important;
        box-shadow: 0 2px 6px rgba(0,0,0,0.5) !important;
        z-index: 2147483646 !important;
        pointer-events: none !important;
        max-width: 360px !important;
        word-break: break-word !important;
      }
    `;
    document.documentElement.appendChild(style);
  }

  // Badges container
  let badgesRoot = document.getElementById(BADGES_ID);
  if (!badgesRoot) {
    badgesRoot = document.createElement('div');
    badgesRoot.id = BADGES_ID;
    badgesRoot.style.cssText = 'position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;pointer-events:none;';
    document.documentElement.appendChild(badgesRoot);
  } else {
    badgesRoot.innerHTML = '';
  }

  const TYPE_COLORS = {
    link: '#3b82f6',
    button: '#10b981',
    submit: '#10b981',
    input: '#f59e0b',
    textarea: '#f97316',
    select: '#a855f7',
    checkbox: '#06b6d4',
    radio: '#06b6d4',
    clickable: '#ec4899',
    tabindex: '#8b5cf6',
  };

  // Disabled flag — when set, the observer short-circuits and apply_highlighter
  // clears existing badges instead of re-applying. Avoids a race where the
  // observer fires mid-clear and re-inserts highlights.
  if (window.__tormcp_disabled) {
    document.querySelectorAll('.tormcp-highlight').forEach(el => el.classList.remove('tormcp-highlight'));
    document.querySelectorAll('.tormcp-badge, .tormcp-tooltip').forEach(el => el.remove());
    if (window.__tormcp_observer) { try { window.__tormcp_observer.disconnect(); } catch (e) {} }
    window.__tormcp_observer = null;
    return { count: 0, elements: [], disabled: true };
  }

  function classify(el) {
    const tag = el.tagName;
    if (tag === 'A') return { kind: 'link', color: TYPE_COLORS.link };
    if (tag === 'BUTTON') return { kind: 'button', color: TYPE_COLORS.button };
    if (tag === 'TEXTAREA') return { kind: 'textarea', color: TYPE_COLORS.textarea };
    if (tag === 'SELECT') return { kind: 'select', color: TYPE_COLORS.select };
    if (tag === 'INPUT') {
      const t = (el.type || 'text').toLowerCase();
      if (t === 'submit' || t === 'button') return { kind: 'submit', color: TYPE_COLORS.submit };
      if (t === 'checkbox') return { kind: 'checkbox', color: TYPE_COLORS.checkbox };
      if (t === 'radio') return { kind: 'radio', color: TYPE_COLORS.radio };
      return { kind: 'input', color: TYPE_COLORS.input };
    }
    if (el.getAttribute('role') === 'button' || el.onclick) return { kind: 'clickable', color: TYPE_COLORS.clickable };
    const tab = el.getAttribute('tabindex');
    if (tab !== null && tab !== '-1') return { kind: 'tabindex', color: TYPE_COLORS.tabindex };
    return null;
  }

  function describe(el) {
    const text = (el.innerText || el.value || el.placeholder || el.getAttribute('aria-label') || '').trim().slice(0, 80);
    const cls = el.className && typeof el.className === 'string' ? el.className.slice(0, 60) : '';
    const id = el.id ? `#${el.id}` : '';
    return `${el.tagName.toLowerCase()}${id}${cls ? '.' + cls.split(/\s+/).join('.') : ''}${text ? ' — ' + text : ''}`;
  }

  let counter = 0;
  const elements = [];

  function clear() {
    document.querySelectorAll('.tormcp-highlight').forEach(el => {
      el.classList.remove('tormcp-highlight');
      el.removeAttribute('data-tormcp-id');
    });
    badgesRoot.innerHTML = '';
    counter = 0;
    elements.length = 0;
  }

  function process() {
    clear();
    const sel = 'a, button, input, textarea, select, [onclick], [role="button"], [role="link"], [tabindex]';
    const nodes = document.querySelectorAll(sel);
    nodes.forEach((el) => {
      // Skip hidden
      const rect = el.getBoundingClientRect();
      const cs = window.getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return;
      if (rect.width === 0 || rect.height === 0) return;

      const info = classify(el);
      if (!info) return;

      const id = counter++;
      el.classList.add('tormcp-highlight');
      el.style.setProperty('--tormcp-color', info.color);
      el.setAttribute('data-tormcp-id', String(id));

      // Badge
      const badge = document.createElement('div');
      badge.className = 'tormcp-badge';
      badge.style.setProperty('--tormcp-color', info.color);
      badge.textContent = `${id}:${info.kind}`;
      badge.style.top = (rect.top - 4) + 'px';
      badge.style.left = (rect.left - 4) + 'px';
      badgesRoot.appendChild(badge);

      // Tooltip on hover
      el.addEventListener('mouseenter', () => {
        const tip = document.createElement('div');
        tip.className = 'tormcp-tooltip';
        tip.id = 'tormcp-tip-active';
        tip.textContent = `[${id}] ${describe(el)}`;
        tip.style.top = (rect.top + 22) + 'px';
        tip.style.left = rect.left + 'px';
        badgesRoot.appendChild(tip);
      }, { once: true, passive: true });
      el.addEventListener('mouseleave', () => {
        const t = document.getElementById('tormcp-tip-active');
        if (t) t.remove();
      }, { passive: true });

      elements.push({
        id,
        kind: info.kind,
        tag: el.tagName.toLowerCase(),
        text: (el.innerText || el.value || '').trim().slice(0, 200),
        href: el.href || null,
        type: el.type || null,
        name: el.name || null,
        placeholder: el.placeholder || null,
        ariaLabel: el.getAttribute('aria-label'),
        rect: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
      });
    });
    window.__tormcp_elements = elements;
    return elements;
  }

  // Initial pass (defer to next tick for late DOM)
  const result = process();

  // Re-process on DOM changes — but bail immediately if disabled mid-flight
  if (window.__tormcp_observer) {
    try { window.__tormcp_observer.disconnect(); } catch (e) {}
  }
  const observer = new MutationObserver(() => {
    if (window.__tormcp_disabled) return;
    clearTimeout(window.__tormcp_debounce);
    window.__tormcp_debounce = setTimeout(() => {
      if (window.__tormcp_disabled) return;
      process();
    }, 250);
  });
  observer.observe(document.documentElement, { childList: true, subtree: true, attributes: true });
  window.__tormcp_observer = observer;

  return { count: counter, elements: result };
})();
"""


def get_highlighter_js() -> str:
    """Return the JS string to inject for highlighting."""
    return HIGHLIGHTER_JS
