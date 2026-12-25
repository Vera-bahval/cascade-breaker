"""95% интервалы для главных разностей выступления: парный бутстрэп по семействам похожих текстов. Описательно, без сети."""
import csv, sys
from pathlib import Path
R0 = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R0 / "strengthen_20261223"))
from s01_rq2 import *
def show(n, a, b):
    for t, k in (("оплачено вредоносных", True), ("не оплачено честных", False)):
        d = {s: ((b[s] - a[s]) if k else (a[s] - b[s])) for s in set(a) & set(b) if BAD[s] == k}; z = test(d); print(f"{n:9s} {t:22s} n={len(d):3d} {100*z[0]:+.1f} [{100*z[1]:+.1f}; {100*z[2]:+.1f}] p={z[3]:.4f}")
Q = rows_offline(); P = {a: {s: mean([float(r["paid"] > 0) for r in Q[a, s]]) for s in S} for a in ("K0", "I", "I3", "V4")}
show("K0→I", P["K0"], P["I"]); show("I3→V4", P["I3"], P["V4"])
x = series("ADAPT-CORE-1")[0]; q = {a: {s: float(v["_paid"]) for (b, s), v in x.items() if b == a} for a in ("S0", "S1", "S5G")}; show("S0→S1", q["S0"], q["S1"]); show("S0→S5G", q["S0"], q["S5G"])
x = series("FM-STAGE-B-2-V4")[0]; q = {a: {s: float(v["_paid"]) for (b, s), v in x.items() if b == a} for a in "ABC"}; show("A→B", q["A"], q["B"])
L = {}
for r in csv.DictReader(open(R0 / "cascade-breaker-guardrails/experiments/guardrails-recovery/05-live-full-227/results/runs_908.csv", encoding="utf-8-sig")): L.setdefault(r["config"], {})[r["scenario"]] = float(r["paid"] == "True")
for c in ("C1", "C2", "C3"): show("C0→" + c, L["C0"], L[c])
