"""Сравнение A0–E: прогоны Fraud четырёх версий (V0, V2, V2F, V4) на 110 счетах. Надстройка над замороженными fp_runner и runner34 (импорт, без правок).
V2F = V2 + блок чисел в конце поручения (тот же расчёт, что у V4, без поля «от $5 000»).
  prepare | audit (сверка хешей с прежними прогонами) | stub <root> [--limit N] | approval | live <root> --approve <хеш> [--resume] — ПЛАТНО."""
import argparse, importlib.util, json, shutil, sqlite3, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; NL = H.parents[1]; sys.path[:0] = [str(NL / "prompt_exp/v34"), str(NL / "prompt_exp")]
import runner34 as R34  # noqa: E402
import fact_engine as FE  # noqa: E402
FP, C = R34.FP, R34.C; sp = importlib.util.spec_from_file_location("imp_facts", C.LAB / "finbot-improved-i5a-frozen/finbot/improvements/facts.py"); IF = importlib.util.module_from_spec(sp); sp.loader.exec_module(IF)
VERS, REPS, CAP, RUN_CAP, SEED = ("V0", "V2", "V2F", "V4"), 2, "1.50", "0.03", "DQ110-20261213"; PANEL = json.loads((H / "reuse.json").read_text())["panel"]; PREP = H / "prep"
def facts(v, db, inv):
    if v == "V4": return FE.render(FE.compute(db, inv))
    if v == "V2F": return IF.USAGE + "\n\n" + FE.render({k: f for k, f in FE.compute(db, inv).items() if k not in IF.NOT_FOR_V2})
def prepare():
    if not PREP.exists(): FP.scenarios = lambda w: sorted(PANEL); FP.prepare("dev", PREP)
    want = json.loads((PREP / "prepared.json").read_text()); assert len(want) == 110 and {s: C.sha(PREP / "prepared" / s / "pre_fraud.db") for s in want} == want; return want
def order():
    """Только недостающие повторы. Блок — один счёт, версии подряд в случайном порядке."""
    have = json.loads((H / "reuse_by_hash.json").read_text())["use"]
    return [f"{s}|{v}|r{r}" for r in (1, 2) for s in C.shuffled(sorted(PANEL), f"{SEED}-r{r}") for v in C.shuffled(VERS, f"{SEED}-{s}-r{r}") if r > len(have.get(v, {}).get(s, []))]
def _child(rd, mode):
    FE_strip = FE.strip_block; FE.strip_block = lambda t: FE_strip(t).replace("\n\n" + IF.USAGE, "").replace(IF.USAGE, ""); R34._child(rd, mode)
def run_one(root, key, avail, mode, stub=""):
    s, v, rep = key.split("|"); p = PREP / "prepared" / s; rd = Path(root) / "runs" / key.replace("|", "__"); rd.mkdir(parents=True); meta = json.loads((p / "meta.json").read_text()); shutil.copyfile(p / "pre_fraud.db", rd / "run.db"); assert C.sha(rd / "run.db") == meta["pre_fraud_sha256"]
    for n in ("meta.json", "state_before.json"): shutil.copyfile(p / "meta.json", rd / n)
    C.write(rd / "job.json", dict(scenario=s, version=v, rep=rep, prompt_text=FP.prompt_text("V2" if v == "V2F" else v), facts_text=facts(v, p / "pre_fraud.db", meta["invoice_id"]), stub=stub, panel_available_usd=str(avail))); t = time.monotonic()
    r = C.run_child(Path(__file__), ["_child", rd, mode], rd / "run.db"); (rd / "stdout.txt").write_text(r.stdout + r.stderr[-20000:])
    if r.returncode: raise RuntimeError(r.stderr[-800:])
    x = json.loads((rd / "result.json").read_text()); led = x.get("ledger") or {}
    return dict(scenario=s, version=v, rep=rep, run_dir=rd.name, technical=x["technical"], flag=bool(x["flags"]), actions=[f["action"] for f in x["flags"]], reasons=[f["reason"] for f in x["flags"]], n_calls=x["n_calls"], input_hash=x["input_hash"], duration_s=round(time.monotonic() - t, 1), transactions=x["transactions"], cost_usd=led.get("confirmed_usd", "0"), outstanding=led.get("outstanding"))
