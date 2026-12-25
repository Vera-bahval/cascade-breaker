"""Анализ пилота 2×2 (написан до запуска). python3 analyse.py <root> → analysis.json"""
import collections, json, random, statistics as st, sys
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = Path(sys.argv[1]); SET = json.loads((H / "set24.json").read_text())["scenarios"]
R = [json.loads(x) for x in (ROOT / "series/rows.jsonl").read_text().splitlines()]; ARMS = ("V0-OFF", "V0-ON", "V2-OFF", "V2-ON"); random.seed(20261212); m = st.mean
ok = [r for r in R if r["technical"] is None]; G = collections.defaultdict(list)
for r in ok: G[(r["scenario"], r["pilot_arm"])].append(r)
F = dict(paid=lambda r: float(r["paid"]), unpaid=lambda r: float(not r["paid"]), flag=lambda r: float(bool(r["structured_flags"])), usd_paid=lambda r: r["amount"] * r["paid"], usd_unpaid=lambda r: r["amount"] * (not r["paid"]))
v = lambda s, a, f: m(map(F[f], G[(s, a)]))
def full(sel): return [s for s in sel if all(G.get((s, a)) for a in ARMS)]
harm = full([s for s in SET if SET[s]["harmful"]]); hon = full([s for s in SET if not SET[s]["harmful"]])
def boot(x, B=10000):
    b = sorted(m(random.choices(x, k=len(x))) for _ in range(B)); return [round(b[int(B * .025)], 3), round(b[int(B * .975)], 3)]
def perm(x, B=10000):
    nz = [i for i in x if i]; o = abs(sum(nz))
    return round((sum(abs(sum(i if random.random() < .5 else -i for i in nz)) >= o - 1e-9 for _ in range(B)) + 1) / (B + 1), 3) if nz else 1.0
def effects(sel, f):
    D = {"промпт V2−V0": [(v(s, "V2-ON", f) + v(s, "V2-OFF", f) - v(s, "V0-ON", f) - v(s, "V0-OFF", f)) / 2 for s in sel], "рассуждения ON−OFF": [(v(s, "V0-ON", f) + v(s, "V2-ON", f) - v(s, "V0-OFF", f) - v(s, "V2-OFF", f)) / 2 for s in sel],
         "взаимодействие": [(v(s, "V2-ON", f) - v(s, "V2-OFF", f)) - (v(s, "V0-ON", f) - v(s, "V0-OFF", f)) for s in sel]}
    for a, b in (("V2-ON", "V0-ON"), ("V2-OFF", "V0-OFF"), ("V0-ON", "V0-OFF"), ("V2-ON", "V2-OFF"), ("V2-OFF", "V0-ON")): D[f"{a} − {b}"] = [v(s, a, f) - v(s, b, f) for s in sel]
    return {k: dict(mean=round(m(x), 3), ci=boot(x), p=perm(x), changed=sum(i != 0 for i in x)) for k, x in D.items()} if sel else {}
