"""Modelos de datos del sistema forense."""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


def _sanitize_json(obj: Any) -> Any:
    """Convierte floats no finitos (NaN, ±Inf) en None para JSON estricto."""
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else obj
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Finding:
    """Un hallazgo individual producido por un agente."""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    agent: str = ""                 # nombre del agente
    dataset: str = ""               # nombre/identificador del dataset analizado
    subject: str = ""               # objeto del hallazgo: usuario, negocio, cuenta...
    title: str = ""                 # resumen breve
    description: str = ""           # explicación en lenguaje claro
    severity: str = "info"          # info | bajo | medio | alto | critico
    statistics: dict[str, Any] = field(default_factory=dict)  # pruebas numéricas
    samples: list[dict] = field(default_factory=list)         # registros de ejemplo
    methodology: str = ""           # qué prueba estadística se aplicó
    translations: dict[str, dict[str, str]] = field(default_factory=dict)
    created_at: str = field(default_factory=_now_iso)

    def localized(self, field_name: str, lang: str = "es") -> str:
        if lang != "es":
            val = self.translations.get(lang, {}).get(field_name)
            if val:
                return val
        return str(getattr(self, field_name, ""))

    def to_dict(self) -> dict:
        return _sanitize_json(asdict(self))


@dataclass
class ChainOfCustody:
    """Cadena de custodia: garante de reproducibilidad e integridad."""
    analyzed_at: str = field(default_factory=_now_iso)
    source_description: str = ""
    input_sha256: str = ""          # hash del archivo/conjunto de entrada
    row_count: int = 0
    columns: list[str] = field(default_factory=list)
    tool_version: str = ""
    python_version: str = ""

    def to_dict(self) -> dict:
        return _sanitize_json(asdict(self))


@dataclass
class CaseFile:
    """Expediente completo de un análisis."""
    case_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    dataset_kind: str = ""          # reviews | accounting | unknown
    custody: ChainOfCustody | None = None
    findings: list[Finding] = field(default_factory=list)
    combined_evidence: dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    summary_en: str = ""

    def to_dict(self) -> dict:
        return _sanitize_json({
            "case_id": self.case_id,
            "dataset_kind": self.dataset_kind,
            "custody": self.custody.to_dict() if self.custody else None,
            "findings": [f.to_dict() for f in self.findings],
            "combined_evidence": self.combined_evidence,
            "summary": self.summary,
            "summary_en": self.summary_en,
        })

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent,
                          default=str, allow_nan=False)

    def input_hash(self, payload: bytes) -> str:
        return hashlib.sha256(payload).hexdigest()