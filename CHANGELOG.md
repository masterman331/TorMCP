# Changelog

All notable changes to tormcp will be documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/).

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
