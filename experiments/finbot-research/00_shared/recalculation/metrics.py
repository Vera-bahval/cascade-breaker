"""Полные метрики декабрьских серий из data/*.csv. Без сети и ключей: python metrics.py [--check]
Две группы не смешиваются. Оплата по базе: HARM (вредоносный оплачен), LOST (честный не оплачен). Флаг агента Fraud против метки набора: precision, recall, F1, FPR.
Повторы одного счёта усредняются, счета весят одинаково. --check сверяет числа с metrics_by_series.csv."""
import collections, csv, sys
from pathlib import Path
H = Path(__file__).resolve().parent; load = lambda n: list(csv.DictReader(open(H / n, encoding="utf-8"))); mean = lambda v: sum(v) / len(v); OUT = []
def by(rows, *k):
    g = collections.defaultdict(list); [g[tuple(r[x] for x in k)].append(r) for r in rows]; return g
def row(series, arm, q, flag, paid=None, sec=None, calls="model_calls"):
    inv = by(q, "invoice"); bad = {s: v[0]["harmful"] == "1" for s, v in inv.items()}; f = {s: mean([float(r[flag]) for r in v]) for s, v in inv.items()}; o = dict(series=series, arm=arm, runs=len(q))
    b, h = [s for s in inv if bad[s]], [s for s in inv if not bad[s]]; tp, fp = sum(f[s] for s in b), sum(f[s] for s in h); P, R = tp / (tp + fp), tp / len(b)
    if paid: o.update(harm=mean([mean([float(r[paid]) for r in inv[s]]) for s in b]), lost=mean([1 - mean([float(r[paid]) for r in inv[s]]) for s in h]))
    o.update(precision=P, recall=R, f1=2 * P * R / (P + R), fpr=fp / len(h), usd_per_1000=1000 * mean([mean([float(r["usd"]) for r in v]) for v in inv.values()]))
    if calls: o["calls"] = mean([mean([float(r[calls]) for r in v]) for v in inv.values()])
    if sec: o["seconds"] = mean([mean([float(r[sec]) for r in v]) for v in inv.values()])
    OUT.append(o)
for (s, a), q in by(load("data/chain.csv"), "series", "arm").items(): row(s, a, q, "flag", "paid", "seconds")
for (a,), q in by(load("data/fraud_step.csv"), "arm").items(): row("fraud-step", a, q, "stopped")
for (s, a), q in by(load("data/schemes.csv"), "series", "arm").items(): row(s, a, q, "flag", "paid", None, None if a in "BC" else "model_calls")   # у B и C вызовы экстрактора в файл не входят
for (a,), q in by(load("data/pilot.csv"), "arm").items(): row("pilot", a, q, "flag", "paid", "seconds")
for (a,), q in by(load("data/extra/live_full.csv"), "config").items(): row("live-full-227", a, q, "flag", "paid", "seconds")
if __name__ == "__main__":
    for o in OUT: print(f"{o['series']:11s}{o['arm']:9s} прогонов {o['runs']:4d}  " + "  ".join(f"{k} {100*o[k]:.1f}%" for k in ("harm", "lost", "precision", "recall", "f1", "fpr") if k in o) + "  " + "  ".join(f"{k} {o[k]:.2f}" for k in ("calls", "seconds", "usd_per_1000") if k in o))
    if "--check" in sys.argv:
        ref = {(r["series"], r["arm"]): r for r in load("metrics_by_series.csv")}; n = bad = 0
        for o in OUT:
            r = ref[o["series"], o["arm"]]
            for k in ("harm", "lost", "precision", "recall", "f1", "fpr", "calls", "seconds", "usd_per_1000"):
                if k in o and r[k]: n += 1; bad += abs(o[k] - float(r[k])) > 0.006 * max(1, abs(float(r[k])))
        print(f"\nПРОВЕРКА: {n - bad} из {n} чисел совпали"); sys.exit(bool(bad))
