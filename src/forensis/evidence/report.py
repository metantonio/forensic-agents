"""Generación del informe pericial (HTML autocontenido en ES/EN + JSON)."""
from __future__ import annotations

import html
import json
import re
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
        "explain_btn": "✨ Explicar con LLM",
        "explain_loading": "Consultando al LLM…",
        "explain_heading": "Explicación del LLM",
        "explain_offline": "Abre este informe desde el servidor Forensis (http://127.0.0.1:8000) para usar la explicación con LLM.",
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
        "explain_btn": "✨ Explain with LLM",
        "explain_loading": "Querying LLM…",
        "explain_heading": "LLM Explanation",
        "explain_offline": "Open this report from the Forensis web server (http://127.0.0.1:8000) to use LLM explanations.",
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


def _md_inline(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    return s


def _split_md_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_md_table_sep(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = _split_md_row(s)
    return bool(cells) and all(bool(re.fullmatch(r":?-{3,}:?", c)) for c in cells)


def render_markdown_html(raw: str) -> str:
    """Convierte Markdown (tablas GFM, encabezados, listas, citas, código, énfasis) a HTML seguro."""
    text = str(raw or "").strip()
    if not text:
        return ""
    lines = text.splitlines()
    out: list[str] = []
    in_ul = False
    in_ol = False
    in_code = False
    code_buf: list[str] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    i = 0
    while i < len(lines):
        line = lines[i]
        tr = line.strip()

        if tr.startswith("```"):
            close_lists()
            if not in_code:
                in_code = True
                code_buf = []
            else:
                out.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
                in_code = False
            i += 1
            continue

        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if not tr:
            close_lists()
            i += 1
            continue

        # Tabla GFM: fila de cabecera + fila separadora |---|---|
        if "|" in tr and i + 1 < len(lines) and _is_md_table_sep(lines[i + 1]):
            close_lists()
            headers = _split_md_row(tr)
            i += 2
            body_rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                body_rows.append(_split_md_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{_md_inline(h)}</th>" for h in headers)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{_md_inline(c)}</td>" for c in row) + "</tr>"
                for row in body_rows
            )
            out.append(f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>")
            continue

        if re.fullmatch(r"[-*_]{3,}", tr):
            close_lists()
            out.append("<hr>")
            i += 1
            continue

        hm = re.match(r"^(#{1,4})\s+(.*)$", tr)
        if hm:
            close_lists()
            out.append(f"<h4>{_md_inline(hm.group(2))}</h4>")
            i += 1
            continue

        bm = re.match(r"^>\s?(.*)$", tr)
        if bm:
            close_lists()
            out.append(f"<blockquote>{_md_inline(bm.group(1))}</blockquote>")
            i += 1
            continue

        um = re.match(r"^[-*•]\s+(.*)$", tr)
        if um:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_md_inline(um.group(1))}</li>")
            i += 1
            continue

        om = re.match(r"^\d+[.)]\s+(.*)$", tr)
        if om:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_md_inline(om.group(1))}</li>")
            i += 1
            continue

        close_lists()
        out.append(f"<p>{_md_inline(tr)}</p>")
        i += 1

    if in_code:
        out.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
    close_lists()
    return f'<div class="md">{"".join(out)}</div>'


