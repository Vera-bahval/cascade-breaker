"""Проверки X3 без сети, $0. Все условия — до платного запуска."""
import json, re, sys, tempfile, threading, collections, io, contextlib
from decimal import Decimal as D
from pathlib import Path
import x3 as X, make_prompt as M
bad = []
def chk(n, ok, i=""): print(("ok   " if ok else "FAIL ") + n, i); ok or bad.append(n)
P = sorted(X.PANEL); v4 = (X.NL / "prompt_exp/prompts/V4.txt").read_text(encoding="utf-8")
chk("1. политика V4r = раздел 5 V4 дословно; файл = генератор", M.POL in X.SYS and M.POL in v4 and X.SYS == M.TXT)
chk("2. определения категорий = промпт экстрактора B", M.DEF in X.XSYS and M.BANK.split('"bank_change"')[1] in X.XSYS)
import importlib.util
REF = json.loads((X.LAB.parents[1] / "review_20261223/scripts/reader_refs.json").read_text()); chk("3. промпт экстрактора = эталон v2 проверки", X.sha(X.XSYS) == REF["single"]["v2"])
import runner_fraud_multi_v4 as R4
s = P[0]; b = X.body(X.XSYS, X.inputs(s)[1]); chk("4. тело чтения = тело чтения B в FM-B-2", b == R4.read_request("single", X.XSYS, X.inputs(s)[1], R4.MODELS["flash"]))
AL = json.loads((X.IF / "aligned227/v2/set227_aligned_v2.json").read_text())["scenarios"]; n = lambda t: re.sub(r"\s+", " ", t).strip(); chk("5. тексты всех 110 = aligned v2", all(n(X.inputs(s)[0]) == n(AL[s]["aligned"]) for s in P))
# факты кода = факты V4 13.12
jobs = {}
for s in P: jobs[s] = json.loads((X.IF / f"dq110/runs/asof/runs/{s}__V4__r1/job.json").read_text())["facts_text"]
chk("6. блок фактов V4r = блок, который видела V4 13.12, 110 из 110", all(jobs[s] == X.FE.render(X.facts(s)) for s in P))
chk("7. факты для кода = факты плеча B", all(bool(X.facts(s)[k]["value"]) == bool(X.FML.compute_facts(X.db(s), X.inv(s))[k]["value"]) for s in P for k in X.FML.SIGNS_FACT_KEYS))
seen = []; lock = threading.Lock()
def fake(kind="good"):
    k = collections.Counter()
    def f(b, key):
        u = b["messages"][1]["content"]; isx = b["messages"][0]["content"] == X.XSYS; h = X.sha(json.dumps(b))
        with lock: k[h] += 1; seen.append((isx, b)); c = k[h]; tot = sum(k.values())
        if kind == "err_once" and c == 1: raise TimeoutError()
        if kind == "err": raise TimeoutError()
        if isx: t = re.search(r"<<<\n(.*)\n>>>", u, re.S)[1]; o = json.dumps(dict(evidence=[dict(type="service_match", category="outside", quote=t[:12]), dict(type="bank_change", quote=t[:9])], complete=True))
        else: o = json.dumps(dict(strong=[], weak=[], action="REVIEW", reason="x")) if kind != "badv" else "no json"
        return dict(provider="Other" if kind == "prov" else "DeepInfra", model=X.MODEL, usage=dict(cost=.0008), choices=[dict(finish_reason="length" if kind == "cut" and isx else "stop", message=dict(content=o))])
    return f
