# Contributing

PRs welcome. A few notes:

- **Setup**: `python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt && playwright install firefox`
- **Run locally**: `python -m tormcp`
- **Code style**: standard Python, type hints everywhere, async/await for I/O.
- **No secrets in commits** — keep your real paths, env values, and tor profile out of the tree.
- **If you add a new tool** to `server.py`, also document it in `README.md` under "Tool reference" and bump `__version__` in `tormcp/__init__.py`.
