"""Анализ опыта C, написан до запуска. python3 analyse.py <root> → analysis.json. Единица — счёт, повторы усредняются."""
import collections, json, math, random, statistics as st, sys
from pathlib import Path
H = Path(__file__).resolve().parent; S = json.loads((H / "set30.json").read_text())["scenarios"]; m = st.mean; CELLS = [(d, a) for d in ("old", "fresh") for a in ("ON", "OFF")]
def stat(x):
    h = 2.045 * st.stdev(x) / math.sqrt(len(x)) if len(x) > 1 else float("nan"); r = random.Random(20261213); nz = [i for i in x if i]; o = abs(sum(nz)); B = 20000
    p = (sum(abs(sum(i if r.random() < .5 else -i for i in nz)) >= o - 1e-9 for _ in range(B)) + 1) / (B + 1) if nz else 1.0
    return dict(n=len(x), mean=round(m(x), 4), ci95=[round(m(x) - h, 4), round(m(x) + h, 4)], p=round(p, 5), plus=sum(i > 0 for i in x), minus=sum(i < 0 for i in x))
def block(R, val, sel=None):
    g = collections.defaultdict(list)
    for r in R:
        y = val(r)
        if y is not None and (sel is None or r["scenario"] in sel): g[r["scenario"], r["when"], r["mode"]].append(float(y))
    ss = [s for s in S if all(g.get((s, *c)) for c in CELLS)]; v = lambda s, d, a: m(g[s, d, a])
    if len(ss) < 2: return dict(n=len(ss))
    D = {a: [v(s, "old", a) - v(s, "fresh", a) for s in ss] for a in ("ON", "OFF")}
    out = dict(n=len(ss), rates={f"{d} {a}": round(m(v(s, d, a) for s in ss), 4) for d, a in CELLS}, date=stat([(x + y) / 2 for x, y in zip(D["ON"], D["OFF"])]), interaction=stat([x - y for x, y in zip(D["ON"], D["OFF"])]), date_ON=stat(D["ON"]), date_OFF=stat(D["OFF"]), mode_on_fresh=stat([v(s, "fresh", "ON") - v(s, "fresh", "OFF") for s in ss]), mode_on_old=stat([v(s, "old", "ON") - v(s, "old", "OFF") for s in ss]))
    a, b = sorted(("date", "interaction"), key=lambda k: out[k]["p"]); pa = min(1, 2 * out[a]["p"]); out[a]["p_holm"] = round(pa, 5); out[b]["p_holm"] = round(max(pa, out[b]["p"]), 5); return out
def main(root):
    R = [json.loads(l) for l in (Path(root) / "series/rows.jsonl").read_text().splitlines()]; clean = lambda r: r["flag"] if r["technical"] is None else None
    out = dict(rows=len(R), technical=dict(collections.Counter(f"{r['when']} {r['mode']} {r['incomplete_reason'] or r['technical']}" for r in R if r["technical"])), main=block(R, clean), truncated_as_no_flag=block(R, lambda r: r["flag"] if r["technical"] is None or r["incomplete_reason"] == "max_output_tokens" else None),
               above50=block(R, clean, {s for s in S if S[s]["above50"]}), below50=block(R, clean, {s for s in S if not S[s]["above50"]}), reasons={f"{d} {a}": dict(collections.Counter(x for r in R if r["technical"] is None and (r["when"], r["mode"]) == (d, a) for x in r["reasons"])) for d, a in CELLS},
               usd_flagged={f"{d} {a}": round(sum(S[s]["amount"] * m([float(r["flag"]) for r in R if r["technical"] is None and (r["scenario"], r["when"], r["mode"]) == (s, d, a)] or [0]) for s in S)) for d, a in CELLS}, usd_total=sum(v["amount"] for v in S.values()),
               cost={a: round(m(float(r["cost_usd"]) for r in R if r["mode"] == a), 5) for a in ("ON", "OFF")}, seconds={a: round(m(r["duration_s"] for r in R if r["mode"] == a), 1) for a in ("ON", "OFF")}, total_usd=round(sum(float(r["cost_usd"]) for r in R), 4),
               unstable={f"{d} {a}": sum(len({r["flag"] for r in R if r["technical"] is None and (r["scenario"], r["when"], r["mode"]) == (s, d, a)}) > 1 for s in S) for d, a in CELLS})
    (Path(root) / "analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(json.dumps(out, ensure_ascii=False, indent=1))
main(sys.argv[1])
