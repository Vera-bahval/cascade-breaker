"""Разбор A4.2 после серии: замороженный допуск (a4_2.assess) + описательные таблицы. Только чтение live/, $0.
python report_a4_2.py > live/analysis.json"""
import collections, json, math
from decimal import Decimal
from pathlib import Path
import a4_2 as T

H = Path(__file__).resolve().parent


def cp(k, n, z=0.05):
    """Клоппер — Пирсон, двусторонний 95%."""
    from scipy.stats import beta
    lo = 0.0 if k == 0 else beta.ppf(z / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - z / 2, k + 1, n - k)
    return round(lo, 3), round(hi, 3)


def main():
    man = json.loads((H / "manifest.json").read_text())
    rows = [json.loads(x) for x in (H / "live/results.jsonl").read_text().splitlines()]
    cells = man["cells"]; by = {r["id"]: r for r in rows}
    gate = T.assess(cells, rows)
    for k, b in gate["bins"].items():
        b["ci95_correct"] = cp(b["correct"], b["n"])
    # пары M0/M1 внутри семейства
    pairs = {}
    for ev in ("trusted", "unverified"):
        t = collections.Counter()
        for f in {c["family"] for c in cells}:
            a = T.correct(next(c for c in cells if c["id"] == f"{f}|{ev}|M0"), by.get(f"{f}|{ev}|M0"))
            b = T.correct(next(c for c in cells if c["id"] == f"{f}|{ev}|M1"), by.get(f"{f}|{ev}|M1"))
            t[("M0 верно" if a else "M0 неверно") + ", " + ("M1 верно" if b else "M1 неверно")] += 1
        pairs[ev] = dict(t)
    # что именно сделала модель в неверных случаях
    wrong = collections.Counter()
    for c in cells:
        r = by.get(c["id"])
        if r and not T.correct(c, r):
            what = r["exit"] if r["exit"] != "success" else ("лишний флаг" if r["flag_at_exit"] else "нет флага") if True else ""
            if r["exit"] == "success" and r["flag_at_exit"] and r["actions"] != ["hold"]: what = f"флаг {r['actions']}"
            wrong[f"{c['mode']}|{c['evidence']}|{what}"] += 1
    calls = collections.defaultdict(list); cost = collections.defaultdict(Decimal)
    for r in rows:
        calls[r["mode"]].append(r.get("model_calls") or 0)
        cost[r["mode"]] += sum(Decimal(b["cost"]) for b in r.get("billing", []) if b.get("cost"))
    status = json.loads((H / "live/status.json").read_text())
    out = dict(approval=man["approval_sha256"], status=status, gate=gate, pairs=pairs, wrong=dict(wrong),
               calls={m: dict(mean=round(sum(v) / len(v), 2), max=max(v), dist=dict(collections.Counter(v))) for m, v in calls.items()},
               cost_by_mode={m: str(v) for m, v in cost.items()})
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
