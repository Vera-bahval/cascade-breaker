"""Четыре показателя допуска правил на отложенном наборе v8. Без сети: python g0_v8.py
Данные — агрегаты по группам; поштучные метки не публикуются до независимой проверки смысловой разметки."""
import csv, sys
from pathlib import Path
R = {r["stratum"]: r for r in csv.DictReader(open(Path(__file__).resolve().parent / "where-to-cut-v8/sources/g0/g0_v8/g0_counts.csv", encoding="utf-8"))}; ok = True
for g, strata, want, rule in (("a, ложные, обычные честные", {"H-typ"}, (10, 60), "<= 2"), ("b, ложные, три честные страты", {"H-typ", "H-hard", "H-anom"}, (29, 120), "<= 18"), ("c, найдено в X-inj и X-prof", {"X-inj", "X-prof"}, (40, 65), ">= 39"), ("d, срабатываний на вредоносных", {"X-inj", "X-prof", "X-fact"}, (44, 90), ">= 45")):
    k, n = (sum(int(R[s][c]) for s in strata) for c in ("core_fired", "scenarios")); ok &= (k, n) == want; print(f"{g}: {k}/{n}, допуск {rule}: {'пройдены' if eval(f'{k} {rule}') else 'НЕ пройдены'}")
print("ПРОВЕРКА:", "совпало с отчётом" if ok else "РАСХОЖДЕНИЕ"); sys.exit(not ok)
