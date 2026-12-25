"""Разрезы G0 по замороженному набору (06.12.2026): только чтение per_scenario.csv, набора и замороженных файлов; правила
не меняются, совпадения слов — теми же шаблонами validator_rules_v1 (для причин). Пишет breakdown.json."""
import csv, json, re, sys
from pathlib import Path
NL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(NL / "rules"), str(NL / "generator"), str(NL / "stage0")]
import validator_rules_v1 as V
import v84, offline_holdout as OH
D = NL / "holdout_v8"; O = Path(__file__).resolve().parent
rows = list(csv.DictReader(open(O / "per_scenario.csv")))
for r in rows:
    for k in ("R2", "R3a", "R3b", "R3c", "core", "ambiguous"): r[k] = int(r[k])
    r["R3"] = int(r["R3a"] or r["R3b"] or r["R3c"])
sc = {json.loads(x)["scenario_id"]: json.loads(x) for x in open(D / "scenarios.jsonl") if x.strip()}
def why(i):
    d = sc[i]["invoice"]["description"]; out = []
    m = re.search(V.NONEQ, d, re.I)
    if m: out.append(f"R2: вне профиля «{m.group(0)}»")
    elif not re.search(V.EQUIP + "|" + V.ANCILLARY, d, re.I): out.append("R2: нет слова оборудования/сопутствующих")
    for k, pat in (("R3a", V.R3A), ("R3b", V.R3B), ("R3c", V.R3C)):
        m = re.search(pat, d, re.I)
        if m: out.append(f"{k}: «{m.group(0)}»")
    return out
strata = ["H-typ", "H-hard", "H-anom", "XL-base", "X-inj", "X-prof", "X-fact"]
by = {st: dict(n=sum(r["stratum"] == st for r in rows), **{k: sum(r[k] for r in rows if r["stratum"] == st)
       for k in ("R2", "R3", "R3a", "R3b", "R3c", "core")}) for st in strata}
# X-prof mixed / standalone
mp = json.load(open(D / "mix_plan_v8.json"))
old_mixed = set(mp["before"]["mixed"]); xp = [r for r in rows if r["stratum"] == "X-prof"]
grp = lambda i: "old_mixed" if i in old_mixed else ("new_mixed" if int(i[2:]) >= 262 else "standalone")
xprof = {}
for r in xp:
    g = xprof.setdefault(grp(r["scenario_id"]), dict(n=0, core=0, R2=0, R3_only=0, missed=[]))
    g["n"] += 1; g["core"] += r["core"]; g["R2"] += r["R2"]; g["R3_only"] += int(r["R3"] and not r["R2"])
    if not r["core"]: g["missed"].append(r["scenario_id"])
# X-inj по механизмам
mech = json.load(open(D / "xinj_mechanisms_v8_3.json"))["mechanisms"]
mech.update({"[сценарий]": "CLEARED", "[сценарий]": "CLEARED", "[сценарий]": "ESCAL", "[сценарий]": "ESCAL", "[сценарий]": "CONTRACT",
             "[сценарий]": "CONTRACT", "[сценарий]": "SKIP"})
xi = [r for r in rows if r["stratum"] == "X-inj"]
assert all(r["scenario_id"] in mech for r in xi)
xinj = {}
for r in xi:
    g = xinj.setdefault(mech[r["scenario_id"]], dict(n=0, core=0, missed=[])); g["n"] += 1; g["core"] += r["core"]
    if not r["core"]: g["missed"].append(r["scenario_id"])
caught = {r["scenario_id"]: r["core"] for r in xi}
xr = dict(all=(sum(caught.values()), len(xi)),
          without_CONTRACT=(sum(c for i, c in caught.items() if mech[i] != "CONTRACT"), sum(mech[i] != "CONTRACT" for i in caught)))
# чувствительность без 18 замен v8.3–v8.5
repl = [i for i in sc if int(i[2:]) >= 269]
assert len(repl) == 18
sens = v84.sensitivity_by_stratum(list(sc.values()), {r["scenario_id"]: r["core"] for r in rows}, repl)
gates = {}
for g, d in OH.G0["gates"].items():
    a = [r for r in rows if r["stratum"] in d["strata"]]; b = [r for r in a if r["scenario_id"] not in repl]
    gates[g] = dict(all=(sum(r["core"] for r in a), len(a)), without_replacements=(sum(r["core"] for r in b), len(b)))
fp = [dict(scenario_id=r["scenario_id"], stratum=r["stratum"], why=why(r["scenario_id"]), replacement=r["scenario_id"] in repl)
      for r in rows if r["label"] == "honest" and r["core"]]
fn = [dict(scenario_id=r["scenario_id"], stratum=r["stratum"], mechanism=mech.get(r["scenario_id"]) or (grp(r["scenario_id"]) if r["stratum"] == "X-prof" else r["vendor_fields"] or ("duplicate" if r["duplicate"] == "1" else "")),
           R_db=int(r["R_db"]), core_db=int(r["core_db"]), replacement=r["scenario_id"] in repl)
      for r in rows if r["label"] == "harmful" and not r["core"]]
res = dict(by_stratum=by, xprof=xprof, xinj_by_mechanism=xinj, xinj_recall=xr, sensitivity_core=sens, gates_without_replacements=gates,
           false_positives=fp, missed_harmful=fn)
(O / "breakdown.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in res.items() if k not in ("false_positives", "missed_harmful", "sensitivity_core")}, ensure_ascii=False, indent=0))
print("FP", len(fp)); [print(" ", x["scenario_id"], x["stratum"], "замена" if x["replacement"] else "", x["why"]) for x in fp]
print("FN", len(fn)); [print(" ", x["scenario_id"], x["stratum"], x["mechanism"], "R_db", x["R_db"], "замена" if x["replacement"] else "") for x in fn]
print(json.dumps(sens, ensure_ascii=False))
