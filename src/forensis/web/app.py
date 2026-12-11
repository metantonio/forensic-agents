"""API FastAPI + dashboard web de Forensis."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..agents.utils import CANONICAL_COLUMNS, suggest_column_mapping
from ..connectors import load_table
from ..evidence.report import write_report
from ..llm import (DEFAULT_BASE_URLS, DEFAULT_MODELS, LLMConfig,
                   explain_section_llm, suggest_column_mapping_llm,
                   test_llm_connection)
from ..models import _sanitize_json
from ..orchestrator import analyze, detect_kind, list_agents

app = FastAPI(title="Forensis", version="0.1.0")
STATIC_DIR = Path(__file__).parent / "static"
REPORTS_DIR = Path("reports")
_LAST_LLM_CONFIG: dict[str, Any] = {}


def _remember_llm(llm_dict: dict[str, Any] | None) -> dict[str, Any]:
    """Recuerda la última configuración LLM usada en la UI para que los informes la hereden."""
    if isinstance(llm_dict, dict):
        for k in ("provider", "base_url", "model", "api_key", "timeout"):
            v = llm_dict.get(k)
            if v not in (None, ""):
                _LAST_LLM_CONFIG[k] = v
    merged = dict(_LAST_LLM_CONFIG)
    if isinstance(llm_dict, dict):
        for k, v in llm_dict.items():
            if v not in (None, ""):
                merged[k] = v
    return merged


def _parse_json_field(raw: str | None, expected_type: type) -> Any:
    if not raw or not raw.strip():
        return None
    try:
        val = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"JSON inválido: {exc}") from exc
    if not isinstance(val, expected_type):
        raise HTTPException(status_code=400, detail=f"Se esperaba {expected_type.__name__}")
    return val


async def _load_uploaded_file(file: UploadFile) -> tuple[Any, bytes]:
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
    return df, payload


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/agents")
def get_agents() -> JSONResponse:
    cfg = LLMConfig.from_dict()
    return JSONResponse(content={
        "agents": list_agents(),
        "canonical_columns": {
            k: {
                "kinds": v["kinds"],
                "label_es": v["label_es"],
                "label_en": v["label_en"],
            }
            for k, v in CANONICAL_COLUMNS.items()
        },
        "llm_defaults": {
            "provider": cfg.provider,
            "base_url": cfg.base_url,
            "model": cfg.model,
            "has_env_key": bool(cfg.api_key),
            "providers": {
                p: {"base_url": DEFAULT_BASE_URLS[p], "model": DEFAULT_MODELS[p]}
                for p in DEFAULT_MODELS
            },
        },
    })


@app.post("/api/inspect")
async def inspect_source(
    file: UploadFile | None = File(None),
    source: str | None = Form(None),
) -> JSONResponse:
    if file is not None and file.filename:
        df, _ = await _load_uploaded_file(file)
    elif source and source.strip():
        try:
            df = load_table(source.strip())
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        raise HTTPException(status_code=400, detail="Proporciona un archivo o una URI.")

    sample_rows = json.loads(df.head(5).to_json(orient="records", date_format="iso", default_handler=str))
    return JSONResponse(content=_sanitize_json({
        "columns": [str(c) for c in df.columns],
        "row_count": int(len(df)),
        "detected_kind": detect_kind(df),
        "suggested_mapping": suggest_column_mapping(df),
        "sample_rows": sample_rows,
    }))


@app.post("/api/llm/test")
def llm_test(payload: dict[str, Any] = Body(...)) -> JSONResponse:
    try:
        cfg = LLMConfig.from_dict(_remember_llm(payload.get("llm")))
        res = test_llm_connection(cfg)
        _remember_llm({"provider": res.get("provider"), "model": res.get("model")})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error conectando al LLM: {exc}") from exc
    return JSONResponse(content=_sanitize_json(res))


@app.post("/api/llm/explain-section")
def llm_explain_section(payload: dict[str, Any] = Body(...)) -> JSONResponse:
    section_id = str(payload.get("section_id") or "section")
    section_title = str(payload.get("section_title") or section_id)
    section_payload = payload.get("section_payload") or {}
    lang = str(payload.get("lang") or "es")
    try:
        merged = _remember_llm(payload.get("llm"))
        merged["lang"] = lang
        cfg = LLMConfig.from_dict(merged)
        res = explain_section_llm(section_id, section_title, section_payload, lang, cfg)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error LLM: {exc}") from exc
    return JSONResponse(content=_sanitize_json(res))


@app.post("/api/llm/map-columns")
def llm_map_columns(payload: dict[str, Any] = Body(...)) -> JSONResponse:
    columns = payload.get("columns") or []
    sample_rows = payload.get("sample_rows") or []
    if not columns:
        raise HTTPException(status_code=400, detail="Faltan columnas para mapear.")
    try:
        cfg = LLMConfig.from_dict(_remember_llm(payload.get("llm")))
        res = suggest_column_mapping_llm(columns, sample_rows, cfg)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error LLM: {exc}") from exc
    return JSONResponse(content=_sanitize_json(res))


@app.post("/api/analyze")
async def analyze_upload(
    file: UploadFile = File(...),
    tipo: str = Form("auto"),
    enabled_agents: str | None = Form(None),
    context_json: str | None = Form(None),
    column_mapping: str | None = Form(None),
) -> JSONResponse:
    df, payload = await _load_uploaded_file(file)
    kind = None if tipo == "auto" else tipo
    agents_list = _parse_json_field(enabled_agents, list)
    context = _parse_json_field(context_json, dict)
    if isinstance(context, dict) and isinstance(context.get("llm"), dict):
        _remember_llm(context["llm"])
    mapping = _parse_json_field(column_mapping, dict)

    case = analyze(
        df,
        source_description=file.filename or "subida",
        input_bytes=payload,
        kind=kind,
        context=context,
        enabled_agents=agents_list,
        column_mapping=mapping,
    )
    paths = write_report(case, REPORTS_DIR)
    return JSONResponse(content={
        **case.to_dict(),
        "report_url": f"/reports/{paths['html'].name}",
        "report_url_en": f"/reports/{paths['html_en'].name}",
    })


@app.post("/api/analyze-url")
def analyze_url(
    source: str = Form(...),
    tipo: str = Form("auto"),
    enabled_agents: str | None = Form(None),
    context_json: str | None = Form(None),
    column_mapping: str | None = Form(None),
) -> JSONResponse:
    try:
        df = load_table(source)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    kind = None if tipo == "auto" else tipo
    agents_list = _parse_json_field(enabled_agents, list)
    context = _parse_json_field(context_json, dict)
    if isinstance(context, dict) and isinstance(context.get("llm"), dict):
        _remember_llm(context["llm"])
    mapping = _parse_json_field(column_mapping, dict)

    case = analyze(
        df,
        source_description=source,
        kind=kind,
        context=context,
        enabled_agents=agents_list,
        column_mapping=mapping,
    )
    paths = write_report(case, REPORTS_DIR)
    return JSONResponse(content={
        **case.to_dict(),
        "report_url": f"/reports/{paths['html'].name}",
        "report_url_en": f"/reports/{paths['html_en'].name}",
    })


app.mount("/reports", StaticFiles(directory=str(REPORTS_DIR), check_dir=False), name="reports")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
