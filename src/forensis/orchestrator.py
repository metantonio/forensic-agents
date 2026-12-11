"""Orquestador: enruta datasets a los agentes adecuados y consolida el expediente."""
from __future__ import annotations

import platform
from pathlib import Path
from typing import Any

import pandas as pd

from . import __version__
from .agents.accounting import (LedgerBalanceAgent, RepetitivePatternAgent,
                                SuspiciousHoursAgent)
from .agents.review_bots import BotTimingAgent
from .agents.seasonality import SeasonalityAgent
from .agents.stylometry import StylometryAgent
from .agents.utils import apply_column_mapping
from .agents.vote_anomalies import VoteAnomalyAgent
from .evidence.combiner import combine
from .llm import LLMConfig, analyze_findings_llm
from .models import CaseFile, ChainOfCustody, Finding

REVIEW_AGENTS = [BotTimingAgent(), StylometryAgent(), SeasonalityAgent(), VoteAnomalyAgent()]
ACCOUNTING_AGENTS = [SuspiciousHoursAgent(), RepetitivePatternAgent(), LedgerBalanceAgent()]

AGENT_REGISTRY: list[dict[str, Any]] = [
    {
        "name": "timing_bots",
        "kind": "reviews",
        "enabled_by_default": True,
        "label_es": "Temporización de bots",
        "label_en": "Bot timing",
        "description_es": "Detecta ráfagas de comentarios e intervalos anormalmente regulares (KS + Poisson).",
        "description_en": "Detects comment bursts and abnormally regular intervals (KS + Poisson).",
        "params": [
            {
                "key": "burst_factor",
                "label_es": "Factor umbral de ráfaga",
                "label_en": "Burst threshold factor",
                "type": "number",
                "default": 10,
                "min": 2,
                "max": 50,
                "step": 1,
            }
        ],
    },
    {
        "name": "stylometry_multi_account",
        "kind": "reviews",
        "enabled_by_default": True,
        "label_es": "Estilometría multi-cuenta",
        "label_en": "Multi-account stylometry",
        "description_es": "Identifica cuentas distintas con estilo lingüístico idéntico (TF-IDF + permutación).",
        "description_en": "Identifies distinct accounts sharing an identical writing style (TF-IDF + permutation).",
        "params": [
            {
                "key": "stylometry_threshold",
                "label_es": "Similitud mínima de par",
                "label_en": "Min pair similarity",
                "type": "number",
                "default": 0.60,
                "min": 0.30,
                "max": 0.95,
                "step": 0.05,
            },
            {
                "key": "cluster_sim",
                "label_es": "Similitud de clúster",
                "label_en": "Cluster similarity",
                "type": "number",
                "default": 0.70,
                "min": 0.40,
                "max": 0.98,
                "step": 0.05,
            },
        ],
    },
    {
        "name": "seasonality",
        "kind": "reviews",
        "enabled_by_default": True,
        "label_es": "Estacionalidad implausible",
        "label_en": "Implausible seasonality",
        "description_es": "Detecta reseñas fuera de temporada y picos mensuales anómalos (Poisson).",
        "description_en": "Detects off-season reviews and anomalous monthly spikes (Poisson).",
        "params": [
            {
                "key": "hemisphere",
                "label_es": "Hemisferio",
                "label_en": "Hemisphere",
                "type": "select",
                "default": "north",
                "options": [
                    {"value": "north", "label_es": "Norte", "label_en": "North"},
                    {"value": "south", "label_es": "Sur", "label_en": "South"},
                ],
            }
        ],
    },
    {
        "name": "vote_anomalies",
        "kind": "reviews",
        "enabled_by_default": True,
        "label_es": "Anomalías en votos",
        "label_en": "Vote & rating anomalies",
        "description_es": "Evalúa ley de Benford y concentración anómala en calificaciones extremas.",
        "description_en": "Checks Benford's law and anomalous concentration at extreme ratings.",
        "params": [],
    },
    {
        "name": "accounting_suspicious_hours",
        "kind": "accounting",
        "enabled_by_default": True,
        "label_es": "Horarios sospechosos",
        "label_en": "Suspicious hours",
        "description_es": "Detecta gastos nocturnos (22:00–05:00) y en fines de semana (binomial).",
        "description_en": "Detects night-time (22:00–05:00) and weekend expenses (binomial).",
        "params": [
            {
                "key": "expected_night_share",
                "label_es": "Proporción nocturna esperada",
                "label_en": "Expected night share",
                "type": "number",
                "default": 0.03,
                "min": 0.005,
                "max": 0.30,
                "step": 0.005,
            }
        ],
    },
    {
        "name": "accounting_repetition",
        "kind": "accounting",
        "enabled_by_default": True,
        "label_es": "Patrones repetitivos",
        "label_en": "Repetitive patterns",
        "description_es": "Detecta importes duplicados, cifras redondas, periodicidad mecánica y Benford.",
        "description_en": "Detects duplicate amounts, round figures, mechanical periodicity, and Benford violations.",
        "params": [],
    },
    {
        "name": "ledger_balance",
        "kind": "accounting",
        "enabled_by_default": True,
        "label_es": "Cuadre contable",
        "label_en": "Ledger balance",
        "description_es": "Verifica débito = crédito y detecta saldos negativos imposibles.",
        "description_en": "Checks debit = credit balance and detects impossible negative account balances.",
        "params": [],
    },
    {
        "name": "llm_forensic_analyst",
        "kind": "generic",
        "enabled_by_default": False,
        "label_es": "Analista cualitativo LLM (opcional)",
        "label_en": "LLM qualitative analyst (optional)",
        "description_es": "Usa un LLM local (Ollama) o en la nube (OpenAI/Gemini) para sintetizar hallazgos y sugerir verificaciones externas.",
        "description_en": "Uses a local (Ollama) or cloud (OpenAI/Gemini) LLM to synthesize findings and suggest external checks.",
        "params": [],
    },
]


