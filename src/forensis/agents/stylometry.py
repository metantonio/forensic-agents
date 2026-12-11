"""Agente: estilometría multi-cuenta.

Detecta cuentas distintas cuyo lenguaje (TF-IDF + similitud coseno) es
anormalmente similar, lo que sugiere una misma persona operando varias
cuentas (sockpuppeting) o una red coordinada.

Pruebas estadísticas:
  - Similitud coseno TF-IDF entre textos de distintos usuarios.
  - Test de permutación: la media de similitud del clúster observado vs. la
    distribución de medias bajo reasignación aleatoria de textos (p-valor).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models import Finding
from .base import BaseAgent
from .utils import find_column

SPANISH_STOPWORDS = [
    "de", "la", "que", "el", "en", "y", "a", "los", "del", "se", "las", "por", "un", "para",
    "con", "no", "una", "su", "al", "lo", "como", "más", "pero", "sus", "le", "ya", "o", "este",
    "sí", "porque", "esta", "entre", "cuando", "muy", "sin", "sobre", "también", "me", "haber",
    "les", "ni", "es", "ser", "estar", "hay", "soy", "tu", "te", "ti", "nos", "ha", "han",
    "fue", "era", "son", "está", "esto", "ese", "esa", "eso", "mi", "yo", "él",
    "ella", "ellos", "usted", "nosotros", "poco", "mucho", "todo", "toda", "todos",
    "cuenta", "mismo", "otra", "otro", "tan", "tanto", "cual", "cuales", "quien", "cualquier",
]


class StylometryAgent(BaseAgent):
    name = "stylometry_multi_account"
    kind = "reviews"

    SIM_THRESHOLD = 0.60   # similitud mínima combinada para par sospechoso
    CLUSTER_SIM = 0.70     # similitud mínima media para confirmar clúster

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        text_col = find_column(df, ["text", "comentario", "comment", "body", "review", "texto"])
        user_col = find_column(df, ["user_id", "usuario", "author", "author_id", "username"])

        work = df[[text_col, user_col]].dropna().copy()
        work[text_col] = work[text_col].astype(str).str.strip()
        work = work[work[text_col].str.len() >= 15]
        users = sorted(work[user_col].unique())
        if len(users) < 2 or len(work) < 10:
            return []

        # Ensemble: media de similitud léxica (palabras+bigramas) y de caracteres.
        # Los caracteres capturan hábitos de redacción (puntuación, muletillas)
        # que sobreviven a cambios de contenido.
        vectorizer = TfidfVectorizer(
            stop_words=SPANISH_STOPWORDS, ngram_range=(1, 2), min_df=2, sublinear_tf=True)
        char_vectorizer = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)
        try:
            X = vectorizer.fit_transform(work[text_col])
            Xc = char_vectorizer.fit_transform(work[text_col])
        except ValueError:
            return []
        sim = 0.5 * (cosine_similarity(X) + cosine_similarity(Xc))

        # Similitud media entre usuarios (promedio de sus textos cruzados).
        user_idx: dict[str, list[int]] = {u: [] for u in users}
        for i, u in enumerate(work[user_col]):
            user_idx[u].append(i)

        pair_sim: dict[tuple[str, str], float] = {}
        for a_i in range(len(users)):
            for b_i in range(a_i + 1, len(users)):
                u, v = users[a_i], users[b_i]
                block = sim[np.ix_(user_idx[u], user_idx[v])]
                pair_sim[(u, v)] = float(block.mean())

        threshold = float((context or {}).get("stylometry_threshold", self.SIM_THRESHOLD))
        suspicious_pairs = {k: v for k, v in pair_sim.items() if v >= threshold}
        if not suspicious_pairs:
            return []

        # Test de permutación restringido a los pares sospechosos:
        # reasignamos etiquetas aleatoriamente y comparamos la similitud mínima
        # observada contra su distribución bajo azar.
        rng = np.random.default_rng(42)
        labels = work[user_col].to_numpy()
        obs_pair = {k: v for k, v in suspicious_pairs.items()}
        observed_min = min(obs_pair.values())
        n_perm = 500
        ge_count = 0
        for _ in range(n_perm):
            shuffled = rng.permutation(labels)  # solo cambian etiquetas, no la matriz sim
            perm_groups: dict[str, list[int]] = {}
            for i, u in enumerate(shuffled):
                perm_groups.setdefault(u, []).append(i)
            mins = []
            for (u, v) in obs_pair:
                gu, gv = perm_groups.get(u), perm_groups.get(v)
                if not gu or not gv:
                    continue
                block = sim[np.ix_(gu, gv)]
                mins.append(float(block.mean()))
            if mins and min(mins) >= observed_min:
                ge_count += 1
        p_perm = float((ge_count + 1) / (n_perm + 1))

        # Agrupar cuentas sospechosas (componentes conexas sobre pares umbral CLUSTER_SIM).
        cluster_sim = float((context or {}).get("cluster_sim", self.CLUSTER_SIM))
        adj = {u: set() for u in users}
        for (u, v), s in pair_sim.items():
            if s >= cluster_sim:
                adj[u].add(v)
                adj[v].add(u)
        clusters = self._connected_components(adj)

        findings = []
        for cluster in clusters:
            if len(cluster) < 2:
                continue
            internal = [pair_sim[tuple(sorted((a, b)))]
                        for i, a in enumerate(cluster) for b in cluster[i + 1:]]
            mean_sim = float(np.mean(internal))
            # Severidad: p de permutación, con piso según similitud interna observada.
            sev = self._severity_from_p(p_perm)
            order = ["info", "bajo", "medio", "alto", "critico"]
            if mean_sim >= 0.90:
                sev = max(sev, "alto", key=order.index)
            elif mean_sim >= 0.80 and order.index(sev) < order.index("medio"):
                sev = "medio"
            findings.append(Finding(
                agent=self.name,
                dataset=dataset_id,
                subject=", ".join(sorted(cluster)),
                title="Cuentas distintas con estilo lingüístico anormalmente similar",
                description=(
                    f"{len(cluster)} cuentas comparten muletillas y estructura de redacción por encima "
                    f"del azar (similitud media {mean_sim:.2f}; p de permutación = {p_perm:.4g}). "
                    "Compatible con una misma persona operando múltiples cuentas."
                ),
                severity=sev,
                statistics={
                    "cuentas": sorted(cluster),
                    "similitud_media_interna": round(mean_sim, 3),
                    "pares_sospechosos": {f"{u}|{v}": round(s, 3) for (u, v), s in suspicious_pairs.items()},
                    "p_permutacion": p_perm,
                    "n_permutaciones": n_perm,
                },
                samples=self._safe_records(work[work[user_col].isin(cluster)]),
                methodology=("TF-IDF (bigramas, stopwords español) + similitud coseno entre cuentas "
                             "y test de permutación de 500 reasignaciones."),
                translations={
                    "en": {
                        "title": "Distinct accounts with abnormally similar writing style",
                        "description": (
                            f"{len(cluster)} accounts share phrasing and writing structure above "
                            f"chance (mean similarity {mean_sim:.2f}; permutation p = {p_perm:.4g}). "
                            "Compatible with a single person operating multiple accounts."
                        ),
                        "methodology": (
                            "TF-IDF (bigrams + character n-grams) + cosine similarity across accounts "
                            "and a 500-reassignment permutation test."
                        ),
                    }
                },
            ))
        return findings

    @staticmethod
    def _connected_components(adj: dict[str, set]) -> list[list[str]]:
        seen: set[str] = set()
        comps = []
        for node in adj:
            if node in seen:
                continue
            stack, comp = [node], []
            seen.add(node)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nxt in adj[cur]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            comps.append(comp)
        return comps