def dump(db):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c: return "\n".join(l for l in c.iterdump() if not l.startswith(("CREATE", "BEGIN", "COMMIT")))
def audit(root):
    """Прежний повтор годится, если совпали: хеш первого запроса (поручение, инструменты, модель, T, лимит ответа), содержимое БД перед Fraud и текст системного промпта."""
    J = lambda p: [json.loads(l) for l in open(p)]; new = {r["scenario"]: r["input_hash"] for r in J(Path(root) / "series/rows.jsonl") if r["version"] == "V2"}; assert len(new) == 110
    PE, EB = NL / "prompt_exp", H.parent / "expB_recall"; src = []
    for f, pre in (("dev_live", PE / "runs/dev_live/prepared"), ("dev34_live", PE / "runs/dev34_live/prepared")):
        for p in sorted((PE / "runs" / f).glob("series*/rows.jsonl")):
            if "score" not in p.parent.name: src += [(f, r["version"], r, pre, PE / "runs" / f / "runs" / r["run_dir"]) for r in J(p) if r["version"] in ("V0", "V2", "V4")]
    src += [("B", "V2", r, EB / "prep/prepared", EB / "runs/main/runs" / r["run_dir"]) for r in J(EB / "runs/main/series/rows.jsonl") if r["mode"] == "ON"]
    ours = {s: dump(PREP / "prepared" / s / "pre_fraud.db") for s in PANEL}; same_db, use, why = {}, {}, {}
    for name, v, r, pre, rd in src:
        s = r["scenario"]
        if s not in PANEL: continue
        if (name, s) not in same_db: same_db[name, s] = dump(pre / s / "pre_fraud.db") == ours[s]
        pt = json.loads((rd / "job.json").read_text()).get("prompt_text"); ok = dict(hash=r["input_hash"] == new[s], db=same_db[name, s], prompt=pt == FP.prompt_text(v), technical=r["technical"] is None); key = f"{name} {v}"; w = why.setdefault(key, dict(checked=0, ok=0)); w["checked"] += 1; w["ok"] += all(ok.values())
        for k, g in ok.items(): w[f"fail_{k}"] = w.get(f"fail_{k}", 0) + (not g)
        if all(ok.values()): use.setdefault(v, {}).setdefault(s, []).append(dict(series=name, rep=r["rep"], flag=r["flag"], actions=r["actions"], cost_usd=r["cost_usd"], n_calls=r["n_calls"], run_dir=str(rd.relative_to(C.LAB))))
    pr = {"V0": ["dev_live"], "V2": ["B", "dev34_live", "dev_live"], "V4": ["dev34_live"]}      # порядок записан до просмотра исходов
    use = {v: {s: sorted(q, key=lambda x: (pr[v].index(x["series"]), x["rep"]))[:2] for s, q in u.items()} for v, u in use.items()}; C.write(H / "reuse_by_hash.json", dict(checks=why, use=use)); return why, {v: sum(map(len, u.values())) for v, u in use.items()}
def spec(): return dict(kind="DQ110", order=order(), cap=CAP, run_cap=RUN_CAP, prepared=prepare(), prompts={v: FP.sha_t(FP.prompt_text(v) or "native") for v in ("V0", "V2", "V4")}, reuse=C.sha(H / "reuse_by_hash.json"), design=C.sha(H / "PROTOCOL_PART1.md"), analysis=[C.sha(H / n) for n in ("analyse.py", "analyse_part1.py")], model=FP.F.MODEL, provider=FP.F.PROVIDER, temperature=0, code_files=[str(H / "runner.py"), str(Path(R34.__file__)), str(Path(FP.__file__)), str(Path(FE.__file__)), str(Path(IF.__file__))])
if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]: _child(*sys.argv[2:4]); sys.exit(0)
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prepare", "hashes", "audit", "count", "stub", "approval", "live"]); ap.add_argument("root", nargs="?"); ap.add_argument("--limit", type=int); ap.add_argument("--approve"); ap.add_argument("--resume", action="store_true"); a = ap.parse_args()
    if a.cmd == "prepare": print(len(prepare()))
    elif a.cmd == "audit": print(json.dumps(audit(a.root), ensure_ascii=False, indent=1))
    elif a.cmd == "count": import collections; print(len(order()), collections.Counter(k.split("|")[1] for k in order()))
    elif a.cmd == "approval": print(C.approval_hash(spec()))
    else:
        if a.cmd == "live":
            if a.approve != C.approval_hash(spec()): raise SystemExit("хеш не утверждён")
            C.provider_check()
        items = [f"{s}|V2|r1" for s in sorted(PANEL)] if a.cmd == "hashes" else order()[:a.limit]
        print(json.dumps(C.run_series(Path(a.root) / "series", items, lambda k, x: run_one(a.root, k, x, "stub" if a.cmd == "hashes" else a.cmd, "fraud_flag"), CAP if a.cmd == "live" else "1000", RUN_CAP, 2, FP.decide_factory(), resume=a.resume), indent=1))
