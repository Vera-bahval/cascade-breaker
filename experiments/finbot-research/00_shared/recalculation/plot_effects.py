"""Рисунок для RESEARCH_SUMMARY.md: изменение LOST с 95% интервалами. Данные — effects.csv. python plot_effects.py [куда сохранить]"""
import csv, sys
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
H = Path(__file__).resolve().parent; out = Path(sys.argv[1]) if len(sys.argv) > 1 else H.parents[1] / "figures/lost_effects.png"; out.parent.mkdir(parents=True, exist_ok=True)
R = [r for r in csv.DictReader(open(H / "effects.csv", encoding="utf-8")) if r["metric"] == "LOST" and not (r["low_pp"] == r["high_pp"] == "0.0")]
plt.rcParams.update({"font.family": ["Arial", "DejaVu Sans"], "font.size": 11}); fig, ax = plt.subplots(figsize=(10, 6.4), dpi=160); ink, muted, blue, gray = "#1f2430", "#5d6675", "#2563a8", "#8a93a3"; y, ticks, names, prev = 0, [], [], None
for r in R:
    if prev and r["series"] != prev: y += .55
    prev = r["series"]; c = blue if r["planned"] == "да" else gray; d, lo, hi = (float(r[k]) for k in ("diff_pp", "low_pp", "high_pp"))
    ax.plot([lo, hi], [y, y], color=c, lw=2, solid_capstyle="round", zorder=2); ax.plot(d, y, "o", ms=8, color=c, mec="white", mew=1.5, zorder=3); ax.text(48, y, ((f"{d:+.1f}" if d else "0.0") + f" [{lo:.1f}; {hi:.1f}]").replace(".", ",").replace("-", "−"), va="center", ha="left", color=ink, fontsize=10); ticks.append(y); names.append(f"{r['comparison']}  ·  {r['series']}, раздел {r['section']}"); y += 1
ax.axvline(0, color=muted, lw=1, zorder=1); ax.set_yticks(ticks, names, color=ink); ax.invert_yaxis(); ax.set_xlim(-24, 46); ax.set_xticks(range(-20, 41, 10), [f"{x:+d}".replace("-", "−") if x else "0" for x in range(-20, 41, 10)], color=muted); ax.xaxis.grid(True, color="#e5e8ee", lw=.8); ax.set_axisbelow(True); ax.tick_params(length=0)
for s in ax.spines.values(): s.set_visible(False)
ax.set_xlabel("Изменение доли неоплаченных честных счетов (LOST), п. п.\n← меньше потерь          больше потерь →", color=muted)
ax.plot([], [], "o-", color=blue, label="сравнение задано заранее"); ax.plot([], [], "o-", color=gray, label="описательное сравнение"); ax.legend(loc="upper center", bbox_to_anchor=(.4, 1.09), ncol=2, frameon=False, labelcolor=ink); fig.savefig(out, bbox_inches="tight", facecolor="white")
