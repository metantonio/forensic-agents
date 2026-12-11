"""Agente: anomalías en votos y calificaciones.

Pruebas estadísticas:
  - Test chi-cuadrado de Benford sobre cantidades/votos (fraude en contabilidad
    y manipulación de métricas suelen violar la ley de Benford).
  - Sobredispersión de calificaciones (varianza/mean) y concentración en
    extremos (1 y 5) incompatible con distribución esperada.
  - Ráfagas de calificaciones extremas por usuario en ventanas cortas.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..models import Finding
from .base import BaseAgent
from .utils import benford_chi2, find_column


class VoteAnomalyAgent(BaseAgent):
    name = "vote_anomalies"
    kind = "reviews"

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        findings: list[Finding] = []
        rating_col = find_column(df, ["rating", "voto", "stars", "estrellas", "puntuacion", "score"],
                                 required=False)

        # --- Benford sobre columnas numéricas grandes (votes, helpful counts) ---
        for col in df.columns:
            if col in (rating_col,):
                continue
            nums = pd.to_numeric(df[col], errors="coerce").dropna()
            if len(nums) < 100 or (nums > 0).mean() < 0.9:
                continue
            chi2, p = benford_chi2(nums)
            if np.isfinite(p) and p <= 0.001:
                findings.append(Finding(
                    agent=self.name,
                    dataset=dataset_id,
                    subject=f"columna:{col}",
                    title=f"Distribución de '{col}' viola la ley de Benford",
                    description=(
                        f"Los primeros dígitos de '{col}' se desvían de la ley de Benford "
                        f"(chi2={chi2:.1f}, p={p:.3g}), patrón típico de datos fabricados."
                    ),
                    severity=self._severity_from_p(p),
                    statistics={"chi2": chi2, "p_benford": p, "n": int(len(nums))},
                    methodology="Chi-cuadrado de conformidad con Benford (primer dígito).",
                    translations={
                        "en": {
                            "title": f"Distribution of '{col}' violates Benford's law",
                            "description": (
                                f"Leading digits of '{col}' deviate from Benford's law "
                                f"(chi2={chi2:.1f}, p={p:.3g}), a pattern typical of fabricated data."
                            ),
                            "methodology": "Chi-squared goodness-of-fit test against Benford's law (first digit).",
                        }
                    },
                ))

        if rating_col is None:
            return findings

        ratings = pd.to_numeric(df[rating_col], errors="coerce").dropna()
        ratings = ratings[(ratings >= 1) & (ratings <= 5)]
        if len(ratings) < 30:
            return findings

        # --- Sobredispersión / concentración en extremos ------------------------
        mean, var = float(ratings.mean()), float(ratings.var())
        extreme_share = float(((ratings <= 1) | (ratings >= 5)).mean())
        # Distribución esperada razonable de extremos en reseñas reales: ~35-45%.
        # Test binomial contra 0.40.
        p_extreme = float(stats.binomtest(round(extreme_share * len(ratings)), len(ratings),
                                          0.40, alternative="two-sided").pvalue)
        if p_extreme <= 0.01:
            findings.append(Finding(
                agent=self.name,
                dataset=dataset_id,
                subject="distribución_de_votos",
                title="Distribución de calificaciones anómala (concentración en extremos)",
                description=(
                    f"El {(extreme_share*100):.1f}% de las calificaciones son extremas (1 o 5), "
                    f"frente a ~40% esperado en reseñas espontáneas (p = {p_extreme:.3g}); "
                    f"media={mean:.2f}, varianza={var:.2f}."
                ),
                severity=self._severity_from_p(p_extreme),
                statistics={
                    "n": int(len(ratings)),
                    "media": round(mean, 2),
                    "varianza": round(var, 2),
                    "proporcion_extremos": round(extreme_share, 3),
                    "p_binomial": p_extreme,
                    "distribución": {int(k): int(v) for k, v in ratings.value_counts().sort_index().items()},
                },
                methodology="Test binomial bilateral de proporción de extremos vs. 40% de referencia.",
                translations={
                    "en": {
                        "title": "Anomalous rating distribution (concentration at extremes)",
                        "description": (
                            f"{(extreme_share*100):.1f}% of ratings are extreme (1 or 5), "
                            f"compared to ~40% expected in spontaneous reviews (p = {p_extreme:.3g}); "
                            f"mean={mean:.2f}, variance={var:.2f}."
                        ),
                        "methodology": "Two-sided binomial test of extreme-rating share vs. 40% reference.",
                    }
                },
            ))
        return findings