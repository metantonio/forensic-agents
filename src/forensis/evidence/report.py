"""Generación del informe pericial (HTML autocontenido en ES/EN + JSON)."""
from __future__ import annotations

import html
from pathlib import Path

from ..models import CaseFile

SEV_COLOR = {"critico": "#b91c1c", "alto": "#dc2626", "medio": "#d97706",
             "bajo": "#2563eb", "info": "#6b7280"}

SEV_LABELS_EN = {
    "critico": "critical",
    "alto": "high",
    "medio": "medium",
    "bajo": "low",
    "info": "info",
    "ninguna": "none",
}

GRADE_LABELS_EN = {
    "muy fuerte": "very strong",
    "fuerte": "strong",
    "moderada": "moderate",
    "insuficiente": "insufficient",
    "sin evidencia": "no evidence",
}

STAT_LABELS_EN = {
    "n_comentarios": "comment_count",
    "intervalo_medio_seg": "mean_interval_sec",
    "coef_variacion_intervalos": "interval_cv",
    "ks_pvalor": "ks_p_value",
    "rafagas": "bursts",
    "tasa_mediana_dataset_com_h": "dataset_median_rate_per_h",
    "cuentas": "accounts",
    "similitud_media_interna": "mean_internal_similarity",
    "pares_sospechosos": "suspicious_pairs",
    "p_permutacion": "p_permutation",
    "n_permutaciones": "n_permutations",
    "perfil": "profile",
    "reseñas_total": "total_reviews",
    "fuera_de_temporada": "off_season_reviews",
    "esperado_poisson": "expected_poisson",
    "meses_plausibles": "plausible_months",
    "meses_observados": "observed_months",
    "mes_pico": "peak_month",
    "conteo": "count",
    "distribución_mensual": "monthly_distribution",
    "media": "mean",
    "varianza": "variance",
    "proporcion_extremos": "extreme_share",
    "distribución": "distribution",
    "nocturnos": "night_records",
    "proporcion": "share",
    "esperado": "expected",
    "proporcion_nocturna": "night_share",
    "top_repeticiones": "top_repetitions",
    "proporcion_redondos": "round_share",
    "intervalo_medio_dias": "mean_interval_days",
    "coef_variacion": "coeff_of_variation",
    "diferencia_absoluta": "absolute_difference",
    "volumen_total": "total_volume",
    "porcentaje": "percentage",
}

SUBJECT_LABELS_EN = {
    "importes_duplicados": "duplicate_amounts",
    "cifras_redondas": "round_amounts",
    "ley_benford_importes": "benford_amounts",
    "cuadre_global": "global_balance",
    "saldos_negativos": "negative_balances",
    "distribución_de_votos": "vote_distribution",
    "sintesis_llm": "llm_synthesis",
}

SUBJECT_PREFIXES_EN = {
    "proveedor:": "vendor:",
    "empleado:": "employee:",
    "perfil:": "profile:",
    "columna:": "column:",
}

COPY = {
    "es": {
        "html_lang": "es",
        "doc_title": "Informe pericial Forensis",
        "h1": "Informe pericial de análisis forense de datos",
        "case": "Expediente",
        "type": "Tipo",
        "generated": "Generado",
        "s1_title": "1. Cadena de custodia",
        "source": "Fuente",
        "sha256": "SHA-256 de entrada",
        "records": "Registros analizados",
        "columns": "Columnas",
        "tool": "Herramienta",
        "sha_note": (
            "El hash SHA-256 permite verificar que el análisis corresponde exactamente "
            "a los datos aportados y que estos no han sido alterados desde su obtención."
        ),
        "s2_title": "2. Resumen ejecutivo",
        "findings": "Hallazgos",
        "combined_tests": "Pruebas combinadas (Fisher)",
        "p_values_unit": "p-valores",
        "evidence_grade": "Grado de evidencia",
        "max_severity": "Severidad máxima",
        "method_warning_label": "Advertencia metodológica:",
        "convergence": "Convergencia multiagente",
        "s3_title": "3. Hallazgos detallados",
        "no_findings": "Sin hallazgos significativos.",
        "agent": "Agente",
        "subject": "Sujeto",
        "methodology": "Metodología:",
        "samples": "Registros de ejemplo",
        "s4_title": "4. Alcance y limitaciones (deber de transparencia pericial)",
        "s4_items": [
            (
                "Los p-valores cuantifican la incompatibilidad de los datos con la hipótesis nula de "
                "actividad legítima espontánea; <b>no constituyen una demostración matemática de fraude</b>."
            ),
            (
                "La fuerza probatoria real se apoya en la <b>convergencia de indicadores independientes</b> "
                "(temporal, estilométrica, estacional, distribucional) y en la trazabilidad de los datos."
            ),
            (
                "Recomendado para uso judicial: perito humano que revise metodología y muestreos, y contraste "
                "con evidencia externa (registros de acceso, IPs, facturas)."
            ),
        ],
    },
    "en": {
        "html_lang": "en",
        "doc_title": "Forensis Forensic Report",
        "h1": "Forensic Data Analysis Expert Report",
        "case": "Case",
        "type": "Type",
        "generated": "Generated",
        "s1_title": "1. Chain of Custody",
        "source": "Source",
        "sha256": "Input SHA-256",
        "records": "Records analyzed",
        "columns": "Columns",
        "tool": "Tool",
        "sha_note": (
            "The SHA-256 hash verifies that this analysis corresponds exactly to the "
            "submitted dataset and that it has not been altered since acquisition."
        ),
        "s2_title": "2. Executive Summary",
        "findings": "Findings",
        "combined_tests": "Combined tests (Fisher)",
        "p_values_unit": "p-values",
        "evidence_grade": "Evidence grade",
        "max_severity": "Maximum severity",
        "method_warning_label": "Methodological caveat:",
        "convergence": "Multi-agent convergence",
        "s3_title": "3. Detailed Findings",
        "no_findings": "No significant findings.",
        "agent": "Agent",
        "subject": "Subject",
        "methodology": "Methodology:",
        "samples": "Sample records",
        "s4_title": "4. Scope and Limitations (Forensic Transparency Duty)",
        "s4_items": [
            (
                "p-values quantify the incompatibility of the data with the null hypothesis of "
                "spontaneous legitimate activity; <b>they do not constitute mathematical proof of fraud</b>."
            ),
            (
                "Real evidentiary strength rests on the <b>convergence of independent indicators</b> "
                "(temporal, stylometric, seasonal, distributional) and on data traceability."
            ),
            (
                "Recommended for litigation use: a human forensic expert should review methodology and "
                "samples, and corroborate findings with external evidence (access logs, IPs, invoices)."
            ),
        ],
    },
}


