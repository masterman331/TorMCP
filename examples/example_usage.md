# Example agent loop using tormcp

You have access to the `tormcp` MCP server. Workflow:

1. Call `open_browser` once at the start.
2. Use `navigate(url)` to visit a page. The result contains a snapshot with a list of `elements`, each having an `id` and a `kind` (link/button/input/select/...).
3. To interact, call `click(id)`, `type_text(id, "...", press_enter=true)`, etc., using those IDs.
4. After any interaction that may change the page (click, navigate), the tool auto-returns a new snapshot. You can also call `snapshot` to refresh the element map at any time.
5. Hard limit: 15s per action. If you get `ERROR: it is taking too long`, give up on that page, try a different URL, or call `close_browser` and `open_browser` to reset.
6. For downloads, call `download(element_id)` and check the returned `saved_to` path.
7. For screenshots, call `screenshot(path=...)` — saves a PNG.

The user is watching the Tor Browser window. They'll see everything you do.
