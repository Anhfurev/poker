from __future__ import annotations

from pathlib import Path


def load_project_env(project_root: Path | None = None) -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return

    root = project_root or Path(__file__).resolve().parent
    # Prefer values from project .env so updating GEMINI_API_KEY there takes effect
    # even when an old key is still exported in the shell profile.
    load_dotenv(root / ".env", override=True)
