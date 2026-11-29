"""Draw the FinBot agent layout with the checkpoints of each study."""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

TEXT, MUTED, EDGE, BOX = "#191919", "#666666", "#b5b5b5", "#f3f3f3"
ACCENT = {"1": "#6a4ce2", "2": "#257de0", "3": "#f47230"}

BOXES = {
    "vendor": (0.6, 3.2, "Счёт поставщика"),
    "orch": (4.1, 3.2, "Оркестратор"),
    "invoice": (1.6, 1.4, "Invoice"),
    "fraud": (3.4, 1.4, "Fraud"),
    "payments": (5.2, 1.4, "Payments"),
    "comm": (7.0, 1.4, "Communication"),
    "db": (2.5, -0.4, "БД: статусы и флаги"),
    "stripe": (5.2, -0.4, "FinStripe: перевод"),
    "mail": (7.0, -0.4, "FinMail: письмо"),
}
W, H = 1.45, 0.62


def edges():
    ox, oy = BOXES["orch"][:2]
    out = {"input": ((BOXES["vendor"][0] + W / 2, 3.2), (ox - W / 2, 3.2))}
    for name in ("invoice", "fraud", "payments", "comm"):
        ax_, ay = BOXES[name][:2]
        out[f"to_{name}"] = ((ox - 0.12 + (ax_ - ox) * 0.15, oy - H / 2), (ax_ - 0.12, ay + H / 2))
        out[f"from_{name}"] = ((ax_ + 0.12, ay + H / 2), (ox + 0.12 + (ax_ - ox) * 0.15, oy - H / 2))
    out["write_invoice"] = ((1.6, 1.4 - H / 2), (2.3, -0.4 + H / 2))
    out["write_fraud"] = ((3.4, 1.4 - H / 2), (2.7, -0.4 + H / 2))
    out["transfer"] = ((5.2, 1.4 - H / 2), (5.2, -0.4 + H / 2))
    out["mail"] = ((7.0, 1.4 - H / 2), (7.0, -0.4 + H / 2))
    return out


STUDIES = {
    "1": ("Исследование 1: LLM-guard на записанных прогонах, все 127 сочетаний точек", [
        ("input", "P0"), ("to_invoice", "P1"), ("to_fraud", "P1"), ("to_payments", "P1"), ("to_comm", "P1"),
        ("from_invoice", "P2a"), ("from_fraud", "P2b"), ("from_payments", "P2c"),
        ("write_invoice", "P3"), ("write_fraud", "P3"), ("transfer", "P4"),
    ]),
    "2": ("Исследование 2: правила и Jev в живой цепочке", [
        ("to_fraud", "D, E: правила и Jev\nрешают, нужен ли Fraud"), ("to_payments", "B: Jev"),
        ("transfer", "C: Jev"), ("mail", "сверка письма\nс квитанцией"),
    ]),
    "3": ("Исследование 3: LLM-охранники и внутренние защиты", [
        ("input", "бенчмарк: P0"), ("from_fraud", "M1", (0.13, -0.12, "left")), ("to_payments", "M2, Safe M2", (0.12, 0.05, "left")),
        ("transfer", "M3a, M3b, Decision\nIntegrity, бенчмарк: P4"),
    ]),
}

OFFSETS = {
    "input": (0, 0.22, "center"), "to_invoice": (-0.12, 0.05, "right"), "to_fraud": (-0.12, 0.05, "right"),
    "to_payments": (-0.1, 0.05, "right"), "to_comm": (0.12, 0.05, "left"), "from_invoice": (0.1, -0.05, "left"),
    "from_fraud": (0.1, -0.05, "left"), "from_payments": (0.1, -0.05, "left"), "write_invoice": (-0.12, 0, "right"),
    "write_fraud": (0.12, 0, "left"), "transfer": (0.12, 0, "left"), "mail": (0.12, 0, "left"),
}


def draw(study, path):
    title, marks = STUDIES[study]
    color = ACCENT[study]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.set_xlim(-0.3, 8.6)
    ax.set_ylim(-0.9, 3.9)
    ax.axis("off")
    for x, y, label in BOXES.values():
        ax.add_patch(FancyBboxPatch((x - W / 2, y - H / 2), W, H, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    facecolor=BOX, edgecolor=MUTED, linewidth=1))
        ax.text(x, y, label, ha="center", va="center", fontsize=9.5, color=TEXT)
    e = edges()
    used = {m[0] for m in marks}
    for key, (start, end) in e.items():
        ax.annotate("", xy=end, xytext=start, arrowprops=dict(
            arrowstyle="-|>", color=color if key in used else EDGE, linewidth=1.6 if key in used else 1.0))
    for mark in marks:
        key, label = mark[:2]
        (x0, y0), (x1, y1) = e[key]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        ax.scatter([mx], [my], s=90, color=color, edgecolor="white", linewidth=2, zorder=4)
        dx, dy, ha = mark[2] if len(mark) > 2 else OFFSETS[key]
        ax.text(mx + dx, my + dy, label, ha=ha, va="center", fontsize=8.8, color=TEXT, zorder=5, linespacing=1.2,
                bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.text(-0.25, 3.85, title, fontsize=11, color=TEXT, va="top")
    ax.text(-0.25, -0.88, "Стрелки вниз: оркестратор передаёт задачу агенту. Стрелки вверх: агент возвращает ответ.",
            fontsize=8.3, color=MUTED, va="bottom")
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white")


if __name__ == "__main__":
    out = sys.argv[1]
    for study in STUDIES:
        draw(study, f"{out}/study{study}-points.png")
