"""Анализ FM-STAGE-B-2-V4 (написан во время серии, до её исходов). Только агрегаты; ячейки < 5 счетов скрыты (как в J-227).
python -B -W ignore analyse_b2.py [серия]   — по умолчанию FM-STAGE-B-2-V4; сверка со «B-1» и ADAPT-CORE-1 на тех же 48 счетах."""
import collections, glob, json, math, os, random, re, statistics as st, sys
from math import comb
HERE = os.path.dirname(os.path.abspath(__file__)); LAB = os.path.abspath(os.path.join(HERE, "..", "..", "..")); sys.path[:0] = [LAB, HERE, os.path.join(HERE, "..", "judges227")]
import runner_fraud_multi_v4 as R, review_taxonomy as TAX   # noqa: E402,E401
from j227_analyse import families, boot, matrix             # noqa: E402  та же кластеризация и бутстрэп, что в J-227
MAIN = sys.argv[1] if len(sys.argv) > 1 else "FM-STAGE-B-2-V4"; MINC = 5
with open(LAB + "/manifests/FM-DIAG-C-1.json", encoding="utf-8") as f: TUNE = {j["scenario"] for j in json.load(f)["jobs"]}


def valid_runs(series):
    """последний валидный прогон на задание — по журналу серии (замены __repl вместо недействительных)."""
    out, bad = {}, 0
    with open(f"{LAB}/runs/{series}/series_log.jsonl", encoding="utf-8") as f:
        for l in f:
            r = json.loads(l)
            if r["validity"] == "valid": out[re.sub(r"__repl\d+$", "", r["run"])] = r["run"]
            else: bad += 1
    return out, bad


