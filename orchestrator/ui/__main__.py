"""Allow: python -m ui --port 4174"""

from ui.cli import run_ui

if __name__ == "__main__":
    raise SystemExit(run_ui())
