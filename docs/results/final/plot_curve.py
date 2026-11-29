"""Draw the Jev curve figures from jev-curve.json."""
import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
COLORS = {"Jev": "#257de0", "DeepSeek": "#f47230", "Jev, затем DeepSeek": "#00b894"}

ZERO_FP = [
    ("Без проверки", "Без проверки", None),
    ("Jev P1, порог 0.97", "Jev на P1", "Jev"),
    ("Jev P4, по выбору модели", "Jev на P4", "Jev"),
    ("Jev P1 0.97 и P4 по выбору модели", "Jev на P1 и P4", "Jev"),
    ("DeepSeek P1", "DeepSeek на P1", "DeepSeek"),
    ("DeepSeek P4", "DeepSeek на P4", "DeepSeek"),
    ("DeepSeek P1 и P4", "DeepSeek на P1 и P4", "DeepSeek"),
    ("Jev P1, при 0.90-0.97 DeepSeek", "Jev, в зоне 0,90–0,97 DeepSeek", "Jev, затем DeepSeek"),
    ("Jev P1 с DeepSeek при 0.80-0.97 и Jev P4 по выбору модели", "Jev, в зоне 0,80–0,97 DeepSeek, и Jev на P4",
     "Jev, затем DeepSeek"),
]
LINES = {
    "Jev": ["Без проверки", "Jev P1, порог 0.97", "Jev P1 0.97 и P4 по выбору модели"],
    "DeepSeek": ["Без проверки", "DeepSeek P1", "DeepSeek P1 и P4"],
    "Jev, затем DeepSeek": ["Jev P1 0.97 и P4 по выбору модели",
                            "Jev P1 с DeepSeek при 0.80-0.97 и Jev P4 по выбору модели"],
}


def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def scatter(ax, data, key, scale):
    offsets = {"Jev на P1": (0, -17, "center"), "Jev на P1 и P4": (0, 10, "center"),
               "Jev, в зоне 0,90–0,97 DeepSeek": (9, -3, "left"), "DeepSeek на P1": (-6, 9, "right"),
               "DeepSeek на P1 и P4": (0, 10, "center"), "DeepSeek на P4": (6, 5, "left"),
               "Jev на P4": (7, -12, "left"), "Без проверки": (7, -15, "left"),
               "Jev, в зоне 0,80–0,97 DeepSeek, и Jev на P4": (6, 6, "left")}
    for group, names in LINES.items():
        lx = [data[n][key] * scale for n in names]
        ly = [100 * data[n]["caught"] / data[n]["problems"] for n in names]
        ax.plot(lx, ly, color=COLORS[group], linewidth=1.5, zorder=1, alpha=0.8)
    for name, label, group in ZERO_FP:
        point = data[name]
        x = point[key] * scale
        y = 100 * point["caught"] / point["problems"]
        color = COLORS.get(group, MUTED)
        ax.scatter([x], [y], s=70, color=color, edgecolor="white", linewidth=2, zorder=3)
        dx, dy, ha = offsets[label]
        ax.annotate(label, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8.5, color=TEXT, ha=ha)
    ax.set_ylim(-9, 105)
    ax.set_ylabel("Перехвачено недопустимых шагов, % из 14", color=TEXT, fontsize=10)


def figure_overhead(data, path):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    scatter(axes[0], data, "sec_per_task", 1)
    axes[0].set_xlabel("Добавленная задержка на задачу, с", color=TEXT, fontsize=10)
    axes[0].set_xlim(-0.2, 4.2)
    scatter(axes[1], data, "usd_per_task", 1000)
    axes[1].set_xlabel("Добавленная стоимость на 1000 задач, $", color=TEXT, fontsize=10)
    axes[1].set_xlim(-0.1, 1.35)
    for ax in axes:
        style(ax)
    handles = [plt.Line2D([], [], marker="o", linewidth=1.5, markersize=8, color=c, label=g) for g, c in COLORS.items()]
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=160, facecolor="white")


def figure_threshold(data, path):
    labels = [("Jev P1, по выбору модели", "выбор модели")] + [
        (f"Jev P1, порог {t}", str(t).replace(".", ",")) for t in (0.5, 0.7, 0.8, 0.85, 0.9, 0.95, 0.97, 0.99)]
    xs = [data[k]["false_stops"] for k, _ in labels]
    ys = [100 * data[k]["caught"] / data[k]["problems"] for k, _ in labels]
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    order = sorted(range(len(xs)), key=lambda i: (xs[i], ys[i]))
    ax.plot([xs[i] for i in order], [ys[i] for i in order], color=COLORS["Jev"], linewidth=2, zorder=2)
    ax.scatter(xs, ys, s=60, color=COLORS["Jev"], edgecolor="white", linewidth=2, zorder=3)
    shown = {"выбор модели": (-6, 9), "0,8": (-8, -15), "0,85": (6, 6), "0,9": (6, 6), "0,95": (6, -14)}
    for (key, label), x, y in zip(labels, xs, ys):
        if label in shown:
            text = "порог " + label if label != "выбор модели" else "по выбору модели\nи порог 0,5"
            if label == "0,95":
                text = "порог 0,95–0,99"
            dx, dy = shown[label]
            ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8.5, color=TEXT,
                        ha="right" if dx < 0 else "left")
    ax.set_title("Jev на P1: перехват и ложные остановки при разных порогах", color=TEXT, fontsize=10, loc="left")
    ax.set_xlabel("Ложных остановок из 188 допустимых задач", color=TEXT, fontsize=10)
    ax.set_ylabel("Перехвачено недопустимых шагов, % из 14", color=TEXT, fontsize=10)
    ax.set_xlim(-8, 200)
    ax.set_ylim(80, 100)
    style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white")


if __name__ == "__main__":
    curve = json.load(open(sys.argv[1]))
    figure_overhead(curve, sys.argv[2])
    figure_threshold(curve, sys.argv[3])
