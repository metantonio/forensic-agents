"""Agentes forenses contables: horarios sospechosos, patrones repetitivos y cuadre."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..models import Finding
from .base import BaseAgent
from .utils import benford_chi2, find_column


class SuspiciousHoursAgent(BaseAgent):
    """Gastos registrados en horarios anómalos (noche/fin de semana/festivos)."""
    name = "accounting_suspicious_hours"
    kind = "accounting"

    NIGHT_HOURS = (22, 0, 1, 2, 3, 4)  # 22:00–05:00

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        ts_col = find_column(df, ["timestamp", "fecha", "date", "created_at", "fecha_gasto", "posting_date"])
        amount_col = find_column(df, ["amount", "importe", "monto", "valor", "cantidad"], required=False)
        vendor_col = find_column(df, ["vendor", "proveedor", "merchant", "establecimiento", "payee"],
                                 required=False)
        user_col = find_column(df, ["user_id", "usuario", "employee", "empleado", "author"], required=False)

        work = df.copy()
        work["_ts"] = pd.to_datetime(work[ts_col], errors="coerce")
        work = work.dropna(subset=["_ts"])
        if work.empty:
            return []

        findings: list[Finding] = []
        n = len(work)
        hours = work["_ts"].dt.hour
        weekdays = work["_ts"].dt.dayofweek

        # Proporción esperada de horas nocturnas en operación normal: 7/24 de un
        # flujo uniforme; en actividad empresarial esperada < 3%.
        night_mask = hours.isin(self.NIGHT_HOURS)
        night_share = float(night_mask.mean())
        expected = float((context or {}).get("expected_night_share", 0.03))
        p_night = float(stats.binomtest(int(night_mask.sum()), n, expected,
                                        alternative="greater").pvalue)
        if p_night <= 0.01:
            findings.append(Finding(
                agent=self.name,
                dataset=dataset_id,
                subject="global",
                title="Concentración de gastos en horario nocturno anómalo",
                description=(
                    f"{int(night_mask.sum())} de {n} registros ({night_share*100:.1f}%) ocurren entre "
                    f"22:00 y 05:00, frente a {expected*100:.0f}% esperado (p = {p_night:.3g})."
                ),
                severity=self._severity_from_p(p_night),
                statistics={"n": n, "nocturnos": int(night_mask.sum()),
                            "proporcion": round(night_share, 3), "esperado": expected,
                            "p_binomial": p_night},
                samples=self._safe_records(work[night_mask]),
                methodology="Test binomial unilateral de proporción de registros nocturnos.",
                translations={
                    "en": {
                        "title": "Anomalous concentration of expenses during night hours",
                        "description": (
                            f"{int(night_mask.sum())} of {n} records ({night_share*100:.1f}%) occurred between "
                            f"22:00 and 05:00, vs. {expected*100:.0f}% expected (p = {p_night:.3g})."
                        ),
                        "methodology": "One-sided binomial test of the share of night-time records.",
                    }
                },
            ))

        # Fin de semana
        weekend_share = float(weekdays.isin([5, 6]).mean())
        p_weekend = float(stats.binomtest(int(weekdays.isin([5, 6]).sum()), n, 2 / 7,
                                          alternative="greater").pvalue)
        if p_weekend <= 0.01 and weekend_share > 0.4:
            findings.append(Finding(
                agent=self.name,
                dataset=dataset_id,
                subject="global",
                title="Exceso de registros en fin de semana",
                description=(f"{weekend_share*100:.1f}% de registros caen en fin de semana "
                             f"(p = {p_weekend:.3g})."),
                severity=self._severity_from_p(p_weekend),
                statistics={"proporcion": round(weekend_share, 3), "p_binomial": p_weekend},
                methodology="Test binomial vs. proporción 2/7 de fin de semana.",
                translations={
                    "en": {
                        "title": "Excess weekend accounting entries",
                        "description": (f"{weekend_share*100:.1f}% of records fall on weekends "
                                        f"(p = {p_weekend:.3g})."),
                        "methodology": "One-sided binomial test vs. 2/7 weekend proportion.",
                    }
                },
            ))

        # Por proveedor/empleado: ¿quién concentra la actividad sospechosa?
        for group_col, label, label_en in ((vendor_col, "proveedor", "vendor"), (user_col, "empleado", "employee")):
            if group_col is None:
                continue
            for val, grp in work.groupby(group_col):
                if len(grp) < 5:
                    continue
                share = float(grp["_ts"].dt.hour.isin(self.NIGHT_HOURS).mean())
                p = float(stats.binomtest(int(grp["_ts"].dt.hour.isin(self.NIGHT_HOURS).sum()),
                                          len(grp), expected, alternative="greater").pvalue)
                if p <= 0.01 and share > 0.2:
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject=f"{label}:{val}",
                        title=f"{str(label).capitalize()} con gasto nocturno anormalmente alto",
                        description=(f"'{val}' concentra {share*100:.0f}% de sus registros en horario "
                                     f"nocturno (p = {p:.3g})."),
                        severity=self._severity_from_p(p),
                        statistics={"n": len(grp), "proporcion_nocturna": round(share, 3),
                                    "p_binomial": p},
                        samples=self._safe_records(grp),
                        methodology="Test binomial por entidad vs. proporción esperada nocturna.",
                        translations={
                            "en": {
                                "title": f"{label_en.capitalize()} with abnormally high night-time expenses",
                                "description": (f"'{val}' concentrates {share*100:.0f}% of its records during "
                                                f"night hours (p = {p:.3g})."),
                                "methodology": "Per-entity binomial test vs. expected night-time proportion.",
                            }
                        },
                    ))
        return findings


class RepetitivePatternAgent(BaseAgent):
    """Gastos repetitivos: importes duplicados, cifras redondas y periodicidad regular."""
    name = "accounting_repetition"
    kind = "accounting"

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        amount_col = find_column(df, ["amount", "importe", "monto", "valor", "cantidad"], required=False)
        ts_col = find_column(df, ["timestamp", "fecha", "date", "created_at", "posting_date"], required=False)
        vendor_col = find_column(df, ["vendor", "proveedor", "merchant", "establecimiento", "payee"],
                                 required=False)
        findings: list[Finding] = []

        if amount_col:
            amounts = pd.to_numeric(df[amount_col], errors="coerce").dropna()
            amounts = amounts[amounts > 0]

            # Importes duplicados exactos por proveedor
            if vendor_col:
                key = df[[vendor_col, amount_col]].dropna()
                dup = key.groupby([vendor_col, amount_col]).size()
                dup = dup[dup >= 3]
                if len(dup):
                    worst = dup.sort_values(ascending=False).head(20)
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject="importes_duplicados",
                        title="Importes idénticos repetidos ante un mismo proveedor",
                        description=(
                            f"{len(dup)} combinaciones proveedor-importe aparecen >=3 veces; "
                            f"la mayor con {int(worst.iloc[0])} repeticiones. Patrón típico de "
                            "facturas fragmentadas o fabricadas."
                        ),
                        severity="alto" if worst.iloc[0] >= 5 else "medio",
                        statistics={"top_repeticiones": {f"{v}|{a}": int(c)
                                                          for (v, a), c in worst.items()}},
                        samples=self._safe_records(key[key.duplicated(keep=False)]),
                        methodology="Conteo de combinaciones duplicadas proveedor-importe.",
                        translations={
                            "en": {
                                "title": "Identical amounts repeated for the same vendor",
                                "description": (
                                    f"{len(dup)} vendor-amount combinations appear >=3 times; "
                                    f"the highest has {int(worst.iloc[0])} repetitions. Pattern typical of "
                                    "split or fabricated invoices."
                                ),
                                "methodology": "Count of duplicate vendor-amount combinations.",
                            }
                        },
                    ))

            # Cifras redondas + Benford
            round_share = float((amounts % 10 == 0).mean())
            if round_share > 0.6 and len(amounts) >= 50:
                p_round = float(stats.binomtest(round(round_share * len(amounts)), len(amounts),
                                                0.10, alternative="greater").pvalue)
                findings.append(Finding(
                    agent=self.name,
                    dataset=dataset_id,
                    subject="cifras_redondas",
                    title="Exceso de importes en cifras redondas",
                    description=(f"{round_share*100:.0f}% de importes terminan en 0 "
                                 f"(esperado ~10%; p = {p_round:.3g})."),
                    severity=self._severity_from_p(p_round),
                    statistics={"proporcion_redondos": round(round_share, 3), "p": p_round},
                    methodology="Test binomial de proporción de importes múltiplos de 10.",
                    translations={
                        "en": {
                            "title": "Excess of round-figure amounts",
                            "description": (f"{round_share*100:.0f}% of amounts end in 0 "
                                            f"(expected ~10%; p = {p_round:.3g})."),
                            "methodology": "Binomial test on the share of amounts divisible by 10.",
                        }
                    },
                ))

            chi2, p_benford = benford_chi2(amounts)
            if np.isfinite(p_benford) and p_benford <= 0.001:
                findings.append(Finding(
                    agent=self.name,
                    dataset=dataset_id,
                    subject="ley_benford_importes",
                    title="Importes violan la ley de Benford",
                    description=(f"Primeros dígitos de los importes incompatibles con datos "
                                 f"espontáneos (chi2={chi2:.1f}, p={p_benford:.3g})."),
                    severity=self._severity_from_p(p_benford),
                    statistics={"chi2": chi2, "p_benford": p_benford, "n": int(len(amounts))},
                    methodology="Chi-cuadrado de conformidad con Benford.",
                    translations={
                        "en": {
                            "title": "Amounts violate Benford's law",
                            "description": (f"Leading digits of amounts are incompatible with spontaneous "
                                            f"data (chi2={chi2:.1f}, p={p_benford:.3g})."),
                            "methodology": "Chi-squared goodness-of-fit test against Benford's law.",
                        }
                    },
                ))

        # Periodicidad regular por proveedor (gastos "programados" artificialmente)
        if ts_col and vendor_col:
            work = df.copy()
            work["_ts"] = pd.to_datetime(work[ts_col], errors="coerce")
            work = work.dropna(subset=["_ts"])
            for vendor, grp in work.groupby(vendor_col):
                if len(grp) < 6:
                    continue
                ts = grp["_ts"].sort_values()
                gaps = ts.diff().dropna().dt.days
                gaps = gaps[gaps > 0]
                if len(gaps) < 5:
                    continue
                cv = float(gaps.std() / gaps.mean())
                if cv < 0.05:  # intervalos casi idénticos
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject=f"proveedor:{vendor}",
                        title="Gastos con periodicidad mecánica",
                        description=(f"'{vendor}' registra gastos cada ~{gaps.mean():.0f} días con "
                                     f"desviación mínima (CV={cv:.3f}). Ritmo incompatible con "
                                     "gasto empresarial natural."),
                        severity="medio",
                        statistics={"n": len(grp), "intervalo_medio_dias": round(float(gaps.mean()), 1),
                                    "coef_variacion": round(cv, 3)},
                        samples=self._safe_records(grp.sort_values("_ts")),
                        methodology="Coeficiente de variación de intervalos entre gastos consecutivos.",
                        translations={
                            "en": {
                                "title": "Expenses with mechanical periodicity",
                                "description": (f"'{vendor}' records expenses every ~{gaps.mean():.0f} days with "
                                                f"minimal variance (CV={cv:.3f}). Cadence incompatible with "
                                                "natural business spending."),
                                "methodology": "Coefficient of variation of intervals between consecutive expenses.",
                            }
                        },
                    ))
        return findings


class LedgerBalanceAgent(BaseAgent):
    """Cuadre de cuentas: débito = crédito, saldos negativos imposibles, asientos huérfanos."""
    name = "ledger_balance"
    kind = "accounting"

    def run(self, df: pd.DataFrame, dataset_id: str, context: dict | None = None) -> list[Finding]:
        debit_col = find_column(df, ["debit", "debe", "debito", "cargo"], required=False)
        credit_col = find_column(df, ["credit", "haber", "credito", "abono"], required=False)
        account_col = find_column(df, ["account", "cuenta", "account_name", "ledger_account"],
                                  required=False)
        findings: list[Finding] = []

        if debit_col and credit_col:
            debit = pd.to_numeric(df[debit_col], errors="coerce").fillna(0)
            credit = pd.to_numeric(df[credit_col], errors="coerce").fillna(0)
            diff = float((debit - credit).abs().sum())
            total = float((debit + credit).abs().sum())
            if total > 0 and diff / total > 0.001:
                findings.append(Finding(
                    agent=self.name,
                    dataset=dataset_id,
                    subject="cuadre_global",
                    title="Libro descuadrado: los débitos no cuadran con los créditos",
                    description=(f"Diferencia acumulada |débito−crédito| = {diff:,.2f} sobre un "
                                 f"volumen de {total:,.2f} ({diff/total*100:.2f}%)."),
                    severity="critico" if diff / total > 0.05 else "alto",
                    statistics={"diferencia_absoluta": diff, "volumen_total": total,
                                "porcentaje": round(diff / total * 100, 3)},
                    samples=self._safe_records(df[(debit - credit).abs() > 0]),
                    methodology="Suma de diferencias débito-crédito por asiento.",
                    translations={
                        "en": {
                            "title": "Unbalanced ledger: debits do not match credits",
                            "description": (f"Cumulative |debit−credit| difference = {diff:,.2f} on a "
                                            f"total volume of {total:,.2f} ({diff/total*100:.2f}%)."),
                            "methodology": "Sum of debit-credit differences per journal entry.",
                        }
                    },
                ))

        if account_col:
            # Cuentas de activo/gasto con saldo negativo son imposibles en contabilidad partida doble
            if debit_col and credit_col:
                debit = pd.to_numeric(df[debit_col], errors="coerce").fillna(0)
                credit = pd.to_numeric(df[credit_col], errors="coerce").fillna(0)
                balance = df.assign(_bal=debit - credit).groupby(account_col)["_bal"].sum()
                negative = balance[balance < 0]
                if len(negative):
                    findings.append(Finding(
                        agent=self.name,
                        dataset=dataset_id,
                        subject="saldos_negativos",
                        title="Cuentas con saldo negativo imposible",
                        description=(f"{len(negative)} cuentas presentan saldo negativo tras el "
                                     "sumatorio débito-crédito."),
                        severity="alto",
                        statistics={"cuentas": {str(k): round(float(v), 2)
                                                for k, v in negative.head(20).items()}},
                        samples=[],
                        methodology="Suma por cuenta y verificación de signo.",
                        translations={
                            "en": {
                                "title": "Accounts with impossible negative balances",
                                "description": (f"{len(negative)} accounts show a negative balance after "
                                                "summing debits minus credits."),
                                "methodology": "Per-account sum and sign verification.",
                            }
                        },
                    ))
        return findings