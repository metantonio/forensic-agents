"""Base para todos los agentes forenses."""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from ..models import Finding


class BaseAgent(ABC):
    """Contrato común: recibe un DataFrame y devuelve hallazgos con soporte estadístico."""

    name: str = "base"
    kind: str = "generic"  # reviews | accounting | generic

    @abstractmethod
    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        ...

    @staticmethod
    def _severity_from_p(p: float) -> str:
        if p <= 1e-9:
            return "critico"
        if p <= 1e-6:
            return "alto"
        if p <= 1e-3:
            return "medio"
        return "bajo"

    @staticmethod
    def _safe_records(df: pd.DataFrame, n: int = 5) -> list[dict]:
        """Muestra registros de ejemplo convertidos a tipos serializables."""
        import json
        return json.loads(df.head(n).to_json(orient="records", date_format="iso", default_handler=str))