def _localize_subject(subject: str, lang: str) -> str:
    if lang != "en":
        return subject
    if subject in SUBJECT_LABELS_EN:
        return SUBJECT_LABELS_EN[subject]
    for pref_es, pref_en in SUBJECT_PREFIXES_EN.items():
        if subject.startswith(pref_es):
            return pref_en + subject[len(pref_es):]
    return subject


def _localize_stat_key(key: str, lang: str) -> str:
    if lang != "en":
        return key
    return STAT_LABELS_EN.get(key, key)


def render_html(case: CaseFile, lang: str = "es") -> str:
    lang = "en" if str(lang).lower().startswith("en") else "es"
    t = COPY[lang]
    esc = html.escape
    ce = case.combined_evidence

    findings_html = []
    for f in case.findings:
        color = SEV_COLOR.get(f.severity, "#6b7280")
        sev_label = SEV_LABELS_EN.get(f.severity, f.severity) if lang == "en" else f.severity
        title = f.localized("title", lang)
        description = f.localized("description", lang)
        methodology = f.localized("methodology", lang)
        subject = _localize_subject(f.subject, lang)

        stats_rows = "".join(
            f"<tr><td>{esc(_localize_stat_key(str(k), lang))}</td><td>{esc(str(v))}</td></tr>"
            for k, v in f.statistics.items())
        samples = ""
        if f.samples:
            rows = "".join("<tr>" + "".join(f"<td>{esc(str(v))}</td>" for v in row.values()) + "</tr>"
                           for row in f.samples[:8])
            head = "".join(f"<th>{esc(str(k))}</th>" for k in f.samples[0].keys())
            samples = (f"<details><summary>{esc(t['samples'])}</summary>"
                       f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></details>")
        findings_html.append(f"""
        <article class="finding" style="border-left:6px solid {color}">
          <h3>{esc(title)} <span class="sev" style="background:{color}">{esc(sev_label.upper())}</span></h3>
          <p class="meta">{esc(t['agent'])}: <b>{esc(f.agent)}</b> · {esc(t['subject'])}: <b>{esc(subject)}</b> · {esc(f.created_at)}</p>
          <p>{esc(description)}</p>
          <table class="stats"><tbody>{stats_rows}</tbody></table>
          <p class="method"><b>{esc(t['methodology'])}</b> {esc(methodology)}</p>
          {samples}
        </article>""")

    conv = ce.get("convergencia_multiagente", {})
    conv_html = "".join(
        f"<li><b>{esc(_localize_subject(s, lang))}</b>: {', '.join(map(esc, ags))}</li>"
        for s, ags in conv.items()
    )

    grade_raw = str(ce.get("grado_evidencia", ""))
    grade_display = GRADE_LABELS_EN.get(grade_raw, grade_raw) if lang == "en" else grade_raw
    max_sev_raw = str(ce.get("severidad_maxima", ""))
    max_sev_display = SEV_LABELS_EN.get(max_sev_raw, max_sev_raw) if lang == "en" else max_sev_raw
    summary_text = (case.summary_en or case.summary) if lang == "en" else case.summary
    warning_text = (
        ce.get("methodological_warning_en") or ce.get("advertencia_metodologica", "")
        if lang == "en" else ce.get("advertencia_metodologica", "")
    )

    es_file = f"informe_{case.case_id}.html"
    en_file = f"informe_{case.case_id}_en.html"
    lang_switch = (
        f'<div class="lang-switch">🌐 <b>Español</b> | <a href="{esc(en_file)}">English</a></div>'
        if lang == "es"
        else f'<div class="lang-switch">🌐 <a href="{esc(es_file)}">Español</a> | <b>English</b></div>'
    )

    limitations_html = "".join(f"<li>{item}</li>" for item in t["s4_items"])

    custody = case.custody
    return f"""<!doctype html>
<html lang="{t['html_lang']}"><head><meta charset="utf-8">
<title>{esc(t['doc_title'])} · {esc(case.case_id)}</title>
<style>
 body{{font-family:Georgia,serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1f2937;line-height:1.55}}
 .lang-switch{{text-align:right;font-family:system-ui,sans-serif;font-size:.85rem;margin-bottom:.5rem;color:#4b5563}}
 .lang-switch a{{color:#2563eb;text-decoration:none}} .lang-switch a:hover{{text-decoration:underline}}
 h1{{border-bottom:3px solid #111;padding-bottom:.4rem;margin-top:.2rem}}
 .finding{{background:#f9fafb;padding:1rem 1.2rem;margin:1.2rem 0;border-radius:6px}}
 .sev{{color:#fff;font-size:.7rem;padding:.15rem .5rem;border-radius:10px;vertical-align:middle}}
 table{{border-collapse:collapse;width:100%;margin:.5rem 0;font-size:.85rem}}
 th,td{{border:1px solid #d1d5db;padding:.3rem .55rem;text-align:left}}
 th{{background:#e5e7eb}}
 .meta{{color:#4b5563;font-size:.85rem}}
 .method{{font-size:.85rem;color:#374151}}
 .badge{{display:inline-block;background:#111827;color:#fff;padding:.2rem .6rem;border-radius:4px;margin-right:.4rem}}
 .warn{{background:#fef3c7;border:1px solid #f59e0b;padding:.8rem 1rem;border-radius:6px;font-size:.9rem}}
 details{{margin:.5rem 0}} summary{{cursor:pointer;color:#2563eb}}
</style></head><body>
{lang_switch}
<h1>{esc(t['h1'])}</h1>
<p><span class="badge">{esc(t['case'])} {esc(case.case_id)}</span>
   <span class="badge">{esc(t['type'])}: {esc(case.dataset_kind)}</span>
   <span class="badge">{esc(t['generated'])}: {esc(custody.analyzed_at if custody else "")}</span></p>

<h2>{esc(t['s1_title'])}</h2>
<table><tbody>
<tr><th>{esc(t['source'])}</th><td>{esc(custody.source_description if custody else "")}</td></tr>
<tr><th>{esc(t['sha256'])}</th><td><code>{esc(custody.input_sha256 if custody else "")}</code></td></tr>
<tr><th>{esc(t['records'])}</th><td>{custody.row_count if custody else ""}</td></tr>
<tr><th>{esc(t['columns'])}</th><td>{esc(", ".join(custody.columns) if custody else "")}</td></tr>
<tr><th>{esc(t['tool'])}</th><td>Forensis {esc(custody.tool_version if custody else "")} · Python {esc(custody.python_version if custody else "")}</td></tr>
</tbody></table>
<p>{esc(t['sha_note'])}</p>

<h2>{esc(t['s2_title'])}</h2>
<p>{esc(summary_text)}</p>
<table><tbody>
<tr><th>{esc(t['findings'])}</th><td>{ce.get("n_findings", 0)}</td></tr>
<tr><th>{esc(t['combined_tests'])}</th><td>{ce.get("n_p_values_combinados", 0)} {esc(t['p_values_unit'])} → χ²={ce.get("fisher_chi2")} · p={ce.get("p_combinado")}</td></tr>
<tr><th>{esc(t['evidence_grade'])}</th><td><b>{esc(grade_display)}</b></td></tr>
<tr><th>{esc(t['max_severity'])}</th><td>{esc(max_sev_display)}</td></tr>
</tbody></table>
{f'<div class="warn"><b>{esc(t["method_warning_label"])}</b> {esc(warning_text)}</div>'}
{f'<h3>{esc(t["convergence"])}</h3><ul>{conv_html}</ul>' if conv_html else ""}

<h2>{esc(t['s3_title'])}</h2>
{''.join(findings_html) or f"<p>{esc(t['no_findings'])}</p>"}

<h2>{esc(t['s4_title'])}</h2>
<ul>
{limitations_html}
</ul>
</body></html>"""


def write_report(case: CaseFile, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / f"informe_{case.case_id}.html"
    html_en_path = out_dir / f"informe_{case.case_id}_en.html"
    json_path = out_dir / f"expediente_{case.case_id}.json"
    html_path.write_text(render_html(case, lang="es"), encoding="utf-8")
    html_en_path.write_text(render_html(case, lang="en"), encoding="utf-8")
    json_path.write_text(case.to_json(), encoding="utf-8")
    return {"html": html_path, "html_en": html_en_path, "json": json_path}
