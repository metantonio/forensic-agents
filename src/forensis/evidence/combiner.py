"""Combinación de evidencia estadística entre agentes independientes."""
from __future__ import annotations

import numpy as np

from ..models import Finding, CaseFile
from ..agents.utils import fisher_combine, grade_evidence


def combine(case: CaseFile) -> dict:
    """Combina los p-valores de todos los hallazgos en una medida agregada.

    Nota pericial: la combinación de Fisher asume independencia entre pruebas;
    por eso se reporta también el número de indicios convergentes independientes
    (agentes distintos que apuntan al mismo sujeto/patrón).
    """
    p_values = []
    for f in case.findings:
        for key in ("p_ks", "p_burst", "p_binomial", "p_poisson", "p_permutacion",
                    "p_benford", "p"):
            v = f.statistics.get(key)
            if v is not None and np.isfinite(float(v)):
                p_values.append(float(v))
                break
    chi2, p_combined = fisher_combine(p_values)

    # convergencia: sujeto evaluado por varios agentes distintos
    subjects: dict[str, set] = {}
    for f in case.findings:
        subjects.setdefault(f.subject, set()).add(f.agent)
    convergent = {s: sorted(ags) for s, ags in subjects.items() if len(ags) >= 2}

    severity_rank = {"critico": 5, "alto": 4, "medio": 3, "bajo": 2, "info": 1}
    max_sev = max((severity_rank.get(f.severity, 1) for f in case.findings), default=0)

    return {
        "n_findings": len(case.findings),
        "n_p_values_combinados": len(p_values),
        "fisher_chi2": None if not np.isfinite(chi2) else round(chi2, 2),
        "p_combinado": None if not np.isfinite(p_combined) else float(f"{p_combined:.3e}"),
        "grado_evidencia": grade_evidence(p_combined) if np.isfinite(p_combined) else "sin evidencia",
        "severidad_maxima": {v: k for k, v in severity_rank.items()}.get(max_sev, "ninguna"),
        "convergencia_multiagente": convergent,
        "advertencia_metodologica": (
            "La prueba combinada de Fisher supone independencia entre pruebas; los hallazgos "
            "correlacionados no se suman linealmente. Para valor pericial debe considerarse cada "
            "indicador por separado y su convergencia cualitativa, no solo el p-valor agregado."
        ),
        "methodological_warning_en": (
            "Fisher's combined probability test assumes independence across tests; correlated "
            "findings do not add up linearly. For forensic value, each indicator and their "
            "qualitative convergence must be evaluated individually, not solely the aggregate p-value."
        ),
    }