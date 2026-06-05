# Changelog

All notable changes to tormcp will be documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-06-05

### Changed
- Switched to running `tor.exe` as a separate background daemon, with
  Playwright's Firefox launched with a SOCKS5 proxy pointing at it. The
  previous direct-launch of Tor Browser's `firefox.exe` failed because
  Tor Browser does a launcher-presence preflight check and exits cleanly.
- `click` now uses `expect_navigation` so we wait for the new page to be
  ready before re-applying the highlighter.
- `get_visible_text` now skips non-element nodes before calling
  `getComputedStyle` (was crashing on ShadowRoot children).

### Added
- Content extraction: `extract_links`, `extract_images`, `extract_headings`,
  `get_metadata`, `find_text`, `find_links_with`.
- Element inspection: `get_element_text`, `get_element_html`,
  `get_element_attrs`, `get_computed_style`.
- Screenshots: `screenshot_element`.
- Viewport & scroll: `set_viewport`, `scroll_to`, `scroll_to_top`,
  `scroll_to_bottom`.
- Convenience: `set_highlight` toggle, `dismiss_cookie_banner`,
  `open_in_new_tab`, `wait_for_element`, `reload_bypass_cache`.
- Search shortcut: `search(query, engine)` for duckduckgo, google, bing,
  brave, startpage, kagi, mojeek, yandex, ecosia.

## [0.1.0] - 2026-06-05

### Added
- Initial release.
- Tor Browser launcher with auto-detect on Windows / macOS / Linux.
- Visible (non-headless) browser session, 15s default timeouts.
- Live element highlighter: numbered, color-coded badges injected on every
  page, with auto-refresh on DOM mutations.
- MCP tools: `open_browser`, `close_browser`, `navigate`, `reload`, `go_back`,
  `go_forward`, `snapshot`, `screenshot`, `get_url`, `click`, `type_text`,
  `press_key`, `hover`, `scroll`, `scroll_to_element`, `select_option`,
  `check`, `download`, `upload`, `new_tab`, `list_tabs`, `switch_tab`,
  `close_tab`, `evaluate`, `wait_for`, `rehighlight`.
- Page snapshot system: url + title + visible text + element map with stable
  IDs.
- Configurable via env vars (`TORMCP_TOR_BROWSER_PATH`,
  `TORMCP_TOR_PROFILE_DIR`, `TORMCP_PAGE_TIMEOUT`, `TORMCP_HEADLESS`).