def render_html(case: CaseFile, lang: str = "es") -> str:
    lang = "en" if str(lang).lower().startswith("en") else "es"
    t = COPY[lang]
    esc = html.escape
    ce = case.combined_evidence
    custody = case.custody

    sections_data: dict[str, dict] = {
        "custody": {
            "title": t["s1_title"],
            "payload": custody.to_dict() if custody else {},
        },
        "summary": {
            "title": t["s2_title"],
            "payload": {
                "dataset_kind": case.dataset_kind,
                "summary": (case.summary_en or case.summary) if lang == "en" else case.summary,
                "combined_evidence": ce,
            },
        },
        "findings_overview": {
            "title": t["s3_title"],
            "payload": {
                "dataset_kind": case.dataset_kind,
                "n_findings": len(case.findings),
                "findings": [
                    {
                        "agent": f.agent,
                        "subject": _localize_subject(f.subject, lang),
                        "severity": SEV_LABELS_EN.get(f.severity, f.severity) if lang == "en" else f.severity,
                        "title": f.localized("title", lang),
                        "description": f.localized("description", lang),
                        "methodology": f.localized("methodology", lang),
                        "statistics": f.statistics,
                    }
                    for f in case.findings[:12]
                ],
            },
        },
        "limitations": {
            "title": t["s4_title"],
            "payload": {
                "dataset_kind": case.dataset_kind,
                "combined_evidence": ce,
                "note": "Explain forensic limitations of p-values, Fisher's independence assumption, and legal evidentiary weight.",
            },
        },
    }

    findings_html = []
    for idx, f in enumerate(case.findings):
        color = SEV_COLOR.get(f.severity, "#6b7280")
        sev_label = SEV_LABELS_EN.get(f.severity, f.severity) if lang == "en" else f.severity
        title = f.localized("title", lang)
        description = f.localized("description", lang)
        methodology = f.localized("methodology", lang)
        subject = _localize_subject(f.subject, lang)
        sec_key = f"finding_{idx}"
        sections_data[sec_key] = {
            "title": f"{title} ({f.agent} · {subject})",
            "payload": {
                "agent": f.agent,
                "subject": subject,
                "severity": sev_label,
                "title": title,
                "description": description,
                "methodology": methodology,
                "statistics": f.statistics,
                "samples": f.samples[:5],
            },
        }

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
        desc_html = render_markdown_html(description)
        findings_html.append(f"""
        <article class="finding" style="border-left:6px solid {color}">
          <div class="sec-head">
            <h3>{esc(title)} <span class="sev" style="background:{color}">{esc(sev_label.upper())}</span></h3>
            <button type="button" class="llm-btn" data-explain="{esc(sec_key)}">{esc(t['explain_btn'])}</button>
          </div>
          <p class="meta">{esc(t['agent'])}: <b>{esc(f.agent)}</b> · {esc(t['subject'])}: <b>{esc(subject)}</b> · {esc(f.created_at)}</p>
          {desc_html}
          <table class="stats"><tbody>{stats_rows}</tbody></table>
          <p class="method"><b>{esc(t['methodology'])}</b> {esc(methodology)}</p>
          {samples}
          <div class="llm-slot" id="slot-{esc(sec_key)}"></div>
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
    sections_json = json.dumps(sections_data, ensure_ascii=False, default=str).replace("</", "<\\/")
    ui_strings_json = json.dumps({
        "lang": lang,
        "loading": t["explain_loading"],
        "heading": t["explain_heading"],
        "offline": t["explain_offline"],
    }, ensure_ascii=False)

    return f"""<!doctype html>
<html lang="{t['html_lang']}"><head><meta charset="utf-8">
<title>{esc(t['doc_title'])} · {esc(case.case_id)}</title>
<style>
 body{{font-family:Georgia,serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1f2937;line-height:1.55}}
 .lang-switch{{text-align:right;font-family:system-ui,sans-serif;font-size:.85rem;margin-bottom:.5rem;color:#4b5563}}
 .lang-switch a{{color:#2563eb;text-decoration:none}} .lang-switch a:hover{{text-decoration:underline}}
 h1{{border-bottom:3px solid #111;padding-bottom:.4rem;margin-top:.2rem}}
 .sec-head{{display:flex;justify-content:space-between;align-items:center;gap:.8rem;flex-wrap:wrap}}
 .sec-head h2,.sec-head h3{{margin:.6rem 0 .35rem}}
 .llm-btn{{font-family:system-ui,sans-serif;font-size:.78rem;font-weight:600;padding:.32rem .7rem;border-radius:6px;border:1px solid #2563eb;background:#eff6ff;color:#1d4ed8;cursor:pointer;white-space:nowrap}}
 .llm-btn:hover{{background:#dbeafe}}
 .llm-btn:disabled{{opacity:.55;cursor:wait}}
 .llm-slot{{margin:.6rem 0 1rem}}
 .llm-loading{{display:flex;align-items:center;gap:.65rem;font-family:system-ui,sans-serif;font-size:.85rem;background:#eff6ff;border:1px solid #93c5fd;color:#1e40af;padding:.65rem .9rem;border-radius:6px}}
 .spin{{width:16px;height:16px;border:2.5px solid #bfdbfe;border-top-color:#2563eb;border-radius:50%;animation:spin .8s linear infinite;flex:0 0 auto}}
 @keyframes spin{{to{{transform:rotate(360deg)}}}}
 .llm-explain-box{{font-family:system-ui,sans-serif;font-size:.9rem;background:#f8fafc;border:1px solid #94a3b8;border-left:5px solid #2563eb;border-radius:6px;padding:.85rem 1.05rem;margin:.5rem 0}}
 .llm-explain-head{{display:flex;justify-content:space-between;align-items:center;font-size:.8rem;color:#475569;margin-bottom:.4rem;padding-bottom:.35rem;border-bottom:1px solid #e2e8f0}}
 .llm-explain-err{{font-family:system-ui,sans-serif;font-size:.85rem;background:#fef2f2;border:1px solid #fca5a5;color:#991b1b;padding:.65rem .9rem;border-radius:6px}}
 .md p{{margin:.35rem 0}} .md ul,.md ol{{margin:.35rem 0 .45rem 1.3rem;padding:0}} .md li{{margin:.2rem 0}}
 .md h4{{margin:.65rem 0 .25rem;color:#1e3a8a;font-size:.95rem}} .md code{{background:#e2e8f0;padding:.1rem .3rem;border-radius:4px;font-size:.83rem}}
 .md pre{{background:#0f172a;color:#e2e8f0;padding:.65rem .8rem;border-radius:6px;overflow-x:auto;font-size:.8rem}}
 .md pre code{{background:transparent;padding:0;color:inherit}}
 .md blockquote{{margin:.45rem 0;padding:.35rem .8rem;border-left:4px solid #94a3b8;background:#f1f5f9;color:#334155}}
 .md hr{{border:none;border-top:1px solid #cbd5e1;margin:.7rem 0}}
 .md table{{background:#fff}}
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
 @media print{{.llm-btn,.lang-switch{{display:none}}}}
</style></head><body>
{lang_switch}
<h1>{esc(t['h1'])}</h1>
<p><span class="badge">{esc(t['case'])} {esc(case.case_id)}</span>
   <span class="badge">{esc(t['type'])}: {esc(case.dataset_kind)}</span>
   <span class="badge">{esc(t['generated'])}: {esc(custody.analyzed_at if custody else "")}</span></p>

<div class="sec-head">
  <h2>{esc(t['s1_title'])}</h2>
  <button type="button" class="llm-btn" data-explain="custody">{esc(t['explain_btn'])}</button>
</div>
<table><tbody>
<tr><th>{esc(t['source'])}</th><td>{esc(custody.source_description if custody else "")}</td></tr>
<tr><th>{esc(t['sha256'])}</th><td><code>{esc(custody.input_sha256 if custody else "")}</code></td></tr>
<tr><th>{esc(t['records'])}</th><td>{custody.row_count if custody else ""}</td></tr>
<tr><th>{esc(t['columns'])}</th><td>{esc(", ".join(custody.columns) if custody else "")}</td></tr>
<tr><th>{esc(t['tool'])}</th><td>Forensis {esc(custody.tool_version if custody else "")} · Python {esc(custody.python_version if custody else "")}</td></tr>
</tbody></table>
<p>{esc(t['sha_note'])}</p>
<div class="llm-slot" id="slot-custody"></div>

<div class="sec-head">
  <h2>{esc(t['s2_title'])}</h2>
  <button type="button" class="llm-btn" data-explain="summary">{esc(t['explain_btn'])}</button>
</div>
<p>{esc(summary_text)}</p>
<table><tbody>
<tr><th>{esc(t['findings'])}</th><td>{ce.get("n_findings", 0)}</td></tr>
<tr><th>{esc(t['combined_tests'])}</th><td>{ce.get("n_p_values_combinados", 0)} {esc(t['p_values_unit'])} → χ²={ce.get("fisher_chi2")} · p={ce.get("p_combinado")}</td></tr>
<tr><th>{esc(t['evidence_grade'])}</th><td><b>{esc(grade_display)}</b></td></tr>
<tr><th>{esc(t['max_severity'])}</th><td>{esc(max_sev_display)}</td></tr>
</tbody></table>
{f'<div class="warn"><b>{esc(t["method_warning_label"])}</b> {esc(warning_text)}</div>'}
{f'<h3>{esc(t["convergence"])}</h3><ul>{conv_html}</ul>' if conv_html else ""}
<div class="llm-slot" id="slot-summary"></div>

<div class="sec-head">
  <h2>{esc(t['s3_title'])}</h2>
  <button type="button" class="llm-btn" data-explain="findings_overview">{esc(t['explain_btn'])}</button>
</div>
<div class="llm-slot" id="slot-findings_overview"></div>
{''.join(findings_html) or f"<p>{esc(t['no_findings'])}</p>"}

<div class="sec-head">
  <h2>{esc(t['s4_title'])}</h2>
  <button type="button" class="llm-btn" data-explain="limitations">{esc(t['explain_btn'])}</button>
</div>
<ul>
{limitations_html}
</ul>
<div class="llm-slot" id="slot-limitations"></div>

<script id="forensis-sections" type="application/json">{sections_json}</script>
<script>
(function(){{
  const UI = {ui_strings_json};
  const SECTIONS = JSON.parse(document.getElementById("forensis-sections").textContent || "{{}}");
  function esc(s){{return String(s??"").replace(/[&<>"]/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]))}}
  function splitRow(line){{
    let s = line.trim();
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|")) s = s.slice(0, -1);
    return s.split("|").map(c => c.trim());
  }}
  function isTableSep(line){{
    const s = line.trim();
    if (!s.includes("|")) return false;
    const cells = splitRow(s);
    return cells.length > 0 && cells.every(c => /^:?-{3,}:?$/.test(c));
  }}
  function renderMd(raw){{
    const text = String(raw ?? "").trim();
    if (!text) return "";
    const inline = (line) => esc(line)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>")
      .replace(/\\*([^*]+)\\*/g, "<em>$1</em>");
    const lines = text.split(/\\r?\\n/);
    let out = "", inUl = false, inOl = false, inCode = false, codeBuf = [];
    const close = () => {{ if (inUl){{out+="</ul>";inUl=false}} if (inOl){{out+="</ol>";inOl=false}} }};
    for (let i = 0; i < lines.length; i++){{
      const line = lines[i];
      const tr = line.trim();
      if (tr.startsWith("```")){{
        close();
        if (!inCode){{ inCode = true; codeBuf = []; }}
        else {{ out += "<pre><code>"+esc(codeBuf.join("\\n"))+"</code></pre>"; inCode = false; }}
        continue;
      }}
      if (inCode){{ codeBuf.push(line); continue; }}
      if (!tr){{ close(); continue; }}
      if (tr.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])){{
        close();
        const headers = splitRow(tr);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim() && lines[i].includes("|")){{
          rows.push(splitRow(lines[i]));
          i += 1;
        }}
        i -= 1;
        out += "<table><thead><tr>"+headers.map(h => "<th>"+inline(h)+"</th>").join("")+"</tr></thead><tbody>"
          + rows.map(r => "<tr>"+r.map(c => "<td>"+inline(c)+"</td>").join("")+"</tr>").join("")
          + "</tbody></table>";
        continue;
      }}
      if (/^[-*_]{{3,}}$/.test(tr)){{ close(); out += "<hr>"; continue; }}
      const hm = tr.match(/^(#{{1,4}})\\s+(.*)$/);
      if (hm){{ close(); out += "<h4>"+inline(hm[2])+"</h4>"; continue; }}
      const bm = tr.match(/^>\\s?(.*)$/);
      if (bm){{ close(); out += "<blockquote>"+inline(bm[1])+"</blockquote>"; continue; }}
      const um = tr.match(/^[-*•]\\s+(.*)$/);
      if (um){{ if (inOl){{out+="</ol>";inOl=false}} if (!inUl){{out+="<ul>";inUl=true}} out+="<li>"+inline(um[1])+"</li>"; continue; }}
      const om = tr.match(/^\\d+[.)]\\s+(.*)$/);
      if (om){{ if (inUl){{out+="</ul>";inUl=false}} if (!inOl){{out+="<ol>";inOl=true}} out+="<li>"+inline(om[1])+"</li>"; continue; }}
      close(); out += "<p>"+inline(tr)+"</p>";
    }}
    if (inCode) out += "<pre><code>"+esc(codeBuf.join("\\n"))+"</code></pre>";
    close();
    return '<div class="md">'+out+'</div>';
  }}
  function savedLlm(){{
    try {{ return JSON.parse(localStorage.getItem("forensis_llm_config") || "{{}}"); }}
    catch(_) {{ return {{}}; }}
  }}
  document.querySelectorAll("button[data-explain]").forEach(btn => {{
    btn.addEventListener("click", async () => {{
      const key = btn.getAttribute("data-explain");
      const sec = SECTIONS[key];
      const slot = document.getElementById("slot-" + key);
      if (!sec || !slot) return;
      if (location.protocol === "file:"){{
        slot.innerHTML = '<div class="llm-explain-err">' + esc(UI.offline) + '</div>';
        return;
      }}
      btn.disabled = true;
      let secs = 0;
      const drawLoad = () => {{
        slot.innerHTML = '<div class="llm-loading"><div class="spin"></div><span>' + esc(UI.loading) + ' (' + secs + 's)</span></div>';
      }};
      drawLoad();
      const timer = setInterval(() => {{ secs += 1; drawLoad(); }}, 1000);
      try {{
        const r = await fetch("/api/llm/explain-section", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            section_id: key,
            section_title: sec.title,
            section_payload: sec.payload,
            lang: UI.lang,
            llm: savedLlm(),
          }}),
        }});
        if (!r.ok){{
          const e = await r.json().catch(() => ({{ detail: r.statusText }}));
          slot.innerHTML = '<div class="llm-explain-err">Error: ' + esc(e.detail || r.status) + '</div>';
          return;
        }}
        const data = await r.json();
        slot.innerHTML =
          '<div class="llm-explain-box">' +
            '<div class="llm-explain-head"><b>' + esc(UI.heading) + '</b><span>' + esc(data.provider) + ' · ' + esc(data.model) + '</span></div>' +
            renderMd(data.explanation) +
          '</div>';
      }} catch(err) {{
        slot.innerHTML = '<div class="llm-explain-err">Error: ' + esc(err) + '</div>';
      }} finally {{
        clearInterval(timer);
        btn.disabled = false;
      }}
    }});
  }});
}})();
</script>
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
