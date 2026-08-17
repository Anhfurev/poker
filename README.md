# Minimal Poker Vision UI

This trimmed project keeps only the HTML-checking vision and the local web UI.

Quick start:

1. Install dependencies:

```bash
python -m pip install -r requirements.txt
python -m playwright install --with-deps
```

2. Start the dashboard server (the runner will also start it automatically):

```bash
python vision_runner.py --html path/to/local.html
```

3. Open the UI at `http://127.0.0.1:8765/` and `status.json` will show parsed table state.

Notes:

- The parser is DOM-only and uses CSS selectors defined in `config.json` under `dom_selectors`.
- Legacy AI and engine code have been removed to keep the repo minimal.

# poker
