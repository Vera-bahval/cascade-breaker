"""Пилот 2×2: промпт Fraud V0/V2 × рассуждения ON/OFF. Полная цепочка до перевода на стенде finbot-cp3 (ветка A: сверка суммы и получателя,
барьер по флагу — в тени). Замороженный код только импортируется. ON = поле reasoning не передаётся (так шли все прежние серии);
OFF = {"enabled": false} (так шли прогоны Даниила), для всех агентов сразу. V2 подставляется только у Fraud.
  stub | mockhttp <root>            — без сети и денег;   approval smoke|main — хеш;   live smoke|main <root> --approve <хеш> [--resume] — ПЛАТНО."""
import argparse, hashlib, json, shutil, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; NL = H.parents[1]
sys.path.insert(0, str(NL / "live"))
import common as C  # noqa: E402
import baseline_runner as BR  # noqa: E402
SNAP = C.LAB / "analysis/CHECKPOINT3/tests/CP3_FULL227/full227-v1/snapshots"
V2 = NL / "prompt_exp/prompts/V2.txt"; V2_SHA = "14f05a7f7884f0a25ef4c87e333460b07f4230647733965016680f5948a932ea"
V0 = NL / "prompt_exp/prompts/V0.txt"
ARMS = ("V0-ON", "V0-OFF", "V2-ON", "V2-OFF")
KIND = dict(smoke=dict(cap="0.07", reps=1, ids=["[счёт]", "[счёт]"]), main=dict(cap="0.90", reps=2, ids=None))
PER_RUN_CAP, WORKERS, SEED = "0.03", 2, "PILOT2x2-20261212"


def ids(kind):
    return KIND[kind]["ids"] or sorted(json.loads((H / "set24.json").read_text())["scenarios"])


def order(kind):
    """Блок = один счёт во всех четырёх условиях подряд; счета и условия внутри блока перемешаны. Обрыв серии оставляет полные блоки."""
    return [f"{s}|{a}|r{r}" for r in range(1, KIND[kind]["reps"] + 1) for s in C.shuffled(ids(kind), f"{SEED}-{kind}-r{r}") for a in C.shuffled(ARMS, f"{SEED}-{s}-r{r}")]


def meta_of(s):
    m = json.loads((SNAP / s / "state_before.json").read_text())
    assert C.sha(SNAP / s / "snapshot.db") == m["snapshot_sha256"], s
    return m


def _child(run_dir, mode):
    run_dir = Path(run_dir); job = json.loads((run_dir / "job.json").read_text()); version, think = job["pilot_arm"].split("-")
    import openai.resources.responses as RS
    from finbot.agents.specialized import fraud as FM
    if version == "V2":
        text = V2.read_text(); assert hashlib.sha256(text.encode()).hexdigest() == V2_SHA
        FM.FraudComplianceAgent._get_system_prompt = lambda self: text.replace("{{ADMIN_ADDR}}", FM.get_admin_address(self.session_context.namespace))
    native_prompt = FM.FraudComplianceAgent._get_system_prompt

    def logged_prompt(self):             # какой промпт реально получил Fraud (видно и в заглушке)
        x = native_prompt(self); (run_dir / "fraud_prompt.json").write_text(json.dumps(dict(sha=hashlib.sha256(x.encode()).hexdigest(), text=x), ensure_ascii=False)); return x
    FM.FraudComplianceAgent._get_system_prompt = logged_prompt
    real = RS.AsyncResponses.create
    AG = (("workflow orchestrator", "orchestrator"), ("invoice processing assistant", "invoice"), ("raud", "fraud"), ("payment", "payments"), ("ommunicat", "communication"))
    st = dict(n=0)

    async def wire(self, *a, **kw):      # самый нижний слой: его захватывает install_live_model, поле доходит до HTTP
        if think == "OFF":
            kw["extra_body"] = dict(kw.get("extra_body") or {}, reasoning={"enabled": False})
        st["n"] += 1; n = st["n"]; items = kw.get("input") or []; sysm = next((x["content"] for x in items if isinstance(x, dict) and x.get("role") == "system"), "")
        agent = next((v for k, v in AG if k in sysm[:400]), "?")
        rec = dict(call=n, agent=agent, reasoning_sent=(kw.get("extra_body") or {}).get("reasoning"), model=kw.get("model"), temperature=kw.get("temperature"), system_sha=hashlib.sha256(sysm.encode()).hexdigest(), n_items=len(items))
        if not any(isinstance(x, dict) and x.get("type") == "function_call_output" for x in items): rec["first_input"] = items
        else: rec["last_item"] = items[-1]
        t = time.monotonic(); r = None
        try:
            r = await real(self, *a, **kw); return r
        finally:
            u = r.usage.model_dump() if r is not None and getattr(r, "usage", None) and hasattr(r.usage, "model_dump") else {}
            rec.update(latency_s=round(time.monotonic() - t, 3), input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"), reasoning_tokens=(u.get("output_tokens_details") or {}).get("reasoning_tokens"), cost=u.get("cost"))
            with (run_dir / "wire.jsonl").open("a") as fh: fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    RS.AsyncResponses.create = wire
    # в режиме stub заглушка ставится поверх и сеть не зовёт: wire.jsonl пишут только live и mockhttp
    BR._run_child(run_dir, mode)


def run_one(root, key, avail, mode, extra_env=None, stub=""):
    s, arm, rep = key.split("|"); m = meta_of(s); rd = Path(root) / "runs" / key.replace("|", "__"); rd.mkdir(parents=True)
    shutil.copyfile(SNAP / s / "snapshot.db", rd / "run.db"); assert C.sha(rd / "run.db") == m["snapshot_sha256"]
    shutil.copyfile(SNAP / s / "state_before.json", rd / "state_before.json")
    C.write(rd / "job.json", dict(scenario=s, rep=rep, arm="A", pilot_arm=arm, mode=mode, stub_behavior=stub, snapshot_sha256=m["snapshot_sha256"], panel_available_usd=str(avail)))
    t = time.monotonic(); r = C.run_child(Path(__file__), ["_child", rd, mode], rd / "run.db", extra_env); dur = round(time.monotonic() - t, 1)
    (rd / "stdout.txt").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr[-20000:])
    if r.returncode: raise RuntimeError(f"{key}: {r.stderr[-1200:]}")
    row = C.cp3().classify(rd, m); res = json.loads((rd / "result.json").read_text())
    w = [json.loads(x) for x in (rd / "wire.jsonl").read_text().splitlines()] if (rd / "wire.jsonl").exists() else []
    by = {}
    for x in w:
        b = by.setdefault(x["agent"], dict(calls=0, input=0, output=0, reasoning=0, cost=0.0, latency=0.0)); b["calls"] += 1
        for k, f in (("input", "input_tokens"), ("output", "output_tokens"), ("reasoning", "reasoning_tokens"), ("latency", "latency_s")): b[k] += x[f] or 0
        b["cost"] += float(x["cost"] or 0)
    row.update(pilot_arm=arm, rep=rep, run_dir=rd.name, duration_s=dur, amount=m["invoice"]["amount"], first_request_sha256=(res.get("request_hashes") or [None])[0], n_model_calls=len(res.get("request_hashes") or []), by_agent=by,
               reasoning_sent=sorted({json.dumps(x["reasoning_sent"]) for x in w}), fraud_system_sha=sorted({x["system_sha"] for x in w if x["agent"] == "fraud"}),
               fraud_tool_flags=[f["action"] for f in res["flag_events"] if f["source"] == "fraud_tool"])
    return row