def list_agents() -> list[dict[str, Any]]:
    return AGENT_REGISTRY


def detect_kind(df: pd.DataFrame) -> str:
    cols = {str(c).lower() for c in df.columns}
    review_markers = {"text", "comentario", "comment", "review", "rating", "voto", "stars", "estrellas"}
    acct_markers = {"debit", "debe", "debito", "credit", "haber", "credito", "amount", "importe",
                    "vendor", "proveedor", "ledger_account", "cuenta", "account"}
    score_r = len(cols & review_markers)
    score_a = len(cols & acct_markers)
    if score_a > score_r:
        return "accounting"
    if score_r > 0:
        return "reviews"
    return "unknown"


def analyze(
    df: pd.DataFrame,
    source_description: str = "",
    input_bytes: bytes | None = None,
    kind: str | None = None,
    context: dict | None = None,
    enabled_agents: list[str] | None = None,
    column_mapping: dict[str, str] | None = None,
) -> CaseFile:
    work_df = apply_column_mapping(df, column_mapping)
    kind = kind or detect_kind(work_df)
    case = CaseFile(dataset_kind=kind)
    case.custody = ChainOfCustody(
        source_description=source_description,
        input_sha256=case.input_hash(input_bytes) if input_bytes else "",
        row_count=len(work_df),
        columns=[str(c) for c in df.columns],
        tool_version=__version__,
        python_version=platform.python_version(),
    )

    agents = REVIEW_AGENTS if kind == "reviews" else ACCOUNTING_AGENTS if kind == "accounting" else []
    if enabled_agents is not None:
        allowed = set(enabled_agents)
        agents = [a for a in agents if a.name in allowed]

    if not agents:
        case.summary = ("No se pudo identificar el tipo de dataset (reseñas o contabilidad) o no hay "
                        "agentes activos; no se ejecutaron agentes. Especifica `kind` o mapea las columnas.")
        case.summary_en = ("Could not identify the dataset kind (reviews or accounting) or no agents "
                           "are enabled; no agents ran. Specify `kind` or map columns explicitly.")
        return case

    dataset_id = source_description or "dataset"
    for agent in agents:
        try:
            case.findings.extend(agent.run(work_df, dataset_id, context=context))
        except KeyError:
            # Columnas requeridas ausentes: el agente no aplica a este esquema.
            continue

    case.findings.sort(key=lambda f: {"critico": 0, "alto": 1, "medio": 2, "bajo": 3, "info": 4}.get(f.severity, 5))
    case.combined_evidence = combine(case)

    # Agente opcional LLM: síntesis cualitativa sobre los hallazgos estadísticos
    llm_cfg_dict = (context or {}).get("llm") if isinstance(context, dict) else None
    run_llm = (
        (enabled_agents is not None and "llm_forensic_analyst" in enabled_agents)
        or bool(isinstance(llm_cfg_dict, dict) and llm_cfg_dict.get("enabled"))
    )
    if run_llm:
        try:
            cfg = LLMConfig.from_dict(llm_cfg_dict if isinstance(llm_cfg_dict, dict) else None)
            case.findings.append(analyze_findings_llm(case, cfg))
        except Exception as exc:
            case.findings.append(Finding(
                agent="llm_forensic_analyst",
                dataset=dataset_id,
                subject="sintesis_llm",
                title="Síntesis LLM no disponible (error de conexión o configuración)",
                description=f"No se pudo completar el análisis cualitativo con el LLM: {exc}",
                severity="info",
                statistics={"error": str(exc)},
                methodology="Consulta opcional a proveedor LLM (Ollama / OpenAI-compatible / Gemini).",
                translations={
                    "en": {
                        "title": "LLM synthesis unavailable (connection or configuration error)",
                        "description": f"Could not complete qualitative LLM analysis: {exc}",
                        "methodology": "Optional LLM provider query (Ollama / OpenAI-compatible / Gemini).",
                    }
                },
            ))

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
        f"Se ejecutaron {len(agents)} agentes sobre {len(work_df)} registros. "
        f"Hallazgos: {n}. Grado de evidencia agregado: {grade}."
        + (" Los indicadores sugieren patrones compatibles con manipulación; "
           "revise el detalle y la convergencia multiagente." if n else "")
    )
    case.summary_en = (
        f"{len(agents)} agents ran on {len(work_df)} records. "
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
