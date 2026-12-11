"""CLI de Forensis.

Uso:
  python -m forensis.cli analyze DATA [--tipo reviews|accounting] [--out DIR]
      DATA: archivo CSV/XLSX/SAS7Bdat, URI SQL, mongodb:// o https://
  python -m forensis.cli demo
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .connectors import load_table
from .orchestrator import analyze
from .evidence.report import write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="forensis", description="Análisis forense multi-agente")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Analizar una fuente de datos")
    p_an.add_argument("source")
    p_an.add_argument("--tipo", choices=["reviews", "accounting"], default=None)
    p_an.add_argument("--out", default="reports", help="Directorio de salida del informe")

    sub.add_parser("demo", help="Generar datos de demostración")

    args = parser.parse_args(argv)

    if args.cmd == "demo":
        from .demo_data import make_reviews, make_accounting
        out = Path("data")
        print(make_reviews(out))
        print(make_accounting(out))
        return 0

    source = args.source
    if "://" not in source:
        p = Path(source)
        if not p.exists():
            print(f"No existe la fuente: {source}", file=sys.stderr)
            return 1
        df = load_table(str(p))
        input_bytes = p.read_bytes()
        desc = p.name
    else:
        df = load_table(source)
        input_bytes = None
        desc = source

    case = analyze(df, source_description=desc, input_bytes=input_bytes, kind=args.tipo)
    paths = write_report(case, Path(args.out))
    print(json.dumps({
        "case_id": case.case_id,
        "kind": case.dataset_kind,
        "findings": len(case.findings),
        "grado_evidencia": case.combined_evidence.get("grado_evidencia"),
        "informe_html": str(paths["html"]),
        "report_html_en": str(paths["html_en"]),
        "expediente_json": str(paths["json"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())