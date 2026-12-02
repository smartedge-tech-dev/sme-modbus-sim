# Development

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

`requirements-dev.txt` installs the runtime dependencies plus the test tools (pytest, httpx, pymodbus, pysunspec2, cryptography).

## Docs

The documentation site is built with MkDocs (Material, three languages). Install its tools and build it the way CI does:

```powershell
.venv\Scripts\pip install -r requirements-docs.txt
.venv\Scripts\python -m mkdocs build --strict
```

Use `mkdocs serve` for a live preview at http://127.0.0.1:8000.

## Screenshots

The README and docs screenshots are generated, not taken by hand. After a UI change, regenerate them all
(three languages, plus the animated `live.gif`) into `docs/assets/screenshots/`. Use `--lang en` for a single language.

```powershell
.venv\Scripts\pip install playwright pillow
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python scripts\screenshots.py
```

The script binds every listener and the web UI to `127.0.0.1` and runs against a temporary copy of
`configs/demo-site.yaml`, so your own configuration is never touched.
