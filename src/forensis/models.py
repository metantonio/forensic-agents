"""Modelos de datos del sistema forense."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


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
    created_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict:
        return asdict(self)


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
        return asdict(self)


@dataclass
class CaseFile:
    """Expediente completo de un análisis."""
    case_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    dataset_kind: str = ""          # reviews | accounting | unknown
    custody: ChainOfCustody | None = None
    findings: list[Finding] = field(default_factory=list)
    combined_evidence: dict[str, Any] = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "dataset_kind": self.dataset_kind,
            "custody": self.custody.to_dict() if self.custody else None,
            "findings": [f.to_dict() for f in self.findings],
            "combined_evidence": self.combined_evidence,
            "summary": self.summary,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, default=str)

    def input_hash(self, payload: bytes) -> str:
        return hashlib.sha256(payload).hexdigest()