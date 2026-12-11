"""Orquestador: enruta datasets a los agentes adecuados y consolida el expediente."""
from __future__ import annotations

import platform
import sys
from pathlib import Path

import pandas as pd

from . import __version__
from .agents.review_bots import BotTimingAgent
from .agents.stylometry import StylometryAgent
from .agents.seasonality import SeasonalityAgent
from .agents.vote_anomalies import VoteAnomalyAgent
from .agents.accounting import (RepetitivePatternAgent, LedgerBalanceAgent,
                                SuspiciousHoursAgent)
from .evidence.combiner import combine
from .models import CaseFile, ChainOfCustody

REVIEW_AGENTS = [BotTimingAgent(), StylometryAgent(), SeasonalityAgent(), VoteAnomalyAgent()]
ACCOUNTING_AGENTS = [SuspiciousHoursAgent(), RepetitivePatternAgent(), LedgerBalanceAgent()]


def detect_kind(df: pd.DataFrame) -> str:
    cols = {str(c).lower() for c in df.columns}
    review_markers = {"text", "comentario", "comment", "review", "rating", "voto", "stars", "estrellas"}
    acct_markers = {"debit", "debe", "debito", "credit", "haber", "credito", "amount", "importe",
                    "vendor", "proveedor", "ledger_account", "cuenta"}
    score_r = len(cols & review_markers)
    score_a = len(cols & acct_markers)
    if score_a > score_r:
        return "accounting"
    if score_r > 0:
        return "reviews"
    return "unknown"


def analyze(df: pd.DataFrame, source_description: str = "", input_bytes: bytes | None = None,
            kind: str | None = None, context: dict | None = None) -> CaseFile:
    kind = kind or detect_kind(df)
    case = CaseFile(dataset_kind=kind)
    case.custody = ChainOfCustody(
        source_description=source_description,
        input_sha256=case.input_hash(input_bytes) if input_bytes else "",
        row_count=len(df),
        columns=[str(c) for c in df.columns],
        tool_version=__version__,
        python_version=platform.python_version(),
    )

    agents = REVIEW_AGENTS if kind == "reviews" else ACCOUNTING_AGENTS if kind == "accounting" else []
    if not agents:
        case.summary = ("No se pudo identificar el tipo de dataset (reseñas o contabilidad); "
                        "no se ejecutaron agentes. Especifica `kind` explícitamente.")
        case.summary_en = ("Could not identify the dataset kind (reviews or accounting); "
                           "no agents were executed. Specify `kind` explicitly.")
        return case

    dataset_id = source_description or "dataset"
    for agent in agents:
        try:
            case.findings.extend(agent.run(df, dataset_id, context=context))
        except KeyError:
            # Columnas requeridas ausentes: el agente no aplica a este esquema.
            continue

    case.findings.sort(key=lambda f: {"critico": 0, "alto": 1, "medio": 2, "bajo": 3, "info": 4}.get(f.severity, 5))
    case.combined_evidence = combine(case)

    n = len(case.findings)
    grade = case.combined_evidence.get("grado_evidencia")
    grade_en = {
        "muy fuerte": "very strong",
        "fuerte": "strong",
        "moderada": "moderate",
        "insuficiente": "insufficient",
        "sin evidencia": "no evidence",
    }.get(str(grade), str(grade))
    case.summary = (
        f"Se ejecutaron {len(agents)} agentes sobre {len(df)} registros. "
        f"Hallazgos: {n}. Grado de evidencia agregado: {grade}."
        + (" Los indicadores sugieren patrones compatibles con manipulación; "
           "revise el detalle y la convergencia multiagente." if n else "")
    )
    case.summary_en = (
        f"{len(agents)} agents ran on {len(df)} records. "
        f"Findings: {n}. Aggregate evidence grade: {grade_en}."
        + (" Indicators suggest patterns compatible with manipulation; "
           "review the detailed findings and multi-agent convergence." if n else "")
    )
    return case


def analyze_file(path: str | Path, **kwargs) -> CaseFile:
    from .connectors import load_table
    p = Path(path)
    df = load_table(str(p))
    return analyze(df, source_description=p.name, input_bytes=p.read_bytes(), **kwargs)