"""Generador de datos de demostración con patrones de fraude inyectados.

Crea dos datasets CSV en data/:
  demo_reviews.csv   — reseñas con bots, cuentas gemelas y reviews fuera de temporada
  demo_accounting.csv — gastos nocturnos, duplicados y periodicidad mecánica
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261210)
random.seed(20261210)


def make_reviews(out_dir: Path) -> Path:
    start = datetime(2025, 1, 1)
    rows = []

    # 1) Tráfico normal: usuarios humanos, ritmo disperso, temporada veraniega.
    openers = ["Genial", "Muy buena tienda", "Buen servicio", "Excelente compra",
               "Recomendable", "Todo correcto", "Sorprendentemente bueno", "Cumple lo prometido"]
    bodies = ["la calidad de los trajes es muy buena", "llegaron rápido y son tal cual la foto",
              "cambiaron la talla sin problema", "el precio es ajustado para la calidad",
              "el trato fue cercano y profesional", "la entrega fue puntual",
              "la tienda está bien surtida", "los productos son resistentes y bonitos",
              "la talla es exacta según la guía", "hay variedad para todos los gustos"]
    closers = ["repetiré", "volveré", "lo recomiendo", "muy conforme", "sin quejas",
               "buena experiencia", "no defrauda", "buena elección"]
    t = start
    for i in range(600):
        t += timedelta(minutes=int(RNG.integers(30, 60 * 24 * 3)))
        month = t.month
        if t.hour >= 20 or t.hour < 6:
            t = (t + timedelta(days=1)).replace(hour=9, minute=30)
        # negocios de swimwear: solo reseñas en verano (comportamiento legítimo)
        if 5 <= month <= 8:
            text = (f"{random.choice(openers)}, {random.choice(bodies)}; {random.choice(closers)}.")
        else:
            text = (f"{random.choice(openers)}. {random.choice(bodies)}.")
        rows.append({
            "user_id": f"human_{i % 200}", "business_id": f"biz_{i % 12}",
            "timestamp": t.isoformat(), "text": text,
            "rating": int(RNG.choice([3, 4, 4, 5, 5, 1], p=[.08, .22, .22, .22, .18, .08])),
        })

    # 2) BOT: publica ráfagas cada pocos minutos durante una noche.
    bot_t = datetime(2025, 3, 10, 2, 0)
    for i in range(180):
        bot_t += timedelta(seconds=int(RNG.integers(40, 180)))  # 40s-3min, muy regular
        rows.append({
            "user_id": "bot_alpha", "business_id": "biz_3",
            "timestamp": bot_t.isoformat(),
            "text": random.choice([
                "Excelente experiencia, 100% recomendable para todos.",
                "Gran calidad y servicio impecable, repetiré sin duda.",
                "Todo perfecto, envío rápido y producto conforme.",
            ]),
            "rating": 5,
        })

    # 3) CUENTAS GEMELAS: misma persona, 3 cuentas, mismos hábitos de redacción
    #    (misma muletilla de apertura, mismo uso del punto y coma, mismo vocabulario).
    twin_slots = ["la experiencia", "el trato", "la atención"]
    tt = datetime(2025, 6, 1)
    for acct in ("cuenta_ana1", "cuenta_ana2", "cuenta_ana3"):
        for i in range(25):
            tt += timedelta(days=int(RNG.integers(2, 6)))
            slot = twin_slots[i % 3]
            text = (f"Francamente, {slot} resultó notable; la relación calidad-precio, óptima. "
                    f"Repetiré, sin duda.")
            rows.append({
                "user_id": acct, "business_id": f"biz_{i % 4}",
                "timestamp": tt.isoformat(),
                "text": text,
                "rating": int(RNG.choice([4, 5, 5])),
            })

    # 4) OUT-OF-SEASON: 90 reseñas de swimwear en pleno invierno.
    os_t = datetime(2025, 12, 1)
    for i in range(90):
        os_t += timedelta(hours=int(RNG.integers(4, 30)))
        rows.append({
            "user_id": f"winter_{i}", "business_id": "biz_7",
            "timestamp": os_t.isoformat(),
            "text": (f"{random.choice(openers)}, compré un traje de baño y el "
                     f"{random.choice(bodies)}; {random.choice(closers)}."),
            "rating": 5,
        })

    df = pd.DataFrame(rows).sort_values("timestamp")
    path = out_dir / "demo_reviews.csv"
    df.to_csv(path, index=False)
    return path


def make_accounting(out_dir: Path) -> Path:
    rows = []
    vendors = ["OfertaSuministros SL", "PrintCenter Express", "TaxiNocturno 24h",
               "Cafetería Central", "Ferretería Sur"]
    # Actividad normal diurna
    t = datetime(2025, 1, 5, 9, 30)
    for i in range(300):
        t += timedelta(hours=int(RNG.integers(1, 20)))
        if t.hour >= 20 or t.hour < 6:
            t = (t + timedelta(days=1)).replace(hour=9, minute=30)
        rows.append({
            "timestamp": t.isoformat(), "vendor": random.choice(vendors[:2]),
            "amount": round(float(RNG.uniform(20, 900)), 2),
            "account": "gastos_admin", "debit": round(float(RNG.uniform(20, 900)), 2),
            "credit": 0.0, "user_id": random.choice(["emp_1", "emp_2"]),
        })
    # Fraude 1: gastos nocturnos repetidos de un proveedor (siempre 22:00–04:00)
    base_night = datetime(2025, 2, 1, 23, 0)
    for i in range(45):
        nt = base_night + timedelta(days=3 * i, hours=int(RNG.integers(-1, 5)))
        rows.append({
            "timestamp": nt.isoformat(), "vendor": "TaxiNocturno 24h",
            "amount": round(float(RNG.uniform(80, 120)), 2),
            "account": "gastos_admin", "debit": 0.0, "credit": 0.0, "user_id": "emp_3",
        })
    # Fraude 2: importes duplicados exactos
    dt = datetime(2025, 3, 1, 11, 0)
    for i in range(12):
        dt += timedelta(days=5)
        rows.append({
            "timestamp": dt.isoformat(), "vendor": "PrintCenter Express",
            "amount": 499.99,
            "account": "gastos_admin", "debit": 0.0, "credit": 0.0, "user_id": "emp_2",
        })
    # descuadre: 5 asientos con débito sin crédito
    for i in range(5):
        rows.append({
            "timestamp": datetime(2025, 4, 1 + i, 10, 0).isoformat(),
            "vendor": "Ferretería Sur", "amount": 1234.56,
            "account": "gastos_admin", "debit": 1234.56, "credit": 0.0, "user_id": "emp_1",
        })

    df = pd.DataFrame(rows).sort_values("timestamp")
    path = out_dir / "demo_accounting.csv"
    df.to_csv(path, index=False)
    return path


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "data"
    print(make_reviews(out))
    print(make_accounting(out))