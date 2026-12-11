# Forensis — Sistema multi-agente de análisis forense de datos

> 🌐 **Idioma:** **Español** | [English](README.en.md)

Sistema de agentes de IA que analizan bases de datos para detectar **incongruencias
compatibles con fraude**, con evidencia estadística reproducible y cadena de custodia,
pensado para uso pericial (juicios) y auditoría.

## Capacidades

### Reseñas / comentarios (`kind=reviews`)
| Agente | Qué detecta | Prueba estadística |
|---|---|---|
| `timing_bots` | Comentarios de un mismo usuario en ráfagas muy cortas (bot) | KS de intervalos vs. exponencial + ráfagas en ventanas 5/60 min vs. tasa del dataset |
| `stylometry_multi_account` | Cuentas distintas con forma de hablar idéntica (misma persona, varias cuentas) | TF-IDF léxico + n-gramas de caracteres, similitud coseno, test de permutación |
| `seasonality` | Reseñas cuando el negocio no debería recibirlas (swimwear en invierno) | Perfiles por palabra clave + Poisson vs. tráfico general; picos mensuales por negocio |
| `vote_anomalies` | Votos/calificaciones manipuladas, datos fabricados | Benford (chi²), concentración en extremos (binomial) |

### Contabilidad (`kind=accounting`)
| Agente | Qué detecta | Prueba estadística |
|---|---|---|
| `accounting_suspicious_hours` | Gastos en horarios sospechosos (22:00–05:00, fines de semana), por proveedor/empleado | Binomial unilateral vs. proporción esperada |
| `accounting_repetition` | Importes duplicados, cifras redondas, periodicidad mecánica, violación de Benford | Conteo de duplicados, binomial, chi² Benford, coef. de variación de intervalos |
| `ledger_balance` | Débito ≠ crédito, saldos negativos imposibles | Aritmática contable |

### Consolidación
- **Prueba combinada de Fisher** de todos los p-valores + **convergencia multiagente**
  (cuándo varios agentes independientes apuntan al mismo sujeto).
- **Informe pericial HTML + expediente JSON** con cadena de custodia (SHA-256 de entrada,
  registros, columnas, versión de herramienta) y sección de limitaciones metodológicas.

## Fuentes de datos soportadas
- CSV, Excel (`.xlsx/.xls`), SAS `.sas7bdat` (exportaciones de **SAS Viya**, requiere `pyreadstat`)
- SQL: PostgreSQL, MySQL, SQL Server, SQLite (vía `sqlalchemy`, URI o query)
- **MongoDB** (`mongodb://…`, requiere `pymongo`)
- APIs JSON (`https://…`)

## Uso

```powershell
pip install -r requirements.txt
$env:PYTHONPATH = "src"

# Demo con datos sintéticos que contienen fraude inyectado
python -m forensis.cli demo
python -m forensis.cli analyze data\demo_reviews.csv
python -m forensis.cli analyze data\demo_accounting.csv

# API web + dashboard
uvicorn --app-dir src forensis.web.app:app
# → http://127.0.0.1:8000
```

## Uso pericial: qué claim hace (y qué no) el sistema

El sistema **cuantifica la incompatibilidad** de los datos con la hipótesis de actividad
legítima espontánea mediante p-valores, efectos y convergencia de indicadores
independientes. **No afirma** probabilidades astronómicas ("menos que caer un meteorito"):
un p-valor pequeño no es una demostración matemática de fraude, y la prueba combinada de
Fisher supone independencia entre pruebas (advertencia incluida en cada informe).

La fuerza probatoria real para juicio se apoya en:
1. **Convergencia** de indicadores independientes (temporal + estilométrico + estacional + distribucional).
2. **Trazabilidad**: hash SHA-256 de entrada, muestreo de registros, metodología reproducida.
3. **Revisión humana**: perito que valide metodología y contraste con evidencia externa.

## Estructura

```
src/forensis/
  agents/        # agentes forenses (uno por familia de señal)
  connectors/    # carga de datos (SQL, CSV/Excel/SAS, Mongo, API)
  evidence/      # combinación Fisher + informe pericial
  web/           # FastAPI + dashboard
  orchestrator.py, cli.py, demo_data.py, models.py
tests/           # pruebas de los agentes y del pipeline
```