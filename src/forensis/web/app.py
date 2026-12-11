"""API FastAPI + dashboard web de Forensis."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..orchestrator import analyze, detect_kind
from ..connectors import load_table
from ..evidence.report import write_report

app = FastAPI(title="Forensis", version="0.1.0")
STATIC_DIR = Path(__file__).parent / "static"
REPORTS_DIR = Path("reports")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/api/analyze")
async def analyze_upload(file: UploadFile = File(...), tipo: str = Form("auto")) -> JSONResponse:
    payload = await file.read()
    suffix = Path(file.filename or "upload.csv").suffix.lower() or ".csv"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(payload)
        tmp_path = Path(tmp.name)
    try:
        df = load_table(str(tmp_path))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el archivo: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    kind = None if tipo == "auto" else tipo
    case = analyze(df, source_description=file.filename or "subida", input_bytes=payload, kind=kind)
    paths = write_report(case, REPORTS_DIR)
    return JSONResponse(content={
        **case.to_dict(),
        "report_url": f"/reports/{paths['html'].name}",
        "report_url_en": f"/reports/{paths['html_en'].name}",
    })


@app.post("/api/analyze-url")
def analyze_url(source: str = Form(...), tipo: str = Form("auto")) -> JSONResponse:
    try:
        df = load_table(source)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    kind = None if tipo == "auto" else tipo
    case = analyze(df, source_description=source, kind=kind)
    paths = write_report(case, REPORTS_DIR)
    return JSONResponse(content={
        **case.to_dict(),
        "report_url": f"/reports/{paths['html'].name}",
        "report_url_en": f"/reports/{paths['html_en'].name}",
    })


app.mount("/reports", StaticFiles(directory=str(REPORTS_DIR), check_dir=False), name="reports")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")