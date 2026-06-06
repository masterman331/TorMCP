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
    textbox: '#f97316',
    select: '#a855f7',
    checkbox: '#06b6d4',
    radio: '#06b6d4',
    switch: '#06b6d4',
    clickable: '#ec4899',
    tabindex: '#8b5cf6',
    dialog: '#a855f7',
    alertdialog: '#ef4444',
    listbox: '#06b6d4',
    combobox: '#f97316',
    option: '#06b6d4',
    slider: '#10b981',
    spinbutton: '#f59e0b',
    gridcell: '#8b5cf6',
    row: '#8b5cf6',
    treeitem: '#8b5cf6',
    summary: '#10b981',
    draggable: '#facc15',
    scrollable: '#64748b',
    media: '#f472b6',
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

  function isContentEditable(el) {
    if (!el) return false;
    if (el.isContentEditable) return true;
    const v = el.getAttribute('contenteditable');
    return v === '' || v === 'true' || v === 'plaintext-only';
  }

  function isDraggable(el) {
    return el.getAttribute('draggable') === 'true';
  }

  function isInert(el) {
    // disabled for form fields, aria-disabled, or inert
    if (el.disabled) return true;
    if (el.getAttribute('aria-disabled') === 'true') return true;
    if (el.inert) return true;
    return false;
  }

  function isHiddenFromAT(el) {
    // aria-hidden or ancestor-hidden. Cheap check on self + ancestors.
    if (el.getAttribute('aria-hidden') === 'true') return true;
    let p = el.parentElement;
    while (p) {
      if (p.getAttribute && p.getAttribute('aria-hidden') === 'true') return true;
      p = p.parentElement;
    }
    return false;
  }

  function isScrollable(el) {
    if (el === document.body || el === document.documentElement) return false;
    const cs = window.getComputedStyle(el);
    const oy = cs.overflowY, ox = cs.overflowX;
    if (!/(auto|scroll|overlay)/.test(oy) && !/(auto|scroll|overlay)/.test(ox)) return false;
    return (el.scrollHeight > el.clientHeight + 1) || (el.scrollWidth > el.clientWidth + 1);
  }

  function hasPointerCursor(el) {
    try {
      return window.getComputedStyle(el).cursor === 'pointer';
    } catch (e) {
      return false;
    }
  }

  function classify(el) {
    const tag = el.tagName;
    if (tag === 'A') return { kind: 'link', color: TYPE_COLORS.link };
    if (tag === 'BUTTON') return { kind: 'button', color: TYPE_COLORS.button };
    if (tag === 'TEXTAREA') return { kind: 'textarea', color: TYPE_COLORS.textarea };
    if (isContentEditable(el)) return { kind: 'textbox', color: TYPE_COLORS.textbox };
    if (tag === 'SELECT') return { kind: 'select', color: TYPE_COLORS.select };
    if (tag === 'SUMMARY') return { kind: 'summary', color: TYPE_COLORS.summary };
    if (tag === 'DIALOG') return { kind: 'dialog', color: TYPE_COLORS.dialog };
    if (tag === 'INPUT') {
      const t = (el.type || 'text').toLowerCase();
      if (t === 'submit' || t === 'button') return { kind: 'submit', color: TYPE_COLORS.submit };
      if (t === 'checkbox') return { kind: 'checkbox', color: TYPE_COLORS.checkbox };
      if (t === 'radio') return { kind: 'radio', color: TYPE_COLORS.radio };
      if (t === 'file') return null;
      if (t === 'range') return { kind: 'slider', color: TYPE_COLORS.slider };
      return { kind: 'input', color: TYPE_COLORS.input };
    }
    // ARIA role-based classification
    const role = el.getAttribute('role');
    if (role) {
      switch (role) {
        case 'button': return { kind: 'clickable', color: TYPE_COLORS.clickable };
        case 'link': return { kind: 'link', color: TYPE_COLORS.link };
        case 'textbox':
        case 'searchbox': return { kind: 'textbox', color: TYPE_COLORS.textbox };
        case 'checkbox': return { kind: 'checkbox', color: TYPE_COLORS.checkbox };
        case 'radio': return { kind: 'radio', color: TYPE_COLORS.radio };
        case 'switch': return { kind: 'switch', color: TYPE_COLORS.switch };
        case 'menuitem':
        case 'tab':
        case 'option': return { kind: role, color: TYPE_COLORS.option };
        case 'dialog': return { kind: 'dialog', color: TYPE_COLORS.dialog };
        case 'alertdialog': return { kind: 'alertdialog', color: TYPE_COLORS.alertdialog };
        case 'listbox': return { kind: 'listbox', color: TYPE_COLORS.listbox };
        case 'combobox': return { kind: 'combobox', color: TYPE_COLORS.combobox };
        case 'slider': return { kind: 'slider', color: TYPE_COLORS.slider };
        case 'spinbutton': return { kind: 'spinbutton', color: TYPE_COLORS.spinbutton };
        case 'gridcell':
        case 'row':
        case 'treeitem': return { kind: role, color: TYPE_COLORS[role] || TYPE_COLORS.clickable };
        case 'img': return null; // decorative aria-img, not interactive
      }
    }
    if (isDraggable(el)) return { kind: 'draggable', color: TYPE_COLORS.draggable };
    if (el.onclick) return { kind: 'clickable', color: TYPE_COLORS.clickable };
    // Common test/interaction data-attrs that almost always signal clickable widgets
    if (el.getAttribute('data-action') || el.getAttribute('data-toggle') ||
        el.getAttribute('data-bs-toggle') || el.getAttribute('data-testid')) {
      return { kind: 'clickable', color: TYPE_COLORS.clickable };
    }
    // cursor: pointer is a strong signal of clickability for divs/span-as-button
    if (hasPointerCursor(el)) return { kind: 'clickable', color: TYPE_COLORS.clickable };
    const tab = el.getAttribute('tabindex');
    if (tab !== null && tab !== '-1') return { kind: 'tabindex', color: TYPE_COLORS.tabindex };
    return null;
  }

  function describe(el) {
    // Pull a useful human label from whatever's available: visible text,
    // value, placeholder, aria-label, aria-placeholder, data-placeholder,
    // title, or (for contenteditable) the textContent.
    const ce = isContentEditable(el);
    const textRaw = ce
      ? (el.innerText || el.textContent || '')
      : (el.innerText || el.value || '');
    const placeholder =
      el.placeholder ||
      el.getAttribute('aria-label') ||
      el.getAttribute('aria-placeholder') ||
      el.getAttribute('data-placeholder') ||
      el.getAttribute('title') ||
      '';
    const text = (textRaw || placeholder || '').trim().slice(0, 80);
    const cls = el.className && typeof el.className === 'string' ? el.className.slice(0, 60) : '';
    const id = el.id ? `#${el.id}` : '';
    const disabled = isInert(el) ? ' [disabled]' : '';
    return `${el.tagName.toLowerCase()}${id}${cls ? '.' + cls.split(/\s+/).join('.') : ''}${text ? ' — ' + text : ''}${disabled}`;
  }

  function ariaState(el) {
    // Pull the small set of ARIA state attrs that matter for "can I click this
    // / what does it do".
    const out = {};
    for (const k of [
      'aria-expanded', 'aria-pressed', 'aria-selected', 'aria-checked',
      'aria-current', 'aria-disabled', 'aria-haspopup', 'aria-controls',
      'aria-label',
    ]) {
      const v = el.getAttribute(k);
      if (v !== null && v !== '') out[k] = v;
    }
    return Object.keys(out).length ? out : undefined;
  }

  function formAttrs(el) {
    if (el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA' && el.tagName !== 'SELECT') return undefined;
    const out = {};
    for (const k of ['required', 'disabled', 'readonly', 'placeholder', 'autocomplete', 'min', 'max', 'step', 'pattern', 'minlength', 'maxlength', 'name', 'value']) {
      if (el.hasAttribute(k) || (k === 'disabled' && el.disabled) || (k === 'readonly' && el.readOnly) || (k === 'value' && el.value)) {
        let v = el.getAttribute(k);
        if (k === 'disabled' && el.disabled) v = 'true';
        if (k === 'readonly' && el.readOnly) v = 'true';
        if (k === 'value') v = el.value;
        if (k === 'required' && el.required) v = '';
        if (v !== null && v !== undefined) out[k] = v;
      }
    }
    return Object.keys(out).length ? out : undefined;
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
    // Broad selector: classic form widgets + anything that's clickable or focusable,
    // INCLUDING contenteditable (which is what modern chat UIs use). Also
    // include ARIA roles for widgets the spec describes as interactive.
    const sel = [
      'a',
      'button',
      'input',
      'textarea',
      'select',
      'summary',
      'dialog',
      '[contenteditable]:not([contenteditable="false"])',
      '[onclick]', '[onmousedown]', '[onmouseup]', '[onkeydown]', '[onkeyup]',
      '[role="button"]', '[role="link"]',
      '[role="textbox"]', '[role="searchbox"]',
      '[role="checkbox"]', '[role="radio"]', '[role="switch"]',
      '[role="menuitem"]', '[role="tab"]', '[role="option"]',
      '[role="dialog"]', '[role="alertdialog"]',
      '[role="listbox"]', '[role="combobox"]',
      '[role="slider"]', '[role="spinbutton"]',
      '[role="gridcell"]', '[role="row"]', '[role="columnheader"]', '[role="rowheader"]',
      '[role="treeitem"]',
      '[draggable="true"]',
      'video[controls]', 'audio[controls]',
      'canvas[tabindex]',
      '[tabindex]:not([tabindex="-1"])',
    ].join(', ');
    const nodes = document.querySelectorAll(sel);
    nodes.forEach((el) => {
      // Hidden checks
      const rect = el.getBoundingClientRect();
      const cs = window.getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return;
      if (isHiddenFromAT(el)) return; // aria-hidden ancestors are decorative
      const ce = isContentEditable(el);
      if (!ce && (rect.width === 0 || rect.height === 0)) return;
      // Native dialogs only get badged when open (otherwise they're invisible)
      if (el.tagName === 'DIALOG' && !el.open) return;

      const info = classify(el);
      if (!info) return;

      const id = counter++;
      el.classList.add('tormcp-highlight');
      el.style.setProperty('--tormcp-color', info.color);
      el.setAttribute('data-tormcp-id', String(id));

      // Badge — anchored to a sane position. If rect is 0 (empty contenteditable),
      // use the offsetParent or first parent with a rect, otherwise the body.
      let badgeTop = rect.top;
      let badgeLeft = rect.left;
      if (rect.width === 0 || rect.height === 0) {
        const anchor = el.offsetParent || el.parentElement;
        if (anchor) {
          const ar = anchor.getBoundingClientRect();
          badgeTop = ar.top;
          badgeLeft = ar.left;
        }
      }
      const badge = document.createElement('div');
      badge.className = 'tormcp-badge';
      badge.style.setProperty('--tormcp-color', info.color);
      badge.textContent = `${id}:${info.kind}`;
      badge.style.top = (badgeTop - 4) + 'px';
      badge.style.left = (badgeLeft - 4) + 'px';
      badgesRoot.appendChild(badge);

      // Tooltip on hover
      el.addEventListener('mouseenter', () => {
        const tip = document.createElement('div');
        tip.className = 'tormcp-tooltip';
        tip.id = 'tormcp-tip-active';
        tip.textContent = `[${id}] ${describe(el)}`;
        tip.style.top = (badgeTop + 22) + 'px';
        tip.style.left = badgeLeft + 'px';
        badgesRoot.appendChild(tip);
      }, { once: true, passive: true });
      el.addEventListener('mouseleave', () => {
        const t = document.getElementById('tormcp-tip-active');
        if (t) t.remove();
      }, { passive: true });

      const textRaw = ce ? (el.innerText || el.textContent || '') : (el.innerText || el.value || '');
      const placeholder =
        el.placeholder ||
        el.getAttribute('aria-label') ||
        el.getAttribute('aria-placeholder') ||
        el.getAttribute('data-placeholder') ||
        el.getAttribute('title') ||
        '';
      const elObj = {
        id,
        kind: info.kind,
        tag: el.tagName.toLowerCase(),
        text: (textRaw || '').trim().slice(0, 200),
        href: el.href || null,
        type: el.type || null,
        name: el.name || null,
        placeholder: placeholder || null,
        ariaLabel: el.getAttribute('aria-label'),
        rect: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
        contenteditable: ce,
        disabled: isInert(el) || undefined,
        ariaState: ariaState(el),
        formAttrs: formAttrs(el),
        testid: el.getAttribute('data-testid') || undefined,
        action: el.getAttribute('data-action') || undefined,
      };
      // Clean undefined keys
      Object.keys(elObj).forEach(k => elObj[k] === undefined && delete elObj[k]);
      elements.push(elObj);
    });

    // Second pass: scrollable regions. These aren't usually clickable, but the
    // agent needs to know they exist (chat sidebars, code editors, etc.).
    const scrollables = document.querySelectorAll('*');
    let scrollableCount = 0;
    scrollables.forEach((el) => {
      if (scrollableCount >= 30) return; // cap, don't go nuts
      if (!isScrollable(el)) return;
      const r = el.getBoundingClientRect();
      if (r.width < 50 || r.height < 50) return; // ignore tiny scrollable bits
      if (isHiddenFromAT(el)) return;
      const cs = window.getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      const id = counter++;
      el.classList.add('tormcp-highlight');
      el.style.setProperty('--tormcp-color', TYPE_COLORS.scrollable);
      el.setAttribute('data-tormcp-id', String(id));
      const badge = document.createElement('div');
      badge.className = 'tormcp-badge';
      badge.style.setProperty('--tormcp-color', TYPE_COLORS.scrollable);
      badge.textContent = `${id}:scrollable`;
      badge.style.top = (r.top - 4) + 'px';
      badge.style.left = (r.left - 4) + 'px';
      badgesRoot.appendChild(badge);
      elements.push({
        id,
        kind: 'scrollable',
        tag: el.tagName.toLowerCase(),
        text: `scrollable ${el.scrollHeight - el.clientHeight}px v, ${el.scrollWidth - el.clientWidth}px h`.slice(0, 200),
        rect: { x: r.x, y: r.y, w: r.width, h: r.height },
        scroll: {
          v: el.scrollHeight - el.clientHeight,
          h: el.scrollWidth - el.clientWidth,
          atTop: el.scrollTop <= 0,
          atBottom: el.scrollTop + el.clientHeight >= el.scrollHeight,
        },
      });
      scrollableCount++;
    });

    // Third pass: page state. Read once, surface in __tormcp_page.
    const iframes = Array.from(document.querySelectorAll('iframe'));
    const dialogs = Array.from(document.querySelectorAll('dialog[open]'));
    // Cookie banner heuristic: small overlay at top/bottom with a button labeled accept/agree
    let cookieBanner = false;
    const cookieKeywords = /(accept all|accept|agree|got it|i agree|allow all|ok)/i;
    for (const b of document.querySelectorAll('button')) {
      const t = (b.innerText || '').trim();
      if (t && cookieKeywords.test(t) && t.length < 40) {
        const r = b.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) { cookieBanner = true; break; }
      }
    }
    window.__tormcp_page = {
      readyState: document.readyState,
      scrollX: window.scrollX,
      scrollY: window.scrollY,
      viewportW: window.innerWidth,
      viewportH: window.innerHeight,
      docW: document.documentElement.scrollWidth,
      docH: document.documentElement.scrollHeight,
      iframeCount: iframes.length,
      iframes: iframes.map(f => ({src: f.src || null, title: f.title || null, name: f.name || null})),
      openDialogs: dialogs.length,
      cookieBanner,
    };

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
