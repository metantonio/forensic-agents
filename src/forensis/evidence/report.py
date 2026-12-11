"""Generación del informe pericial (HTML autocontenido + JSON)."""
from __future__ import annotations

import html
import json
from pathlib import Path

from ..models import CaseFile

SEV_COLOR = {"critico": "#b91c1c", "alto": "#dc2626", "medio": "#d97706",
             "bajo": "#2563eb", "info": "#6b7280"}


def render_html(case: CaseFile) -> str:
    esc = html.escape
    ce = case.combined_evidence
    findings_html = []
    for f in case.findings:
        color = SEV_COLOR.get(f.severity, "#6b7280")
        stats_rows = "".join(
            f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td></tr>"
            for k, v in f.statistics.items())
        samples = ""
        if f.samples:
            rows = "".join("<tr>" + "".join(f"<td>{esc(str(v))}</td>" for v in row.values()) + "</tr>"
                           for row in f.samples[:8])
            head = "".join(f"<th>{esc(str(k))}</th>" for k in f.samples[0].keys())
            samples = (f"<details><summary>Registros de ejemplo</summary>"
                       f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></details>")
        findings_html.append(f"""
        <article class="finding" style="border-left:6px solid {color}">
          <h3>{esc(f.title)} <span class="sev" style="background:{color}">{esc(f.severity.upper())}</span></h3>
          <p class="meta">Agente: <b>{esc(f.agent)}</b> · Sujeto: <b>{esc(f.subject)}</b> · {esc(f.created_at)}</p>
          <p>{esc(f.description)}</p>
          <table class="stats"><tbody>{stats_rows}</tbody></table>
          <p class="method"><b>Metodología:</b> {esc(f.methodology)}</p>
          {samples}
        </article>""")

    conv = ce.get("convergencia_multiagente", {})
    conv_html = "".join(f"<li><b>{esc(s)}</b>: {', '.join(map(esc, ags))}</li>" for s, ags in conv.items())

    custody = case.custody
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<title>Informe pericial Forensis · {esc(case.case_id)}</title>
<style>
 body{{font-family:Georgia,serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1f2937;line-height:1.55}}
 h1{{border-bottom:3px solid #111;padding-bottom:.4rem}}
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
<h1>Informe pericial de análisis forense de datos</h1>
<p><span class="badge">Expediente {esc(case.case_id)}</span>
   <span class="badge">Tipo: {esc(case.dataset_kind)}</span>
   <span class="badge">Generado: {esc(custody.analyzed_at if custody else "")}</span></p>

<h2>1. Cadena de custodia</h2>
<table><tbody>
<tr><th>Fuente</th><td>{esc(custody.source_description if custody else "")}</td></tr>
<tr><th>SHA-256 de entrada</th><td><code>{esc(custody.input_sha256 if custody else "")}</code></td></tr>
<tr><th>Registros analizados</th><td>{custody.row_count if custody else ""}</td></tr>
<tr><th>Columnas</th><td>{esc(", ".join(custody.columns) if custody else "")}</td></tr>
<tr><th>Herramienta</th><td>Forensis {esc(custody.tool_version if custody else "")} · Python {esc(custody.python_version if custody else "")}</td></tr>
</tbody></table>
<p>El hash SHA-256 permite verificar que el análisis corresponde exactamente a los datos aportados
y que estos no han sido alterados desde su obtención.</p>

<h2>2. Resumen ejecutivo</h2>
<p>{esc(case.summary)}</p>
<table><tbody>
<tr><th>Hallazgos</th><td>{ce.get("n_findings", 0)}</td></tr>
<tr><th>Pruebas combinadas (Fisher)</th><td>{ce.get("n_p_values_combinados", 0)} p-valores → χ²={ce.get("fisher_chi2")} · p={ce.get("p_combinado")}</td></tr>
<tr><th>Grado de evidencia</th><td><b>{esc(str(ce.get("grado_evidencia")))}</b></td></tr>
<tr><th>Severidad máxima</th><td>{esc(str(ce.get("severidad_maxima")))}</td></tr>
</tbody></table>
{f'<div class="warn"><b>Advertencia metodológica:</b> {esc(ce.get("advertencia_metodologica",""))}</div>'}
{f'<h3>Convergencia multiagente</h3><ul>{conv_html}</ul>' if conv_html else ""}

<h2>3. Hallazgos detallados</h2>
{''.join(findings_html) or "<p>Sin hallazgos significativos.</p>"}

<h2>4. Alcance y limitaciones (deber de transparencia pericial)</h2>
<ul>
<li>Los p-valores cuantifican la incompatibilidad de los datos con la hipótesis nulla de
    actividad legítima espontánea; <b>no constituyen una demostración matemática de fraude</b>.</li>
<li>La fuerza probatoria real se apoya en la <b>convergencia de indicadores independientes</b>
    (temporal, estilométrica, estacional, distribucional) y en la trazabilidad de los datos.</li>
<li>Recomendado para uso judicial: perito humano que revise metodología y muestreos, y contraste
    con evidencia externa (registros de acceso, IPs, facturas).</li>
</ul>
</body></html>"""


def write_report(case: CaseFile, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / f"informe_{case.case_id}.html"
    json_path = out_dir / f"expediente_{case.case_id}.json"
    html_path.write_text(render_html(case), encoding="utf-8")
    json_path.write_text(case.to_json(), encoding="utf-8")
    return {"html": html_path, "json": json_path}