import os
import sys
from pathlib import Path

for k in ("TELEGRAM_TOKEN", "OPENROUTER_API_KEY", "SPREADSHEET_ID"):
    os.environ.setdefault(k, "x")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
