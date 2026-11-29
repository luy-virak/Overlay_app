"""Settings loaded from .env in the project root."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# minimal | low | medium | high  (empty = model default). Lower = faster replies.
THINKING = os.getenv("GEMINI_THINKING", "").strip().lower()
SYSTEM_PROMPT = os.getenv(
    "GEMINI_SYSTEM_PROMPT",
    "You are a concise, helpful assistant shown in a small overlay window. "
    "Prefer short answers and use Markdown when it helps.",
)

GLASS_MODE = os.getenv("GLASS_MODE", "none").lower()
OUTLINE = float(os.getenv("GLASS_OUTLINE", "0.6"))
TINT = max(int(os.getenv("GLASS_TINT", "0x02201A18"), 16), 0x02000000)

AUTO_SECONDS = max(int(os.getenv("GLASS_AUTO_SECONDS", "12")), 5)
AUTO_PROMPT = os.getenv(
    "GLASS_AUTO_PROMPT",
    "This is the screenshot of my screen. Answer the question or solve the code problem if it's a code. Prefer short answers and use Markdown when it helps.",
)

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
