"""Agente: detección de actividad tipo bot por temporización de comentarios.

Principio: las publicaciones humanas siguen, aproximadamente, un proceso de
llegada con tasas variables; un bot tiende a publicar ráfagas con intervalos
anormalmente regulares y densidad extrema en ventanas muy cortas.

Pruebas estadísticas:
  - Test de Kolmogórov-Smirnov de los intervalos contra una exponencial
    (proceso de Poisson): intervalos demasiado regulares -> p pequeño.
  - Densidad de ráfagas en ventanas de 5 y 60 minutos comparada contra la
    tasa mediana del propio dataset (test de Poisson).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..models import Finding
from .base import BaseAgent
from .utils import find_column, to_datetime_series


class BotTimingAgent(BaseAgent):
    name = "timing_bots"
    kind = "reviews"

    BURST_WINDOWS_MIN = (5, 60)

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        user_col = find_column(df, ["user_id", "usuario", "author", "author_id", "username"])
        ts_col = find_column(df, ["timestamp", "fecha", "created_at", "date", "posted_at", "publicado"])

        work = df.copy()
        work["_ts"] = pd.to_datetime(work[ts_col], errors="coerce", utc=True)
        work = work.dropna(subset=["_ts"])
        if work.empty:
            return []

        # Línea base: mediana de comentarios/hora entre usuarios activos (>=5 comentarios).
        per_user = work.groupby(user_col)["_ts"].agg(["count", "min", "max"])
        active_hours = ((per_user["max"] - per_user["min"]).dt.total_seconds() / 3600.0).clip(lower=1)
        rates = (per_user["count"] / active_hours)[per_user["count"] >= 5]
        baseline_rate = float(rates.median()) if len(rates) else 0.0

        threshold_factor = float((context or {}).get("burst_factor", 10))
        findings: list[Finding] = []

        for user, grp in work.groupby(user_col):
            ts = grp["_ts"].sort_values()
            n = len(ts)
            if n < 5:
                continue

            intervals = ts.diff().dropna().dt.total_seconds()
            intervals = intervals[(intervals > 0) & intervals.notna()]

            p_ks = float("nan")
            stats_dict: dict = {"n_comentarios": int(n)}

            if len(intervals) >= 8:
                rate = 1.0 / intervals.mean()  # comentarios/segundo
                ks = stats.kstest(intervals, "expon", args=(0, 1 / rate))
                p_ks = float(ks.pvalue)
                stats_dict.update({
                    "intervalo_medio_seg": round(float(intervals.mean()), 2),
                    "coef_variacion_intervalos": round(float(intervals.std() / intervals.mean()), 3),
                    "ks_pvalor": p_ks,
                })

            burst_detail: dict[str, dict] = {}
            p_bursts = []
            for win_min in self.BURST_WINDOWS_MIN:
                counts = self._burst_counts(ts, win_min)
                if counts.empty:
                    continue
                lam = max(baseline_rate * (win_min / 60.0), 1e-9)
                cutoff = max(lam * threshold_factor, 3)
                hot = counts[counts > cutoff]
                if len(hot):
                    # Probabilidad Poisson de observar una ventana con >= max(hot) comentarios
                    p_obs = float(stats.poisson.sf(int(hot.max()) - 1, lam))
                    burst_detail[f"ventana_{win_min}min"] = {
                        "ventanas_anomalas": int(len(hot)),
                        "max_comentarios_en_ventana": int(hot.max()),
                        "esperado_poisson": round(lam, 3),
                        "p": p_obs,
                    }
                    p_bursts.append(p_obs)

            p_burst = min(p_bursts) if p_bursts else float("nan")
            ps = [p for p in (p_ks, p_burst) if np.isfinite(p)]
            if not ps:
                continue
            p_min = min(ps)
            if p_min > 0.01:
                continue

            findings.append(Finding(
                agent=self.name,
                dataset=dataset_id,
                subject=str(user),
                title="Actividad compatible con bot: ráfagas e intervalos anómalamente regulares",
                description=(
                    f"El usuario '{user}' publicó {n} comentarios con un patrón temporal "
                    f"incompatible con comportamiento humano espontáneo (p = {p_min:.3g})."
                ),
                severity=self._severity_from_p(p_min),
                statistics=stats_dict | {
                    "rafagas": burst_detail,
                    "tasa_mediana_dataset_com_h": round(baseline_rate, 3),
                    "p_ks": p_ks,
                    "p_burst": p_burst,
                },
                samples=self._safe_records(
                    grp.assign(_ts=grp["_ts"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"))),
                methodology=("KS de intervalos vs. exponencial (proceso de Poisson) + detección de "
                             "ráfagas en ventanas de 5 y 60 min vs. tasa mediana del dataset."),
                translations={
                    "en": {
                        "title": "Bot-like activity: bursts and abnormally regular intervals",
                        "description": (
                            f"User '{user}' posted {n} comments with a temporal pattern "
                            f"incompatible with spontaneous human behavior (p = {p_min:.3g})."
                        ),
                        "methodology": (
                            "KS test on inter-arrival intervals vs. exponential (Poisson process) + "
                            "burst detection in 5- and 60-minute windows vs. dataset median rate."
                        ),
                    }
                },
            ))
        return findings

    @staticmethod
    def _burst_counts(ts: pd.Series, win_min: int) -> pd.Series:
        """Cuenta de comentarios por ventana deslizante fija de `win_min` minutos."""
        s = ts.sort_values()
        s.index = pd.DatetimeIndex(s.values)
        return s.resample(f"{win_min}min").count()