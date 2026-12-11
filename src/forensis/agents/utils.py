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


CANONICAL_COLUMNS: dict[str, dict] = {
    "timestamp": {
        "aliases": ["timestamp", "fecha", "created_at", "date", "posted_at", "publicado",
                    "fecha_gasto", "posting_date"],
        "kinds": ["reviews", "accounting"],
        "label_es": "Fecha / hora (timestamp)",
        "label_en": "Date / time (timestamp)",
    },
    "user_id": {
        "aliases": ["user_id", "usuario", "author", "author_id", "username", "employee", "empleado"],
        "kinds": ["reviews", "accounting"],
        "label_es": "Usuario / empleado (user_id)",
        "label_en": "User / employee (user_id)",
    },
    "text": {
        "aliases": ["text", "comentario", "comment", "body", "review", "texto"],
        "kinds": ["reviews"],
        "label_es": "Texto / comentario (text)",
        "label_en": "Text / comment (text)",
    },
    "rating": {
        "aliases": ["rating", "voto", "stars", "estrellas", "puntuacion", "score"],
        "kinds": ["reviews"],
        "label_es": "Calificación / voto (rating)",
        "label_en": "Rating / vote (rating)",
    },
    "business_id": {
        "aliases": ["business_id", "negocio", "business", "store", "empresa", "producto"],
        "kinds": ["reviews"],
        "label_es": "Negocio / producto (business_id)",
        "label_en": "Business / product (business_id)",
    },
    "amount": {
        "aliases": ["amount", "importe", "monto", "valor", "cantidad"],
        "kinds": ["accounting"],
        "label_es": "Importe (amount)",
        "label_en": "Amount (amount)",
    },
    "vendor": {
        "aliases": ["vendor", "proveedor", "merchant", "establecimiento", "payee"],
        "kinds": ["accounting"],
        "label_es": "Proveedor (vendor)",
        "label_en": "Vendor (vendor)",
    },
    "debit": {
        "aliases": ["debit", "debe", "debito", "cargo"],
        "kinds": ["accounting"],
        "label_es": "Débito / Debe (debit)",
        "label_en": "Debit (debit)",
    },
    "credit": {
        "aliases": ["credit", "haber", "credito", "abono"],
        "kinds": ["accounting"],
        "label_es": "Crédito / Haber (credit)",
        "label_en": "Credit (credit)",
    },
    "account": {
        "aliases": ["account", "cuenta", "account_name", "ledger_account"],
        "kinds": ["accounting"],
        "label_es": "Cuenta contable (account)",
        "label_en": "Ledger account (account)",
    },
}


def suggest_column_mapping(df: pd.DataFrame) -> dict[str, str]:
    """Sugiere el mapeo {rol_canonico: columna_real} usando heurística de nombres."""
    mapping: dict[str, str] = {}
    for canonical, spec in CANONICAL_COLUMNS.items():
        col = find_column(df, spec["aliases"], required=False)
        if col is not None:
            mapping[canonical] = str(col)
    return mapping


def apply_column_mapping(df: pd.DataFrame, mapping: dict[str, str] | None) -> pd.DataFrame:
    """Aplica un mapeo {rol_canonico: columna_real} devolviendo una copia con columnas renombradas."""
    if not mapping:
        return df
    rename_map: dict[str, str] = {}
    used_targets: set[str] = set()
    for canonical, actual in mapping.items():
        if not actual or canonical not in CANONICAL_COLUMNS:
            continue
        if actual in df.columns and actual != canonical and canonical not in used_targets:
            rename_map[actual] = canonical
            used_targets.add(canonical)
    if not rename_map:
        return df
    # Evitar colisiones si ya existe una columna con el nombre destino
    out = df.copy()
    for src, dst in rename_map.items():
        if dst in out.columns and dst != src:
            out = out.drop(columns=[dst])
    return out.rename(columns=rename_map)