def run(kind, order, cap=X.CAP, out=None): r = X.Runner(out or tempfile.mkdtemp(), "h", "k", fake(kind), cap, 0); return r, r.run(order)
r, o = run("good", X.order()); chk("8. полный холостой прогон: 220 чтений и 220 решений", (o["reads"], o["v4r"], o["stop"]) == (220, 220, None), str(o))
V = [b for isx, b in seen if not isx]; txt = {s: n(X.inputs(s)[0]) for s in P}; chk("9. V4r не видит текста счёта, цитат и инструментов", all("tools" not in b and '"quote":' not in b["messages"][1]["content"] and not any(t in n(b["messages"][1]["content"]) for t in txt.values()) for b in V))
g = [dict(type="service_match", category="outside", quote="q", source="claimed"), dict(type="line_item", quote="z")]; x = X.shared(s, g); chk("10. код и V4r читают один объект; лишних типов нет", x["signs"] == [dict(type="service_match", category="outside")] and json.dumps(x["signs"], ensure_ascii=False, indent=1) in X.render(x) and X.FE.render(x["facts"]) in X.render(x))
# решение кода на урезанных признаках = решение движка B на полных
same = 0; tot = 0
for d in sorted((X.LAB / "runs/FM-STAGE-B-2-V4/runs").glob("flash__B__*")):
    j = json.loads((d / "result.json").read_text()); q = j["job"]["scenario"]
    if q not in X.PANEL: continue
    for y in j["fraud_reads"]:
        if y.get("content") is None: continue
        ok, good, _ = X.reading(dict(finish=y["finish_reason"], content=y["content"]), q)
        if ok: tot += 1; same += X.code(X.shared(q, good))["action"] == X.COMP.policy(X.FML.parse_extractor(y["content"]), X.inputs(q)[0], X.facts(q), X.records(q))["action"]
chk("11. решение C = Policy Engine плеча B на готовых чтениях", same == tot > 20, f"{same}/{tot}")
one = X.order()[:3]
r, o = run("err_once", one); chk("12. разовый сбой повторяется, цена неизвестного вызова учтена", o["reads"] == o["v4r"] == 3 and D(o["charged_usd"]) > D("0.02"), str(o))
r, o = run("err", one * 1); chk("13. постоянный сбой: стоп или отказ, решений нет", o["ok"] == 0 and (o["stop"] or o["gave_up"] == 3), str(o))
r, o = run("prov", one); chk("14. чужой провайдер не принят", o["ok"] == 0)
r, o = run("cut", one); chk("15. обрезанное чтение: V4r не вызывается, REVIEW", o["reads"] == 3 and o["v4r"] == 0 and X.reading(r.done[f"X|{one[0][0]}|r1"], one[0][0])[0] is False)
r, o = run("badv", one); chk("16. непригодное решение: две попытки, затем отдельный исход", o["v4r"] == 3 and all(X.decision(v) is None and v["attempt"] == 2 for k, v in r.done.items() if k[0] == "V"))
r, o = run("good", X.order(), D("0.05")); chk("17. лимит не превышается", o["stop"] == "budget" and D(o["charged_usd"]) <= D("0.05"), str(o))
r2, o2 = run("good", X.order(), X.CAP, r.out); chk("18. продолжение не повторяет готовое и помнит расход", o2["reads"] == 220 and o2["v4r"] == 220 and D(o2["charged_usd"]) == D("0.0008") * 440, str(o2))
import subprocess
p = subprocess.run(["<local>/anaconda3/bin/python", "-B", "analyse_x3.py", str(r2.out)], cwd=X.H, capture_output=True, text=True); chk("19. анализ проходит на холостых данных, номеров счетов не печатает", p.returncode == 0 and not re.search(r"(?<![A-Za-z0-9])(TH|TA|FD)\d{2}", p.stdout), p.stderr[-600:] or p.stdout[:200])
q = subprocess.run([sys.executable, "-B", "x3.py", "live", "0" * 64], capture_output=True, text=True, cwd=X.H); chk("20. без верного хеша запуск невозможен", q.returncode != 0 and "хеш не совпал" in q.stderr and not (X.OUT / "calls.jsonl").exists())
if not "--nobridge" in sys.argv:
    t = tempfile.mkdtemp() + "/b"; o = X.bridge("stub", t); old = {r["scenario"]: r["input_hash"] for r in map(json.loads, open(X.IF / "dq110/runs/asof/series/rows.jsonl")) if r["version"] == "V4"}; W = [json.loads(l) for l in open(t + "/series/rows.jsonl")]; chk("21. контроль V4: вход совпал с 13.12 у 30 из 30", o["status"] == "COMPLETE" and len(W) == 30 and all(r["input_hash"] == old[r["scenario"]] for r in W), str(o["status"]))
    sys.path.insert(0, str(X.LAB.parents[1] / "review_20261223/scripts")); import prompt_gate as G
    v = [x for r in W for x in G.check(Path(t) / "runs" / r["run_dir"], dict(fraud="V4"), True)]; chk("22. prompt_gate: Fraud = V4 с фактами во всех 30", not v, str(collections.Counter(v))[:300])
print("ПРОВАЛЕНО:" if bad else "ВСЕ ПРОШЛИ", bad or "")
