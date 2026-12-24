"""Language-model planner for HamadAgent.

The model only picks a tool and columns. Every number still comes
from app.tools, and the reviewer checks the choice before display.
The API key is read from the environment or a local .env file and
never leaves the machine.
"""

import json
import os
import urllib.request
from pathlib import Path

TOOLS = ("group_sum", "monthly_sum", "top_groups", "numeric_summary", "compare")


def load_key() -> str | None:
    """Return the Gemini key from the environment or local .env."""
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    env_file = Path(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip() or None
    return None


def plan(question: str, columns: list[str], numeric: list[str]) -> dict | None:
    """Ask the model which tool and columns answer the question."""
    key = load_key()
    if not key:
        return None
    prompt = (
        "أنت مخطط وكيل تحليل بيانات. اختر أداة وحدة من: "
        + ", ".join(TOOLS)
        + f"\nالأعمدة: {columns}\nالأعمدة الرقمية: {numeric}\n"
        + f"السؤال: {question}\n"
        + 'رجّع JSON فقط بهذا الشكل: {"tool": "...", "value_column": "...", '
        + '"group_column": "...", "operation": "sum|average|max|min"}'
    )
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode()
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-3.6-flash:generateContent?key={key}"
    )
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read())
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        choice = json.loads(text)
    except Exception:
        return None
    if choice.get("tool") not in TOOLS:
        return None
    if choice.get("value_column") not in numeric:
        return None
    group = choice.get("group_column")
    if group is not None and group not in columns:
        return None
    return choice
