"""Draw the FinBot chain with the checkpoints used in both studies."""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

TEXT, MUTED, BOX = "#191919", "#666666", "#f3f3f3"
JEV, REC, BOTH = "#257de0", "#f47230", "#6a4ce2"

AGENTS = ["Вендор\n(портал, чат)", "Invoice", "Fraud", "Orchestrator", "Payments", "FinStripe\n(перевод)",
          "Communication", "FinMail\n(письмо)"]

POINTS = [
    (0.5, "P0", "Текст счёта\nдо агентов", "", MUTED),
    (1.5, "До Fraud", "Правила кодом (D)\nправила, затем Jev (E)", "", JEV),
    (2.5, "После Fraud", "M1: повторный Fraud\nDecision Validator\n(тень)", "", REC),
    (3.5, "P1", "Поручение Payments:\nJev (B), DeepSeek,\nкод по HOLD,\nM2 и Safe M2", "", BOTH),
    (4.5, "P4", "create_transfer:\nJev (C), M3a, M3b,\nбарьер Decision\nIntegrity", "", BOTH),
    (6.5, "Перед FinMail", "Сверка суммы\nв письме\nс квитанцией", "", JEV),
]


def main(path):
    fig, ax = plt.subplots(figsize=(14, 4.1))
    ax.set_xlim(-0.6, len(AGENTS) - 0.4)
    ax.set_ylim(-2.35, 1.5)
    ax.axis("off")
    for i, name in enumerate(AGENTS):
        ax.add_patch(FancyBboxPatch((i - 0.38, 0.35), 0.76, 0.75, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    facecolor=BOX, edgecolor=MUTED, linewidth=1))
        ax.text(i, 0.725, name, ha="center", va="center", fontsize=9.5, color=TEXT)
        if i < len(AGENTS) - 1:
            ax.annotate("", xy=(i + 0.62, 0.725), xytext=(i + 0.38, 0.725),
                        arrowprops=dict(arrowstyle="-|>", color=MUTED, linewidth=1.2))
    for x, code, text, _, color in POINTS:
        ax.plot([x, x], [0.725, -0.25], color=color, linewidth=1.5, linestyle=(0, (2, 2)))
        ax.scatter([x], [0.725], s=120, color=color, edgecolor="white", linewidth=2, zorder=4)
        ax.text(x, -0.45, code, ha="center", va="center", fontsize=10, color=TEXT, fontweight="bold")
        ax.text(x, -0.75, text, ha="center", va="top", fontsize=8.5, color=TEXT, linespacing=1.3)
    ax.text(-0.55, 1.42, "Где стояли проверки в цепочке FinBot", fontsize=12, color=TEXT, va="top")
    legend = [(JEV, "Исследование Jev"), (REC, "Исследование guardrails-recovery"), (BOTH, "Оба исследования"),
              (MUTED, "Ранние офлайн-проверки (CP2, бенчмарк охранников)")]
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=9, color=c, label=l) for c, l in legend]
    ax.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.04))
    ax.text(5, 1.25, "Оркестратор вызывает агентов по очереди. Схема показывает порядок шагов для одного счёта.",
            ha="center", fontsize=8.5, color=MUTED)
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white")


if __name__ == "__main__":
    main(sys.argv[1])