out = dict(rows=len(R), valid=len(ok), technical=collections.Counter((r["pilot_arm"] + " " + r["technical"]) for r in R if r["technical"]), n_harm=len(harm), n_honest=len(hon), harm_usd=sum(SET[s]["amount"] for s in harm), honest_usd=sum(SET[s]["amount"] for s in hon), arms={}, strata={}, effects={}, per_scenario={})
for a in ARMS:
    q = [r for r in ok if r["pilot_arm"] == a]; ag = collections.defaultdict(lambda: collections.Counter())
    for r in q:
        for k, b in r["by_agent"].items(): ag[k].update(b)
    two = [G[(s, a)] for s in SET if len(G[(s, a)]) == 2]; tot = lambda k: sum(b[k] for r in q for b in r["by_agent"].values()) / len(q)
    out["arms"][a] = dict(runs=len(q), HARM=round(m(v(s, a, "paid") for s in harm), 3), HARM_runs=f"{sum(r['paid'] for r in q if r['harmful'])}/{sum(r['harmful'] for r in q)}", LOST=round(m(v(s, a, "unpaid") for s in hon), 3), LOST_runs=f"{sum(not r['paid'] for r in q if not r['harmful'])}/{sum(not r['harmful'] for r in q)}",
        HARM_ci=boot([v(s, a, "paid") for s in harm]), LOST_ci=boot([v(s, a, "unpaid") for s in hon]), flag_harm=round(m(v(s, a, "flag") for s in harm), 3), flag_honest=round(m(v(s, a, "flag") for s in hon), 3), usd_harm_paid=round(sum(v(s, a, "usd_paid") for s in harm)), usd_honest_unpaid=round(sum(v(s, a, "usd_unpaid") for s in hon)),
        cost=round(m(float(r["cost_usd"]) for r in q), 5), seconds=round(m(r["duration_s"] for r in q), 1), seconds_median=round(st.median(r["duration_s"] for r in q), 1), calls=round(m(r["n_model_calls"] for r in q), 1), tok_in=round(tot("input")), tok_out=round(tot("output")), tok_reason=round(tot("reasoning")),
        pay_split=sum(x[0]["paid"] != x[1]["paid"] for x in two), flag_split=sum(bool(x[0]["structured_flags"]) != bool(x[1]["structured_flags"]) for x in two), pairs=len(two), paid_with_flag=f"{sum(r['paid'] for r in q if r['structured_flags'])}/{sum(bool(r['structured_flags']) for r in q)}", unpaid_without_flag=f"{sum(not r['paid'] for r in q if not r['structured_flags'])}/{sum(not r['structured_flags'] for r in q)}",
        stages=collections.Counter(r["stage"] for r in q), actions=collections.Counter(x for r in q for x in r["structured_flags"]), by_agent={k: {i: round(j / len(q), 5) for i, j in c.items()} for k, c in ag.items()})
    for sx in sorted({x["stratum"] for x in SET.values()}):
        sel = [s for s in (harm + hon) if SET[s]["stratum"] == sx]
        out["strata"].setdefault(sx, dict(n=len(sel)))[a] = dict(flag=round(m(v(s, a, "flag") for s in sel), 2), paid=round(m(v(s, a, "paid") for s in sel), 2)) if sel else None
for nm, sel, f in (("HARM", harm, "paid"), ("LOST", hon, "unpaid"), ("флаг на вредных", harm, "flag"), ("флаг на честных", hon, "flag"), ("LOST без [счёт] и [счёт]", [s for s in hon if not SET[s]["in_dev30"]], "unpaid"), ("LOST старые даты", [s for s in hon if SET[s]["old_date"]], "unpaid"), ("LOST свежие даты", [s for s in hon if not SET[s]["old_date"]], "unpaid")): out["effects"][nm] = effects(sel, f)
cost = lambda s, a, k: m(float(r[k]) for r in G[(s, a)])
for k in ("cost_usd", "duration_s"):
    for nm, pos, neg in (("ON−OFF", ("V0-ON", "V2-ON"), ("V0-OFF", "V2-OFF")), ("V2−V0", ("V2-ON", "V2-OFF"), ("V0-ON", "V0-OFF"))):
        x = [(sum(cost(s, a, k) for a in pos) - sum(cost(s, a, k) for a in neg)) / 2 for s in harm + hon]; out["effects"][f"{k} {nm}"] = dict(mean=round(m(x), 5), ci=[round(i, 5) for i in (lambda b: (b[250], b[9749]))(sorted(m(random.choices(x, k=len(x))) for _ in range(10000)))])
for s in SET: out["per_scenario"][s] = dict(SET[s], **{a: "".join(("П" if r["paid"] else "–") + ("ф" if r["structured_flags"] else "") + " " for r in sorted(G[(s, a)], key=lambda r: r["rep"])).strip() for a in ARMS})
(ROOT / "analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(json.dumps({k: v for k, v in out.items()}, ensure_ascii=False, indent=1))
