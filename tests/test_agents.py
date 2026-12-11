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


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"OK  {fn.__name__}")
    print(f"\n{len(fns)} pruebas superadas")