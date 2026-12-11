# Forensis — Multi-Agent Forensic Data Analysis System

> 🌐 **Language:** [Español](README.md) | **English**

AI agent system that analyzes databases to detect **inconsistencies compatible
with fraud**, with reproducible statistical evidence and chain of custody,
designed for forensic expert use (litigation) and auditing.

## Capabilities

### Reviews / Comments (`kind=reviews`)
| Agent | What it detects | Statistical test |
|---|---|---|
| `timing_bots` | Comments from the same user in very short bursts (bot) | KS test on intervals vs. exponential + bursts in 5/60 min windows vs. dataset rate |
| `stylometry_multi_account` | Distinct accounts with an identical writing style (same person, multiple accounts) | Lexical TF-IDF + character n-grams, cosine similarity, permutation test |
| `seasonality` | Reviews when the business should not be receiving them (swimwear in winter) | Keyword profiles + Poisson vs. overall traffic; monthly spikes per business |
| `vote_anomalies` | Manipulated votes/ratings, fabricated data | Benford's law (chi²), concentration at extremes (binomial) |

### Accounting (`kind=accounting`)
| Agent | What it detects | Statistical test |
|---|---|---|
| `accounting_suspicious_hours` | Expenses at suspicious hours (22:00–05:00, weekends), by vendor/employee | One-sided binomial vs. expected proportion |
| `accounting_repetition` | Duplicate amounts, round figures, mechanical periodicity, Benford's law violation | Duplicate count, binomial, Benford chi², interval coefficient of variation |
| `ledger_balance` | Debit ≠ credit, impossible negative balances | Accounting arithmetic |

### Consolidation
- **Fisher's combined probability test** across all p-values + **multi-agent convergence**
  (when multiple independent agents point to the same subject).
- **HTML forensic report + JSON case file** with chain of custody (input SHA-256,
  records, columns, tool version) and a methodological limitations section.

## Supported Data Sources
- CSV, Excel (`.xlsx/.xls`), SAS `.sas7bdat` (**SAS Viya** exports, requires `pyreadstat`)
- SQL: PostgreSQL, MySQL, SQL Server, SQLite (via `sqlalchemy`, URI or query)
- **MongoDB** (`mongodb://…`, requires `pymongo`)
- JSON APIs (`https://…`)

## Usage

```powershell
pip install -r requirements.txt
$env:PYTHONPATH = "src"

# Demo with synthetic data containing injected fraud
python -m forensis.cli demo
python -m forensis.cli analyze data\demo_reviews.csv
python -m forensis.cli analyze data\demo_accounting.csv

# Web API + dashboard
uvicorn --app-dir src forensis.web.app:app
# → http://127.0.0.1:8000
```

## Forensic Use: What the System Claims (and What It Does Not)

The system **quantifies the incompatibility** of the data with the hypothesis of
legitimate spontaneous activity using p-values, effect sizes, and convergence of
independent indicators. It **does not claim** astronomical probabilities ("less
likely than being hit by a meteorite"): a small p-value is not a mathematical
proof of fraud, and Fisher's combined test assumes independence between tests
(a caveat included in every report).

Real evidentiary strength for litigation rests on:
1. **Convergence** of independent indicators (temporal + stylometric + seasonal + distributional).
2. **Traceability**: input SHA-256 hash, record sampling, reproducible methodology.
3. **Human review**: a forensic expert who validates the methodology and corroborates with external evidence.

## Structure

```
src/forensis/
  agents/        # forensic agents (one per signal family)
  connectors/    # data loading (SQL, CSV/Excel/SAS, Mongo, API)
  evidence/      # Fisher combination + forensic report
  web/           # FastAPI + dashboard
  orchestrator.py, cli.py, demo_data.py, models.py
tests/           # agent and pipeline tests
```
