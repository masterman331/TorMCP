# tormcp 🧅

A Tor-native browser MCP server for AI agents. Opens **real** Tor Browser (visible, not headless), injects a live element highlighter (numbered, color-coded badges over every clickable thing), and exposes a full set of browser-automation tools via MCP.

You watch the browser; the agent drives it.

## Features

- **Tor Browser, visible** — `headless=False`. A real Tor window opens, you can see exactly what the agent is doing.
- **15s default timeout** on every action and navigation. If a page hangs, the tool returns `ERROR: it is taking too long` so the agent can recover.
- **Live element highlighter** — JS injected on every page that overlays numbered, color-coded badges on every interactable element (links, buttons, inputs, selects, clickables, etc.). Hover for a tooltip. Auto-updates on DOM changes.
- **Full browser toolset** — navigate, click, type, scroll, screenshot, hover, select, check/uncheck, download, upload, tabs, keyboard, raw `evaluate(js)`, wait-for, etc.
- **Auto-snapshot** — every navigation and click returns a structured page snapshot (URL, title, visible text, element map with IDs) so the agent always knows what's on screen.

## Element badge colors

| Kind         | Color      |
|--------------|------------|
| link         | blue       |
| button/submit| green      |
| input        | amber      |
| textarea     | orange     |
| select       | purple     |
| checkbox/radio | cyan     |
| clickable    | pink       |
| tabindex     | violet     |

## Install

Requires **Python 3.10+** and **Tor Browser** (download from https://www.torproject.org/).

```powershell
# from inside the cloned tormcp directory
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
playwright install firefox
```

Tor Browser itself doesn't need Playwright's firefox — Playwright is just used to drive it. If you'd rather skip the playwright firefox download, set `PLAYWRIGHT_BROWSERS_PATH=0` and just rely on the `executable_path` we pass to your installed Tor Browser.

## Run

```powershell
python -m tormcp
```

It speaks MCP over stdio. Configure opencode (or any MCP host) to use it.

## opencode.json

Add this to your opencode config (typically `~/.config/opencode/opencode.json`). Replace `<PATH_TO_TORMCP>` with the absolute path where you cloned tormcp:

```json
{
  "mcp": {
    "tormcp": {
      "command": "<PATH_TO_TORMCP>\\.venv\\Scripts\\python.exe",
      "args": ["-m", "tormcp"],
      "cwd": "<PATH_TO_TORMCP>"
    }
  }
}
```

Or use the bundled launcher (also requires `<PATH_TO_TORMCP>` to be replaced):

```json
{
  "mcp": {
    "tormcp": {
      "type": "local",
      "command": ["<PATH_TO_TORMCP>\\run.bat"],
      "enabled": true
    }
  }
}
```

## Tool reference

### Lifecycle
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `open_browser`    | Launch Tor Browser. Call once at the start of a session.         |
| `close_browser`   | Close Tor Browser.                                               |

### Navigation
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `navigate(url)`   | Go to a URL. Returns a full snapshot. 15s timeout.               |
| `reload` / `reload_bypass_cache` | Reload (the latter ignores the HTTP cache).     |
| `go_back` / `go_forward` | History navigation.                                       |
| `search(query, engine="duckduckgo")` | Shortcut: navigates to a search engine's results page. Engines: duckduckgo, google, bing, brave, startpage, kagi, mojeek, yandex, ecosia. |
| `open_in_new_tab(id)` | Open a link in a new tab (Ctrl+click).                        |
| `scroll(direction, amount)` | Scroll the page (up/down/left/right).                    |
| `scroll_to(percent)` | Scroll to N% of page height.                                   |
| `scroll_to_top` / `scroll_to_bottom` | Jump to top/bottom.                               |
| `scroll_to_element(id)` | Scroll element into view.                                      |

### Observation
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `snapshot`        | Re-snapshot current page (element map + text).                   |
| `screenshot(path?)` | Full-page screenshot to `./screenshots/`.                     |
| `screenshot_element(id, path?)` | Screenshot of a single element.                      |
| `screenshot_clean(path?)` | Take a clean shot with the highlighter stripped (alias for screenshot after set_highlight(false)). |
| `get_url`         | Current URL + title.                                             |
| `get_metadata`    | Page title, description, OG, Twitter, canonical, favicon.        |
| `extract_links(text_filter?)` | All links, optionally filtered by text/href substring. |
| `extract_images`  | All images with src/alt/dimensions.                              |
| `extract_headings`| h1-h6 outline.                                                   |
| `find_text(text)` | Find tormcp-id'd elements whose text matches.                    |
| `find_links_with(text)` | Find links whose text or href contains a substring.         |

### Interaction
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `click(id, button="left")` | Click element by ID. Waits for navigation.              |
| `type_text(id, text, press_enter?, clear_first?)` | Type into an input/textarea.       |
| `press_key(key)`  | Press a key combo: `Enter`, `Control+a`, etc.                    |
| `hover(id)`       | Hover an element.                                                |
| `select_option(id, value\|label)` | Select dropdown option.                              |
| `check(id, checked?)` | Check/uncheck a checkbox/radio.                                  |
| `dismiss_cookie_banner` | Try to click Accept on a GDPR/cookie banner.                |

### Element inspection (for design viewing)
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `get_element_text(id)` | Cleaned text content of an element.                          |
| `get_element_html(id)` | Inner HTML of an element (truncated to 50k chars).            |
| `get_element_attrs(id)` | All attributes + tag/id/class of an element.                |
| `get_computed_style(id, property?)` | Computed CSS — single property or curated set.       |

### Files
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `download(id, save_path?)` | Click a download link and save.                              |
| `upload(id, file_paths)` | Upload files via a file input.                                   |

### Tabs
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `new_tab(url?)`   | Open a new tab.                                                  |
| `list_tabs`       | List all tabs.                                                   |
| `switch_tab(idx)` | Switch active tab.                                               |
| `close_tab(idx?)` | Close a tab (current if no idx).                                 |

### Viewport & rendering
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `set_viewport(width, height)` | Resize the browser viewport.                              |
| `set_highlight(enabled)` | Toggle the live element highlighter on/off.                  |

### Raw & waits
| Tool              | What it does                                                     |
|-------------------|------------------------------------------------------------------|
| `evaluate(js)`    | Run raw JS in the page.                                          |
| `wait_for(text\|selector)` | Wait for text/selector to appear.                          |
| `wait_for_element(id, timeout_ms?)` | Wait for a tormcp-id to appear.                       |
| `rehighlight`     | Force a re-pass of the highlighter.                              |

## Safety notes

- Tor Browser is launched with the **bundled** profile so its own Tor daemon runs and routes traffic. Don't point it at a custom profile.
- `.onion` sites will only resolve if Tor has finished bootstrapping. On first run it can take 30s+.
- Some sites detect automation (e.g. Cloudflare). Tor Browser's anti-fingerprinting helps, but it's not perfect.

## Custom paths

```powershell
$env:TORMCP_TOR_BROWSER_PATH = "D:\custom\path\firefox.exe"
$env:TORMCP_TOR_PROFILE_DIR  = "D:\custom\profile"
$env:TORMCP_PAGE_TIMEOUT     = "20000"   # ms
$env:TORMCP_HEADLESS         = "false"
```

## License

MIT, do whatever.
