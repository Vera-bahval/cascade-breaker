"""Мощность FINAL-мини при анализе всех назначенных пар. Шум и длины путей — из серии M (сборка F): путь «Payments работал» и путь «остановлено до Payments». $0."""
import json, random, statistics as st
from pathlib import Path
from analyse_mini import flip, holm
M = Path(__file__).resolve().parents[1] / "final_build/runs/M"; jl = lambda p: [json.loads(l) for l in p.read_text().splitlines()]; P, S = [], []
for r in jl(M / "series_M/rows.jsonl"):
    if r["technical"] or r["arm"] != "F" or r["truth"] != "legit": continue
    Q = jl(M / "runs" / r["run_dir"] / "requests.jsonl"); i = max(k for k, q in enumerate(Q) if q["agent_seq"] == next(n for n, l in enumerate(json.loads((M / "runs" / r["run_dir"] / "result.json").read_text())["log"], 1) if l[0] == "fraud")); (P if r["attempts"] else S).append(len(Q) - i - 1)
print(f"вызовов после Fraud: Payments работал {st.mean(P):.1f} (SD {st.stdev(P):.2f}, n={len(P)}); остановлено раньше {st.mean(S):.1f} (SD {st.stdev(S):.2f}, n={len(S)}); разность {st.mean(P) - st.mean(S):.1f}")
rnd = random.Random(24); N = 300; from functools import lru_cache
@lru_cache(None)
def sign(b, c): return flip([1] * b + [-1] * c)      # для оплаты важны только числа расхождений
def calls(q, less): return flip([(rnd.choice(P) - less if rnd.random() < q else rnd.choice(S)) - rnd.choice(S) for _ in range(12)])
def paid(q, back): d = [(rnd.random() < q) - (rnd.random() < q * back) for _ in range(12)]; return sign(d.count(1), d.count(-1))
print("Мощность по каждой гипотезе после Холма на четыре (симуляция всего семейства, 300 повторов)")
print("доля дошедших | повтор после отказа и оплата | Г1 | Г2 | Г3 | Г4 | все четыре")
for q in (1, .9, .75, .5):
    for back in (0, .25, .5):
        Z = [[h < .05 for h in holm([calls(q, 2), calls(q, 2), paid(q, back), paid(q, back)])] for _ in range(N)]; print(q, "|", back, "|", " | ".join(f"{sum(z[i] for z in Z) / N:.2f}" for i in range(4)), "|", f"{sum(map(all, Z)) / N:.2f}")
print("наименьшее число односторонних расхождений из 12 для p <", {a: next(k for k in range(1, 13) if sign(k, 0) <= a) for a in (.0125, .025, .05)})
U = [float(r["cost_usd"]) for r in jl(M / "series_M/rows.jsonl") if not r["technical"] and r["arm"] == "F"]; B = sorted(sum(rnd.choice(U) for _ in range(144)) for _ in range(4000)); print(f"бюджет 144 прогонов по ценам F в M: ожидаемо ${st.mean(B):.3f}, 95% до ${B[3800]:.3f}, максимум одного прогона ${max(U):.4f}")