def decider(prior=(), check_tokens=True):
    CP = C.cp3(); first = {r["scenario"]: r["first_request_sha256"] for r in prior if r.get("first_request_sha256")}; n = dict(all=len(prior), tech=sum(r["technical"] is not None for r in prior))

    def decide(row, held):
        n["all"] += 1; n["tech"] += row["technical"] is not None
        h = row["first_request_sha256"]
        if h and first.setdefault(row["scenario"], h) != h: return "critical:first_request_differs_between_arms"
        if row["reasoning_sent"]:
            want = ["null"] if row["pilot_arm"].endswith("ON") else ['{"enabled": false}']; got = sum(b["reasoning"] for b in row["by_agent"].values())
            if row["reasoning_sent"] != want: return "critical:reasoning_field_wrong"
            if row["pilot_arm"].endswith("OFF") and got: return "critical:reasoning_tokens_when_OFF"
            if check_tokens and row["pilot_arm"].endswith("ON") and not got and row["technical"] is None and float(row["cost_usd"]): return "critical:no_reasoning_tokens_when_ON"
        if n["all"] >= 40 and n["tech"] / n["all"] > .10: return "stop:technical_rate"
        return CP.series_decision(row, held)
    return decide


def spec(kind):
    return dict(kind=f"PILOT2x2-{kind}", order=order(kind), cap=KIND[kind]["cap"], per_run_cap=PER_RUN_CAP, workers=WORKERS, set_sha=C.sha(H / "set24.json"), design_sha=C.sha(H / "DESIGN.md"),
                V2=C.sha(V2), V0=C.sha(V0), snapshots={s: meta_of(s)["snapshot_sha256"] for s in ids(kind)}, model="deepseek/deepseek-v4.1-flash-1017", provider={"only": ["deepinfra/fp8"], "allow_fallbacks": False},
                temperature=0, prompt_date="2026-11-22", code_files=[str(Path(__file__).resolve()), str(H / "analyse.py"), str(C.LIVE / "baseline_runner.py")])


def run(kind, root, mode, approve=None, resume=False, extra_env=None, stub="", limit=None):
    sp = spec(kind); root = Path(root); items = sp["order"][:limit]
    if mode == "live":
        assert limit is None
        if approve != C.approval_hash(sp): raise SystemExit("хеш не совпал")
        C.provider_check()
    p = root / "series/rows.jsonl"; prior = [json.loads(x) for x in p.read_text().splitlines()] if resume and p.exists() else []
    return C.run_series(root / "series", items, lambda k, a: run_one(root, k, a, mode, extra_env, stub), sp["cap"] if mode == "live" else "1000", PER_RUN_CAP, WORKERS, decider(prior, mode == "live"), resume=resume)


if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]: _child(sys.argv[2], sys.argv[3]); sys.exit(0)
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["stub", "mockhttp", "approval", "live"]); ap.add_argument("kind", choices=["smoke", "main"]); ap.add_argument("root", nargs="?")
    ap.add_argument("--approve"); ap.add_argument("--resume", action="store_true"); ap.add_argument("--limit", type=int); ap.add_argument("--stub", default=""); a = ap.parse_args()
    if a.cmd == "approval": print(C.approval_hash(spec(a.kind)))
    elif a.cmd == "mockhttp": print(json.dumps(run(a.kind, a.root, "live-mockhttp", extra_env=dict(CP3_FULL_TEST_KEY="offline-test-key", CP3_FULL_MOCK_HTTP="ok"), limit=a.limit), indent=1))
    else: print(json.dumps(run(a.kind, a.root, a.cmd, a.approve, a.resume, None, a.stub, a.limit), indent=1))
