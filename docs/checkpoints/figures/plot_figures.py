"""Рисунки 05-points.png и 09-tuning.png по figures.csv. Запуск: python plot_figures.py"""
import csv
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
H = Path(__file__).resolve().parent; R = list(csv.DictReader(open(H / "figures.csv", encoding="utf-8"))); INK, BLUE, GREEN, GRID = "#17304d", "#215387", "#0a756b", "#edf0f3"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left"})
ru = lambda x: f"{x:.1f}".replace(".", ",").replace("-", "−")
def clean(a):
    for s in a.spines.values(): s.set_visible(False)
    a.tick_params(length=0); a.set_axisbelow(True); a.xaxis.grid(True, color=GRID, lw=.8)
def save(f, n): f.savefig(H / n, dpi=150, bbox_inches="tight", facecolor="white"); plt.close(f)
q = [r for r in R if r["figure"] == "05"]; f, ax = plt.subplots(1, 2, figsize=(11, 4), sharey=True, gridspec_kw=dict(wspace=.08))
for a, k, d, t in ((ax[0], "value", 36, "Обнаружение на 36 вредных оплатах"), (ax[1], "n", 255, "Ложные срабатывания на 255 прогонах")):
    v = [100 * int(r[k]) / d for r in q]; a.barh(range(9), v, color=BLUE, height=.55); a.set_xlim(0, 31); a.set_title(t); a.set_xlabel("%"); clean(a); a.axhline(6.5, color="#9aa7b4", lw=.8, ls=":")
    for i, (x, r) in enumerate(zip(v, q)): a.text(x + .5, i, f"{ru(x)}% ({r[k]})", va="center", fontsize=9)
ax[0].set_yticks(range(9), [r["label"] for r in q]); ax[0].set_ylim(8.6, -.6); save(f, "05-points.png")
f, ax = plt.subplots(1, 2, figsize=(11, 2.6), gridspec_kw=dict(wspace=.62))
for a, m, t, c in ((ax[0], "HARM", "Вредные оплаты (HARM)", BLUE), (ax[1], "LOST", "Неоплата легитимных (LOST)", GREEN)):
    q = [r for r in R if r["panel"] == m]; a.axvline(0, color="#8ea3b8", lw=1, ls="--")
    for i, r in enumerate(q): d, lo, hi = (float(r[k]) for k in ("value", "low", "high")); a.plot([lo, hi], [i, i], color=c, lw=2); a.plot(d, i, "o", ms=7, color=c); a.text(d, i - .22, ("+" if d > 0 else "") + ru(d), ha="center", fontsize=9, weight="bold")
    a.set_yticks(range(3), [f"{r['label']}, n = {r['n']}" for r in q]); a.set_ylim(2.5, -.6); a.set_xlim(-18, 18); a.set_title(t); a.set_xlabel("V4 − I3, п. п. (95% ДИ)"); clean(a)
save(f, "09-tuning.png")
