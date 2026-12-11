"""Agente: estacionalidad implausible.

Detecta reseñas concentradas en períodos del año en los que un negocio
razonablemente no debería recibirlas (p. ej. reseñas de una empresa de
trajes de baño en pleno invierno en el hemisferio norte).

Pruebas estadísticas:
  - Perfil estacional configurable por palabras clave del producto/servicio.
  - Test de Poisson: reseñas observadas en el período implausible vs. la tasa
    esperada derivada del propio histórico del negocio (o del dataset si no hay).
  - Detección genérica: meses con conteo extremo (z > 3.5) respecto al patrón
    mensual del negocio, para cualquier categoría.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..models import Finding
from .base import BaseAgent
from .utils import find_column

# Perfil por defecto (hemisferio norte). `context["hemisphere"]="south"` invierte los meses.
DEFAULT_PROFILES = {
    "swimwear": {"keywords": ["swimwear", "traje de baño", "bañador", "bikini", "gorra de baño",
                              "vestido de baño", "maillot"],
                 "plausible_months": [5, 6, 7, 8],       # May–Ago
                 "label": "trajes de baño / playa",
                 "label_en": "swimwear / beach"},
    "ski": {"keywords": ["pista de esquí", "esquí", "snow", "pista nevada", "remont"],
            "plausible_months": [12, 1, 2, 3],
            "label": "esquí / nieve",
            "label_en": "ski / snow"},
    "heating": {"keywords": ["caldera", "calefacción", "chimenea", "estufa"],
                "plausible_months": [10, 11, 12, 1, 2, 3],
                "label": "calefacción",
                "label_en": "heating"},
}


class SeasonalityAgent(BaseAgent):
    name = "seasonality"
    kind = "reviews"

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        ts_col = find_column(df, ["timestamp", "fecha", "created_at", "date", "posted_at", "publicado"])
        text_col = find_column(df, ["text", "comentario", "comment", "body", "review", "texto"],
                               required=False)
        biz_col = find_column(df, ["business_id", "negocio", "business", "store", "empresa", "producto"],
                              required=False)

        work = df.copy()
        work["_ts"] = pd.to_datetime(work[ts_col], errors="coerce")
        work = work.dropna(subset=["_ts"])
        if work.empty:
            return []
        work["_month"] = work["_ts"].dt.month

        south = (context or {}).get("hemisphere", "north") == "south"
        profiles = dict(DEFAULT_PROFILES)
        if south:
            for prof in profiles.values():
                prof["plausible_months"] = [((m - 1 + 6) % 12) + 1 for m in prof["plausible_months"]]

        findings: list[Finding] = []

        # --- 1) Perfiles por palabra clave -------------------------------------
        if text_col:
            texts = work[text_col].astype(str).str.lower()
            for key, prof in profiles.items():
                mask = texts.apply(lambda t: any(k in t for k in prof["keywords"]))
                if mask.sum() == 0:
                    continue
                implausible = work[~work.index.isin(work.index[mask])]
                off = implausible[~implausible["_month"].isin(prof["plausible_months"])]
                if off.empty:
                    continue
                n_total = int(mask.sum())
                # Hipótesis nula: las reseñas del perfil se distribuyen como el tráfico
                # general del dataset en el año. Esperado = n_total × proporción de
                # reseñas del dataset fuera de temporada.
                off_share = float((~work["_month"].isin(prof["plausible_months"])).mean())
                expected_off = n_total * off_share
                n_off = len(off)
                if expected_off <= 0 or n_off <= expected_off:
                    continue
                # Test de Poisson unilateral: P(X >= n_off | lambda = expected_off)
                p_val = float(stats.poisson.sf(n_off - 1, expected_off))
                if p_val <= 0.05:
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject=f"perfil:{key}",
                        title=f"Reseñas de {prof['label']} fuera de temporada",
                        description=(
                            f"{n_off} de {n_total} reseñas relacionadas con {prof['label']} fueron "
                            f"publicadas fuera de los meses plausibles ({prof['plausible_months']}); "
                            f"esperado según el tráfico general: {expected_off:.1f}. "
                            f"p = {p_val:.3g}."
                        ),
                        severity=self._severity_from_p(p_val),
                        statistics={
                            "perfil": key,
                            "reseñas_total": n_total,
                            "fuera_de_temporada": n_off,
                            "esperado_poisson": round(expected_off, 1),
                            "meses_plausibles": prof["plausible_months"],
                            "meses_observados": sorted(off["_month"].unique().tolist()),
                            "p_poisson": p_val,
                        },
                        samples=self._safe_records(off),
                        methodology=("Test de Poisson unilateral: reseñas del perfil fuera de "
                                     "temporada vs. esperado según proporción de tráfico "
                                     "general del dataset en esos meses."),
                        translations={
                            "en": {
                                "title": f"Off-season {prof['label_en']} reviews",
                                "description": (
                                    f"{n_off} of {n_total} reviews related to {prof['label_en']} were "
                                    f"posted outside plausible months ({prof['plausible_months']}); "
                                    f"expected from overall traffic: {expected_off:.1f}. "
                                    f"p = {p_val:.3g}."
                                ),
                                "methodology": (
                                    "One-sided Poisson test: off-season profile reviews vs. expected "
                                    "count based on the dataset's overall traffic share in those months."
                                ),
                            }
                        },
                    ))

        # --- 2) Detección genérica por negocio: meses con conteo extremo -------
        if biz_col:
            for biz, grp in work.groupby(biz_col):
                counts = grp["_month"].value_counts().reindex(range(1, 13), fill_value=0)
                total = int(counts.sum())
                if total < 20:
                    continue
                expected = total / 12.0
                var = expected  # Poisson
                if var <= 0:
                    continue
                z = (counts - expected) / np.sqrt(var)
                extreme = counts[z > 3.5]
                # Significancia de un pico: Poisson P(X >= max_count | lambda=expected)
                p_peak = float(stats.poisson.sf(int(extreme.max()) - 1, expected)) if len(extreme) else float("nan")
                if len(extreme) and np.isfinite(p_peak) and p_peak <= 0.01:
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject=str(biz),
                        title="Pico de reseñas en un mes estatísticamente anómalo",
                        description=(
                            f"El negocio '{biz}' concentró {int(extreme.max())} reseñas en el mes "
                            f"{int(extreme.index[0])} frente a {expected:.1f} esperadas "
                            f"(p = {p_peak:.3g}). Compatible con campañas coordinadas."
                        ),
                        severity=self._severity_from_p(p_peak),
                        statistics={
                            "mes_pico": int(extreme.index[0]),
                            "conteo": int(extreme.max()),
                            "esperado_poisson": round(expected, 2),
                            "p_poisson": p_peak,
                            "distribución_mensual": {int(k): int(v) for k, v in counts.items()},
                        },
                        samples=self._safe_records(grp[grp["_month"] == extreme.index[0]]),
                        methodology="Conteo mensual vs. Poisson con tasa media del propio negocio.",
                        translations={
                            "en": {
                                "title": "Statistically anomalous monthly review spike",
                                "description": (
                                    f"Business '{biz}' concentrated {int(extreme.max())} reviews in month "
                                    f"{int(extreme.index[0])} vs. {expected:.1f} expected "
                                    f"(p = {p_peak:.3g}). Compatible with coordinated campaigns."
                                ),
                                "methodology": "Monthly review count vs. Poisson with the business's own mean rate.",
                            }
                        },
                    ))
        return findings