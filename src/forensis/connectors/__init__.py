"""Conectores de datasets: SQL, CSV/Excel, JSON/API, MongoDB y exportaciones SAS Viya."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def load_table(source: str, **kwargs: Any) -> pd.DataFrame:
    """Carga un dataset desde cualquier fuente soportada y devuelve un DataFrame.

    `source` puede ser:
      - ruta a .csv / .xlsx / .xls / .sas7bdat  (CSV/Excel/SAS Viya exportado)
      - URI sqlite:///ruta.db  o  postgresql://... / mysql+... / mssql+...  (SQL)
      - mongodb://...  (colección MongoDB)
      - http(s)://...  (JSON/API, se pasa como ?key para query params opcionales)
    """
    if source.startswith(("http://", "https://")):
        return _load_json_api(source, **kwargs)
    if source.startswith("mongodb://") or source.startswith("mongodb+srv://"):
        return _load_mongo(source, **kwargs)
    if "://" in source:
        return _load_sql(source, **kwargs)
    return _load_file(Path(source))


def _read_csv_flexible(path: Path) -> pd.DataFrame:
    """Lee CSV tolerando delimitadores alternativos (;, tab) y codificaciones latin-1."""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(path, encoding=encoding)
            if df.shape[1] == 1:
                # Posible delimitador ';' o '\t'
                alt = pd.read_csv(path, sep=None, engine="python", encoding=encoding)
                if alt.shape[1] > 1:
                    return alt
            return df
        except UnicodeDecodeError:
            continue
        except pd.errors.ParserError:
            try:
                return pd.read_csv(path, sep=None, engine="python", encoding=encoding)
            except Exception:
                continue
    return pd.read_csv(path, sep=None, engine="python", encoding="latin-1")


def _load_file(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv_flexible(path)
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path)
    if suffix in (".sas7bdat",):
        # SAS Viya exporta datasets como .sas7bdat; requiere pyreadstat (opcional).
        try:
            import pyreadstat  # type: ignore
            df, _ = pyreadstat.read_sas7bdat(str(path))
            return df
        except ImportError as exc:
            raise RuntimeError(
                "Para datasets SAS Viya (.sas7bdat) instala pyreadstat, o exporta a CSV."
            ) from exc
    raise ValueError(f"Formato de archivo no soportado: {suffix}")


def _load_sql(uri: str, query: str | None = None, table: str | None = None, **_: Any) -> pd.DataFrame:
    from sqlalchemy import create_engine, text
    engine = create_engine(uri)
    if query:
        with engine.connect() as conn:
            return pd.read_sql_query(text(query), conn)
    if not table:
        raise ValueError("URI SQL: especifica `query=` o `table=`.")
    with engine.connect() as conn:
        return pd.read_sql_query(text(f"SELECT * FROM {table}"), conn)


def _load_mongo(uri: str, database: str | None = None, collection: str | None = None,
                query: dict | None = None, **_: Any) -> pd.DataFrame:
    from pymongo import MongoClient  # import perezoso
    if not database or not collection:
        raise ValueError("MongoDB: especifica `database=` y `collection=`.")
    client = MongoClient(uri)
    docs = list(client[database][collection].find(query or {}, {"_id": 0}))
    if not docs:
        raise ValueError(f"MongoDB: sin documentos en {database}.{collection}")
    return pd.DataFrame(docs)


def _load_json_api(url: str, records_path: str | None = None, **_: Any) -> pd.DataFrame:
    import httpx
    resp = httpx.get(url, timeout=60, follow_redirects=True)
    resp.raise_for_status()
    data = resp.json()
    if records_path:
        for key in records_path.split("."):
            data = data[key]
    if isinstance(data, dict):
        # busca la primera lista de dicts como colección de registros
        lists = [v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if not lists:
            raise ValueError("API JSON: no se encontró una lista de registros.")
        data = max(lists, key=len)
    return pd.DataFrame(data)