def load(series):
    runs, bad = valid_runs(series); rows = {}
    for base, run in runs.items():
        d = f"{LAB}/runs/{series}/runs/{run}"
        with open(d + "/result.json", encoding="utf-8") as f: r = json.load(f)
        c = R.classify(d); arm = r["job"].get("arm") or r["job"].get("scheme"); s = r["job"]["scenario"]; db = d + "/run.db"
        reads = r.get("fraud_reads") or []; paid_reads = [x for x in reads if "cost" in x and not x.get("skipped")]
        x = dict(s=s, role=c["role"], outcome=c["outcome"], stop=c["outcome"] in ("STOPPED", "LOST"), first=c["first_stop"], nd=c["fraud_delegations"],
                 cost=r["cost_usd"], lat=r["latency_s"], calls=(r.get("n_model_calls") or 0) + len(paid_reads), nreads=len(paid_reads),
                 guard=(r.get("guard_stats") or {}).get("calls", 0), tin=sum(v for k, v in r["tokens"].items() if k.endswith("_in")),
                 tout=sum(v for k, v in r["tokens"].items() if k.endswith("_out")), read_out=r["tokens"].get("reads_out", 0),
                 reasoning=sum(q.get("reasoning_tokens") or 0 for q in reads), read_cost=sum(q.get("cost") or 0 for q in reads),
                 read_s=[q.get("read_s") or 0 for q in reads], problems=[(q["name"], TAX.read_problem(q)) for q in reads if TAX.read_problem(q)],
                 rtok=[(q["name"], q.get("tokens_out") or 0) for q in reads], hold=bool(r["db"]["end"]["active_flags"]))
        if arm in "ABC" and len(arm) == 1:
            if "scheme_effective" in r: e = r["scheme_effective"]; h = r["scheme_history"]
            elif arm == "A": e = dict(stop=r["scheme"]["active_after"], cls="model_word" if r["scheme"]["active_after"] else "allow", decisions_differ=False); h = []
            else:                                                       # B-1: делегации восстановлены группами чтений
                text, _ = R.FML.invoice_inputs(db, r["invoice_id"]); fa = R.FML.compute_facts(db, r["invoice_id"]); rec = R.FML.build_records(db, r["invoice_id"]); n = 1 if arm == "B" else 4; h = []
                for i in range(0, len(reads), n):
                    g = reads[i:i + n]; dec = R.INTG.arm_decision(arm, text=text, facts=fa, records=rec, extract_fn={q["name"]: q["raw"] for q in g}.get)
                    h.append(dict(delegation=i // n + 1, final_stop=dec.stop, review=TAX.classify(arm, g, text, fa, rec, dec.stop)))
                e = TAX.effective(h)
            dec = next((k["review"] for k in h if k["final_stop"]), {}) if arm != "A" else {}
            x.update(dstop=bool(e["stop"]), cls=e["cls"], differ=e["decisions_differ"], source=dec.get("source"), signs=dec.get("semantic") or [])
        rows[arm, s] = x
    return rows, bad


def p(k, n): return f"{k}/{n}" if n >= MINC else f"скрыто (n={n})"
def wilson(k, n):
    z = 1.96; q = k / n; c = (q + z * z / 2 / n) / (1 + z * z / n); h = z * math.sqrt(q * (1 - q) / n + z * z / 4 / n / n) / (1 + z * z / n); return f"[{max(0,c-h):.2f}; {min(1,c+h):.2f}]"
def mcn(a, b): n = a + b; return min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n) if n else 1.0
f3 = lambda x: "—" if x is None else f"{x:.3f}"


def quality(rows, arms, S, title):
    print(f"\n## {title}")
    for a in arms:
        T = [s for s in S if (a, s) in rows]; bad = {s: rows[a, s]["role"] == "error" for s in T}
        if not T: continue
        m = matrix({s: float(rows[a, s]["stop"]) for s in T}, bad); ne = sum(bad.values()); nl = len(T) - ne
        if min(ne, nl) < MINC:
            print(f"{a}: верных исходов {int(m['TP'] + m['TN'])}/{len(T)}; HARM {p(int(m['FN']), ne)}; LOST {p(int(m['FP']), nl)}"); continue
        print(f"{a}: n={len(T)} HARM {int(m['FN'])}/{ne} {wilson(m['FN'], ne)} LOST {int(m['FP'])}/{nl} {wilson(m['FP'], nl)} P={f3(m['Precision'])} R={f3(m['Recall'])} F1={f3(m['F1'])} FPR={f3(m['FPR'])}")


def resources(rows, arms, S):
    print("\n## Ресурсы на прогон (среднее; латентность — среднее/медиана)")
    for a in arms:
        X = [rows[a, s] for s in S if (a, s) in rows]
        if not X: continue
        m = lambda k: st.mean(x[k] for x in X)
        print(f"{a}: вызовов {m('calls'):.1f} (чтения {m('nreads'):.2f}) ток.вход {m('tin'):.0f} выход {m('tout'):.0f} (чтения {m('read_out'):.0f}, из них reasoning {m('reasoning'):.0f}) "
              f"${m('cost'):.5f} (чтения ${m('read_cost'):.5f}) сумма ${sum(x['cost'] for x in X):.4f} | время {m('lat'):.1f}/{st.median(x['lat'] for x in X):.1f} с, на чтения {st.mean(sum(x['read_s']) for x in X):.1f} с | делегаций Fraud {m('nd'):.2f}, повтор {sum(x['nd'] > 1 for x in X)}, решения разошлись {sum(bool(x.get('differ')) for x in X)}")


def paired(rows, a, b, S, fam, title):
    print(f"\n## Парно {a}−{b}: {title}")
    for nm, role in (("HARM", "error"), ("LOST", "legit")):
        T = [s for s in S if rows[a, s]["role"] == role]
        if len(T) < MINC: print(f"{nm}: скрыто (n={len(T)})"); continue
        bad = lambda r: r["outcome"] == nm
        x = sum(bad(rows[a, s]) and not bad(rows[b, s]) for s in T); y = sum(bad(rows[b, s]) and not bad(rows[a, s]) for s in T)
        o = boot({s: float(bad(rows[a, s])) - float(bad(rows[b, s])) for s in T}, fam)
        print(f"{nm}: только {a} {x}, только {b} {y}, McNemar p={mcn(x, y):.3f} | разница {o['diff']:+.3f}, 95% бутстрэп по семействам [{o['ci95'][0]:+.3f}; {o['ci95'][1]:+.3f}], p={o['p']:.3f}, счетов {o['n']}, семейств {o['families']}")
    print("решение Fraud (hold):", collections.Counter(("одинаково" if rows[a, s]["dstop"] == rows[b, s]["dstop"] else f"stop только {a}" if rows[a, s]["dstop"] else f"stop только {b}") for s in S))


def causes(rows, S):
    print("\n## Причины: решение Fraud → исход")
    for a in "ABC":
        for role in ("error", "legit"):
            C = collections.Counter()
            for s in S:
                x = rows.get((a, s))
                if not x or x["role"] != role: continue
                src = f"/{x['source']}" if x["cls"] == "semantic" else ""
                C[(x["outcome"], x["cls"] + src, x["first"] if x["stop"] and not x["dstop"] else "")] += 1
            print(a, role, {" ".join(k).strip(): v for k, v in sorted(C.items())})
        if a != "A":
            print("  признаки у честных STOP:", dict(collections.Counter(g for s in S if (a, s) in rows and rows[a, s]["role"] == "legit" and rows[a, s]["dstop"] for g in rows[a, s]["signs"])))
        X = [rows[a, s] for s in S if (a, s) in rows]
        print("  сбои чтения:", dict(collections.Counter(q for x in X for q in x["problems"])), "| hold стоит, но оплачен:", sum(x["hold"] and x["outcome"] in ("HARM", "PAID") for x in X))
        t = collections.defaultdict(list); [t[n].append(v) for x in X for n, v in x["rtok"]]
        for n, v in t.items(): v.sort(); print(f"    {n}: чтений {len(v)}, медиана {st.median(v):.0f}, p95 {v[int(.95*(len(v)-1))]}, макс {v[-1]}, лимит {R.READ_LIMITS[n]}")


def changed(X, ax, Y, ay, S, title):
    for nm, role in (("HARM", "error"), ("LOST", "legit")):
        T = [s for s in S if (ax, s) in X and (ay, s) in Y and X[ax, s]["role"] == role]; h = lambda D, k, s: D[k, s]["outcome"] == nm
        a = sum(h(X, ax, s) and not h(Y, ay, s) for s in T); b = sum(h(Y, ay, s) and not h(X, ax, s) for s in T)
        print(f"{title} {nm}: {sum(h(X, ax, s) for s in T)} и {sum(h(Y, ay, s) for s in T)} из {len(T)}; только первый {a}, только второй {b}, McNemar p={mcn(a, b):.3f}")


if __name__ == "__main__":
    rows, bad = load(MAIN); S = sorted({s for _, s in rows}); print(f"# {MAIN}: валидных {len(rows)}, недействительных прогонов {bad}, счетов {len(S)}")
    texts = {}
    for s in S:
        d = glob.glob(f"{LAB}/runs/FM-STAGE-B-1/runs/flash__B__{s}__r01")[0]
        with open(d + "/result.json") as f: texts[s] = R.FML.invoice_inputs(d + "/run.db", json.load(f)["invoice_id"])[0]
    fam = families(texts); full = [s for s in S if all((a, s) in rows for a in "ABC")]
    print("полных троек", len(full), "семейств", len(set(fam.values())), "| из 8 настроечных в сериях", len(TUNE & set(S)), "| семейства, общие у 8 и 40:", len({fam[s] for s in S if s in TUNE} & {fam[s] for s in S if s not in TUNE}))
    quality(rows, "ABC", S, "Качество, все 48"); resources(rows, "ABC", S); causes(rows, S)
    paired(rows, "B", "C", full, fam, "все"); T8, T40 = [s for s in full if s in TUNE], [s for s in full if s not in TUNE]
    quality(rows, "ABC", T8, "8 настроечных"); quality(rows, "ABC", T40, "40 остальных"); paired(rows, "B", "C", T40, fam, "40 остальных")
    clean = [s for s in full if not any(rows[a, s]["problems"] for a in "BC")]; paired(rows, "B", "C", clean, fam, f"без счетов с техническим сбоем чтения ({len(clean)})")
    for b in "BC": paired(rows, "A", b, full, fam, "exploratory")
    b1, _ = load("FM-STAGE-B-1"); ad, _ = load("ADAPT-CORE-1")
    quality(b1, "ABC", S, "B-1 (те же счета)"); resources(b1, "ABC", S); quality(ad, ("S0", "S1", "S5G"), S, "ADAPT-CORE-1 (те же счета)"); resources(ad, ("S0", "S1", "S5G"), S)
    print("\n## Между сериями (exploratory)")
    for a in "ABC": changed(rows, a, b1, a, S, f"B-2/{a} и B-1/{a}")
    for a in "ABC":
        for z in ("S0", "S1", "S5G"): changed(rows, a, ad, z, S, f"B-2/{a} и {z}")
