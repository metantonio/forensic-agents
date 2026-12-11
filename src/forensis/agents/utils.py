"""Utilidades estadísticas y de esquema para los agentes."""
from __future__ import annotations

import re
from typing import Iterable

import numpy as np
import pandas as pd
from scipy import stats


def find_column(df: pd.DataFrame, candidates: Iterable[str], required: bool = True) -> str | None:
    """Encuentra la columna del DataFrame cuyo nombre coincide (normalizado) con una candidata."""
    norm = {re.sub(r"[^a-z0-9]", "", str(c).lower()): c for c in df.columns}
    for cand in candidates:
        key = re.sub(r"[^a-z0-9]", "", cand.lower())
        for nk, original in norm.items():
            if nk == key:
                return original
        for nk, original in norm.items():
            if key and key in nk:
                return original
    if required:
        raise KeyError(f"No se encontró columna requerida entre: {list(candidates)}")
    return None


def fisher_combine(p_values: list[float]) -> tuple[float, float]:
    """Método de Fisher para combinar k pruebas independientes.

    Devuelve (chi2, p_valor_combinado). Cada p debe ser pequeño si hay señal de fraude.
    """
    ps = [min(max(p, 1e-300), 1.0) for p in p_values if np.isfinite(p)]
    if not ps:
        return float("nan"), float("nan")
    chi2 = float(-2.0 * np.sum(np.log(ps)))
    dof = 2 * len(ps)
    p_combined = float(stats.chi2.sf(chi2, dof))
    return chi2, p_combined


def grade_evidence(p_combined: float) -> str:
    """Grado de la evidencia combinada (más conservador = más fuerte)."""
    if not np.isfinite(p_combined):
        return "sin evidencia"
    if p_combined <= 1e-12:
        return "muy fuerte"
    if p_combined <= 1e-6:
        return "fuerte"
    if p_combined <= 1e-3:
        return "moderada"
    return "insuficiente"


def benford_chi2(values: pd.Series) -> tuple[float, float]:
    """Test chi-cuadrado de conformidad con la ley de Benford (primer dígito)."""
    nums = pd.to_numeric(values, errors="coerce").dropna()
    nums = nums[nums > 0]
    if len(nums) < 50:
        return float("nan"), float("nan")
    first = nums.astype(str).str.strip().str[0]
    first = first[first.str.isdigit()].astype(int)
    if len(first) < 50:
        return float("nan"), float("nan")
    observed = np.array([(first == d).sum() for d in range(1, 10)], dtype=float)
    expected = np.log10(1 + 1.0 / np.arange(1, 10)) * observed.sum()
    chi2, p = stats.chisquare(observed, expected)
    return float(chi2), float(p)


def to_datetime_series(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", utc=True).dropna().sort_values()