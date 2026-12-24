"""HamadAgent backend entry point.

Serves the Arabic frontend and the analysis API.
"""

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="HamadAgent", version="0.2.0")

from app.agent import answer
from app.tools import clean, profile, read_table

SUPPORTED = (".csv", ".xlsx", ".xlsm")


async def load_rows(file: UploadFile) -> list[dict]:
    """Validate and read an uploaded table, with clear Arabic errors."""
    if not file.filename.lower().endswith(SUPPORTED):
        raise HTTPException(
            status_code=400,
            detail="الملف غير مدعوم، ارفع CSV أو Excel",
        )
    try:
        rows = read_table(file.filename, await file.read())
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="ما قدرت أقرأ الملف، تأكد إنه CSV أو Excel سليم",
        )
    if not rows:
        raise HTTPException(status_code=400, detail="الملف فاضي")
    return rows


@app.get("/api/health")
def health() -> dict:
    """Simple check that the server is alive."""
    return {"status": "ok", "app": "HamadAgent"}


@app.post("/api/profile")
async def analyze_profile(file: UploadFile = File(...)) -> dict:
    """Read an uploaded table and return its shape and quality."""
    return profile(await load_rows(file))


@app.post("/api/ask")
async def ask(file: UploadFile = File(...), question: str = Form(...)) -> dict:
    """Answer an Arabic question about an uploaded table."""
    return answer(await load_rows(file), question)


@app.post("/api/clean")
async def clean_file(file: UploadFile = File(...)) -> dict:
    """Clean an uploaded table and report what changed."""
    return clean(await load_rows(file))


@app.get("/")
def home() -> FileResponse:
    """Serve the Arabic frontend."""
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
