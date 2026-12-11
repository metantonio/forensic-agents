"""Pruebas básicas de los agentes con datos sintéticos."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from forensis.orchestrator import analyze, detect_kind  # noqa: E402
from forensis.agents.review_bots import BotTimingAgent  # noqa: E402
from forensis.agents.utils import fisher_combine, benford_chi2  # noqa: E402
from forensis.evidence.report import render_html, write_report  # noqa: E402


def _bot_reviews_df() -> pd.DataFrame:
    t0 = datetime(2025, 3, 10, 2, 0)
    rows = [{"user_id": "bot", "text": f"genial {i}", "timestamp": (t0 + timedelta(seconds=60 * i)).isoformat(),
             "rating": 5, "business_id": "b1"} for i in range(60)]
    rows += [{"user_id": f"h{i}", "text": f"normal {i} algo distinto", "timestamp": (t0 + timedelta(days=i * 3)).isoformat(),
              "rating": 4, "business_id": "b1"} for i in range(30)]
    return pd.DataFrame(rows)


def test_detect_kind():
    df = _bot_reviews_df()
    assert detect_kind(df) == "reviews"
    acct = pd.DataFrame({"timestamp": ["2025-01-01"], "vendor": ["v"], "amount": [10.0],
                         "debit": [10.0], "credit": [0.0]})
    assert detect_kind(acct) == "accounting"


def test_bot_timing_detects_bursts():
    df = _bot_reviews_df()
    findings = BotTimingAgent().run(df, "test")
    assert any(f.subject == "bot" for f in findings), "no detectó al bot"


def test_fisher_combine():
    chi2, p = fisher_combine([0.001, 0.001, 0.001])
    assert chi2 > 0 and 0 < p < 0.001


def test_benford_on_synthetic_fabricated():
    import numpy as np
    rng = np.random.default_rng(1)
    fabricated = rng.uniform(1000, 9999, 5000).round(2)  # uniforme: viola Benford
    chi2, p = benford_chi2(pd.Series(fabricated))
    assert p < 0.001


def test_full_pipeline_reviews():
    df = _bot_reviews_df()
    case = analyze(df, source_description="test", kind="reviews")
    assert case.findings is not None
    assert case.combined_evidence["n_findings"] >= 0
    assert case.custody is not None and case.custody.row_count == len(df)


def test_bilingual_html_reports():
    import tempfile
    df = _bot_reviews_df()
    case = analyze(df, source_description="test.csv", kind="reviews")
    html_es = render_html(case, lang="es")
    html_en = render_html(case, lang="en")
    assert '<html lang="es">' in html_es
    assert '<html lang="en">' in html_en
    assert "Informe pericial de análisis forense de datos" in html_es
    assert "Forensic Data Analysis Expert Report" in html_en
    assert "Bot-like activity" in html_en
    assert f"informe_{case.case_id}_en.html" in html_es
    assert f"informe_{case.case_id}.html" in html_en

    with tempfile.TemporaryDirectory() as tmp:
        paths = write_report(case, Path(tmp))
        assert paths["html"].exists()
        assert paths["html_en"].exists()
        assert paths["json"].exists()


def test_strict_json_serialization_no_nan():
    import json
    from forensis.orchestrator import analyze_file

    root = Path(__file__).resolve().parents[1]
    for name in ("demo_reviews.csv", "demo_accounting.csv"):
        p = root / "data" / name
        if p.exists():
            case = analyze_file(p)
            payload = json.dumps(case.to_dict(), allow_nan=False)
            assert case.case_id in payload


def test_column_mapping_and_semicolon_csv():
    import tempfile
    from forensis.connectors import load_table

    t0 = datetime(2025, 3, 10, 2, 0)
    lines = ["cod_cli;fec_op;txt_msg;nota"]
    for i in range(60):
        lines.append(f"bot;{(t0 + timedelta(seconds=60 * i)).isoformat()};genial {i};5")
    for i in range(30):
        lines.append(f"h{i};{(t0 + timedelta(days=i * 3)).isoformat()};normal {i};4")

    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tmp:
        tmp.write("\n".join(lines))
        tmp_path = Path(tmp.name)
    try:
        df = load_table(str(tmp_path))
        assert list(df.columns) == ["cod_cli", "fec_op", "txt_msg", "nota"]
        # Sin mapeo no se detecta el tipo
        assert detect_kind(df) == "unknown"
        # Con mapeo manual sí se detecta y ejecuta timing_bots
        mapping = {"user_id": "cod_cli", "timestamp": "fec_op", "text": "txt_msg", "rating": "nota"}
        case = analyze(df, source_description="custom.csv", column_mapping=mapping,
                       enabled_agents=["timing_bots"])
        assert case.dataset_kind == "reviews"
        assert any(f.agent == "timing_bots" and f.subject == "bot" for f in case.findings)
        assert all(f.agent == "timing_bots" for f in case.findings)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_llm_helpers_mocked():
    import json
    from unittest.mock import patch
    from forensis.llm import LLMConfig, analyze_findings_llm, suggest_column_mapping_llm

    cfg = LLMConfig(provider="ollama", model="llama3.2")
    fake_map = json.dumps({
        "detected_kind": "accounting",
        "mapping": {"timestamp": "fec_op", "amount": "val_neto", "vendor": "prov_id", "invalid_role": "x"},
        "notes": "Mapped Spanish abbreviations",
    })
    with patch("forensis.llm.llm_chat", return_value=fake_map):
        res = suggest_column_mapping_llm(["fec_op", "val_neto", "prov_id"], [], cfg)
        assert res["detected_kind"] == "accounting"
        assert res["mapping"] == {"timestamp": "fec_op", "amount": "val_neto", "vendor": "prov_id"}

    case = analyze(_bot_reviews_df(), source_description="test.csv", kind="reviews")
    fake_analysis = json.dumps({
        "title_es": "Síntesis pericial LLM",
        "title_en": "LLM forensic synthesis",
        "summary_es": "Convergencia temporal compatible con automatización.",
        "summary_en": "Temporal convergence compatible with automation.",
        "severity": "medio",
        "hypotheses": ["Automated script posting"],
        "recommended_checks": ["Inspect server access logs and IP addresses"],
    })
    with patch("forensis.llm.llm_chat", return_value=fake_analysis):
        finding = analyze_findings_llm(case, cfg)
        assert finding.agent == "llm_forensic_analyst"
        assert finding.localized("title", "en") == "LLM forensic synthesis"
        assert finding.statistics["recommended_checks"] == ["Inspect server access logs and IP addresses"]

    # Fallback cuando el LLM local responde en texto plano o con etiquetas <think>
    with patch("forensis.llm.llm_chat", return_value="<think>razonando...</think>Convergencia alta entre agentes."):
        finding_plain = analyze_findings_llm(case, cfg)
        assert finding_plain.agent == "llm_forensic_analyst"
        assert "Convergencia alta" in finding_plain.description


def test_web_api_agents_and_inspect():
    from fastapi.testclient import TestClient
    from forensis.web.app import app

    client = TestClient(app)
    r_agents = client.get("/api/agents")
    assert r_agents.status_code == 200
    body = r_agents.json()
    names = {a["name"] for a in body["agents"]}
    assert "timing_bots" in names and "llm_forensic_analyst" in names
    assert "timestamp" in body["canonical_columns"]

    root = Path(__file__).resolve().parents[1]
    demo = root / "data" / "demo_reviews.csv"
    if demo.exists():
        r_ins = client.post("/api/inspect", data={"source": str(demo)})
        assert r_ins.status_code == 200
        ins = r_ins.json()
        assert ins["detected_kind"] == "reviews"
        assert "timestamp" in ins["suggested_mapping"]


def test_report_explain_buttons_and_endpoint():
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    from forensis.web.app import app

    case = analyze(_bot_reviews_df(), source_description="test.csv", kind="reviews")
    html_es = render_html(case, lang="es")
    html_en = render_html(case, lang="en")
    assert 'data-explain="custody"' in html_es
    assert 'data-explain="summary"' in html_es
    assert 'data-explain="finding_0"' in html_es
    assert "Explicar con LLM" in html_es
    assert "Explain with LLM" in html_en

    client = TestClient(app)
    with patch("forensis.llm.llm_chat", return_value="**Fisher's test** combines independent p-values."):
        r = client.post("/api/llm/explain-section", json={
            "section_id": "summary",
            "section_title": "2. Executive Summary",
            "section_payload": {"fisher_chi2": 42.1},
            "lang": "en",
            "llm": {"provider": "openai_compat", "base_url": "http://127.0.0.1:8080", "model": "local"},
        })
        assert r.status_code == 200
        data = r.json()
        assert data["lang"] == "en"
        assert "Fisher" in data["explanation"]


def test_markdown_table_rendering():
    from forensis.evidence.report import render_markdown_html

    md = (
        "### Resumen\n"
        "| Métrica | Valor |\n"
        "| --- | ---: |\n"
        "| **Fisher χ²** | `717.57` |\n"
        "| p-valor | 1.18e-149 |\n"
    )
    out = render_markdown_html(md)
    assert "<h4>Resumen</h4>" in out
    assert "<table><thead><tr><th>Métrica</th><th>Valor</th></tr></thead>" in out
    assert "<strong>Fisher χ²</strong>" in out
    assert "<code>717.57</code>" in out


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"OK  {fn.__name__}")
    print(f"\n{len(fns)} pruebas superadas")