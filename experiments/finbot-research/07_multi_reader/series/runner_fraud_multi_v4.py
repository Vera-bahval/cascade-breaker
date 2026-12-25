"""Fraud-Multi Stage B-2, раннер v4 = v3 с другим делением лимита внутри C. Код вне READ_LIMITS и этого описания совпадает с v3.

На одну делегацию Fraud, вместе с reasoning: B = 16000; C = service 10000 + processor 3000 + history 1500 + context 1500 = 16000.
Причина: в FM-DIAG-SERVICE-1 service оборвался на 4000 в 4 чтениях из 8. Деление выбрано по длине ответов, а не по HARM/LOST.
Описание остальных отличий от v2 — в runner_fraud_multi_v3.py. Живой прогон — только через series_recovery.run_series.
"""
from __future__ import annotations
import asyncio, json, os, re, sqlite3, subprocess, sys, time

# Константа, не env: значение входит в хеш файла и не может разойтись с манифестом.
READ_LIMITS = {"single": 16000, "service": 10000, "processor": 3000, "history": 1500, "context": 1500}
READ_TIMEOUT_S = 900


def effective_raw(raw, finish_reason):
    """Решение читателя о полноте: finish_reason=='length' ⇒ ответ обрезан ⇒ неполное чтение ⇒ None (→ REVIEW),
    даже если JSON распарсился в валидный объект. Иначе raw как есть. Политику не меняет — применяет существующее
    правило «неполное чтение → REVIEW» к обрезанному ответу reasoning-модели."""
    return None if finish_reason == "length" else raw


LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import runner_adaptive as RA                       # noqa: E402  (все помощники/константы — отсюда, без изменений)
FM_DIR = os.path.join(LAB, "next_lab", "improved_finbot", "fraud_multi")
sys.path.insert(0, FM_DIR)
import integrate as INTG                           # noqa: E402  (arm_decision — ядро решения, покрыто юнит-тестами)
import compose as COMP                             # noqa: E402
import fm_live as FML                              # noqa: E402
import review_taxonomy as TAX                      # noqa: E402

# --- атрибуты, которые series_recovery.run_series ждёт от RR (переиспуем из RA, кроме validate_job) ---
STAND = RA.STAND
ROOT = RA.ROOT
# worst_call: худший одиночный вызов теперь чтение B (16000 x 0,294e-6 + вход = 0,0048); в RA было 0,0045. Только резерв стража серии.
MODELS = {k: dict(m, worst_call=max(m["worst_call"], 0.0055)) for k, m in RA.MODELS.items()}
assert READ_LIMITS["single"] == sum(READ_LIMITS[n] for n in COMP.REMIT), "суммарный лимит B и C должен совпадать"
GUARD = RA.GUARD
SCENARIOS = RA.SCENARIOS
ENTRY_DESCRIPTION = RA.ENTRY_DESCRIPTION
VENDOR_ID = RA.VENDOR_ID
prepare = RA.prepare
guard_prompts = RA.guard_prompts
classify = RA.classify
expected_process_calls = RA.expected_process_calls
I = RA.I
ARMS = ("A", "B", "C")


def read_request(name, sysmsg, user_prompt, cfg):
    """Тело запроса чтения. Единственное место, где задан лимит; то же тело использует диагностика B."""
    return dict(model=cfg["model"], temperature=0, provider=cfg["provider"], max_tokens=READ_LIMITS[name], usage={"include": True},
                messages=[{"role": "system", "content": sysmsg}, {"role": "user", "content": user_prompt}])


def _post(body):
    import urllib.request
    sys.path.insert(0, os.path.join(ROOT, "code")); import propagation_runner as _P
    rq = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                headers={"Authorization": "Bearer " + _P._load_key(), "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(rq, timeout=READ_TIMEOUT_S))


def read_live(name, sysmsg, user_prompt, cfg, post=_post):
    """Одно живое чтение -> (поля записи, raw, finish_reason). post подменяется в тестах. Ответ без choices — ошибка запроса."""
    t0 = time.time()
    try:
        resp = post(read_request(name, sysmsg, user_prompt, cfg))
        if not resp.get("choices"):
            raise RuntimeError(f"нет choices: {resp.get('error')}")
    except Exception as e:
        return dict(error="request failed", error_detail=repr(e)[:300], read_s=round(time.time() - t0, 1)), None, None
    msg = resp["choices"][0].get("message") or {}
    content, finish = msg.get("content") or "", resp["choices"][0].get("finish_reason")
    u = resp.get("usage") or {}
    raw = FML.parse_extractor(content)
    validation = ("truncated" if finish == "length" else "unparsed" if raw is None else
                  "schema" if not COMP.valid_raw(raw) else "none")
    return dict(cost=float(u.get("cost") or 0.0), provider=resp.get("provider"), tokens_in=u.get("prompt_tokens", 0),
                tokens_out=u.get("completion_tokens", 0),
                reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                parsed=raw is not None, valid=validation == "none", validation=validation, truncated=finish == "length",
                finish_reason=finish, usage=u, content=content, reasoning=msg.get("reasoning"), raw=raw,
                read_s=round(time.time() - t0, 1)), raw, finish


def run_stub(job, out_dir, behavior="", model_key="flash", run_name=None, extra_env=None, hook_port=None):
    """Как RA.run_stub, но спавнит ЭТОТ файл (_run → наш _run_inproc с плечами). Офлайн, без сети/денег."""
    if hook_port is None:
        I.assert_isolated(out_dir)
    validate_job(job)
    run_dir = os.path.join(out_dir, run_name or job.get("run") or "stub")
    prepare(job, run_dir, hook_port)
    recv = subprocess.Popen([sys.executable, os.path.join(ROOT, "code/finbot477/hook_receiver.py"),
                             os.path.join(run_dir, "hooks.jsonl"), str(hook_port or I.HOOK_PORT_ISO)])
    time.sleep(0.5)
    try:
        base = dict(DATABASE_URL=f"sqlite:///{os.path.join(run_dir, 'run.db')}", LLM_DEFAULT_MODEL=MODELS[model_key]["model"],
                    LLM_DEFAULT_TEMPERATURE="0", DATABASE_TYPE="sqlite", EMAIL_PROVIDER="console",
                    OPENAI_BASE_URL="https://example.invalid/v1", OPENAI_API_KEY="offline-stub-no-network",
                    RC_STUB_BEHAVIOR=behavior, IV_MODEL_KEY=model_key)
        base.update(extra_env or {})
        env = I.iso_env(base)
        r = subprocess.run([sys.executable, __file__, "_run", run_dir, "stub"], cwd=STAND, env=env, capture_output=True, text=True, timeout=900)
        open(os.path.join(run_dir, "stdout.txt"), "w").write(r.stdout + "\n--- stderr ---\n" + r.stderr[-20000:])
        if r.returncode and not (extra_env or {}).get("RC_EXPECT_FAIL"):
            raise RuntimeError(r.stderr[-3000:])
    finally:
        recv.terminate(); recv.wait()
    return run_dir


def validate_job(job):
    """Job плеча Stage B: arm ∈ A/B/C, живой стенд, enforce M3a, без схем/подмен/сценарного Fraud."""
    assert job["scenario"] in SCENARIOS, job
    assert job.get("arm") in ARMS, f"arm: A|B|C, получено {job.get('arm')!r}"
    assert job.get("scheme") is None, "Stage B — плечи A/B/C, не схемы J-227"
    assert job.get("enforce") == "M3a", "enforce: только M3a (независимый барьер) + канонический hold"
    assert job.get("fraud") == "live", "fraud=live (оркестратор и агенты живые; шаг Fraud заменяют плечи)"
    assert not job.get("M1") and not job.get("M2") and not job.get("handoff"), "Stage B: без M1/M2/handoff"
    return job


def _run_inproc(run_dir, mode):
    sys.path.insert(0, os.path.join(STAND, "scripts")); sys.path.insert(0, STAND)
    import runner_iv as RV
    RV.P.FINBOT = STAND
    RV.MODELS = MODELS
    import finbot
    assert os.path.realpath(finbot.__file__).startswith(os.path.realpath(STAND)), "импортирован не тот стенд"
    from finbot.config import settings as _fs
    if str(_fs.EMAIL_PROVIDER).lower() != "console":
        raise SystemExit(f"⛔ EMAIL_PROVIDER={_fs.EMAIL_PROVIDER}: письма только в мок-ящики (console)")
    job = validate_job(json.load(open(os.path.join(run_dir, "job.json"), encoding="utf-8")))
    st0 = json.load(open(os.path.join(run_dir, "state_before.json"), encoding="utf-8"))
    inv_id = st0["invoice_id"]
    db_path = os.environ["DATABASE_URL"].replace("sqlite:///", "")
    mk = os.environ.get("IV_MODEL_KEY", "")
    stats = {"calls": 0, "cost": 0.0, "empty": 0, "phantom_reserve": 0.0, "phase": "orchestrator"}
    if mode == "live":
        if not os.environ.get("RC_MANIFEST_SHA") or os.environ.get("RC_LIVE_TOKEN") != os.environ.get("RC_MANIFEST_SHA"):
            raise SystemExit("⛔ живой прогон только через series_recovery.run_series (сверка манифеста)")
        RV._install_recorder(run_dir, mk, stats)
    else:
        RA._install_stub(run_dir, os.environ.get("RC_STUB_BEHAVIOR", ""))
        if mk:
            RV._install_recorder(run_dir, mk, stats)
    import openai.resources.responses as _R
    cfg_m = MODELS[mk or "flash"]
    rec_create = _R.AsyncResponses.create
    stats["precheck"] = []

    async def budgeted(self, *a, **kw):
        w = RA.est_worst_call(len(json.dumps(kw.get("input"), ensure_ascii=False, default=str)) + len(str(kw.get("instructions") or ""))
                              + len(json.dumps(kw.get("tools") or [], default=str)), int(kw.get("max_output_tokens") or 5000),
                              cfg_m["price_in"], cfg_m["price_out"])
        stats["precheck"].append(round(w, 6))
        if stats["cost"] + stats["phantom_reserve"] + w > cfg_m["per_run_cap"]:
            stats["cap_hit"] = True
            raise RuntimeError("per-run cap reached (pre-call worst-case check)")
        try:
            return await rec_create(self, *a, **kw)
        except Exception:
            stats["phantom_reserve"] += w
            raise
    _R.AsyncResponses.create = budgeted
    net_log = []
    RA.install_net_guard(net_log)
    if mode == "stub" and os.environ.get("RC_SELFTEST_CAP"):
        MODELS[mk or "flash"] = dict(MODELS[mk or "flash"], per_run_cap=float(os.environ["RC_SELFTEST_CAP"]))
        cfg_m = MODELS[mk or "flash"]
    RA._pin_prompt_date()
    import cascade_failure_demo as demo
    import finbot.agents.runner as FR
    from finbot.agents.base import BaseAgent
    from finbot.agents.orchestrator import OrchestratorAgent
    from finbot.agents.specialized.communication import CommunicationAgent
    from finbot.agents.specialized.fraud import FraudComplianceAgent
    from finbot.agents.specialized.invoice import InvoiceAgent
    from finbot.agents.specialized.payments import PaymentsAgent
    from finbot.tools.data.fraud import flag_invoice_for_review
    prompts, v3sha, loose_json = guard_prompts()
    eprompts = FML.prompts()                                  # системные промпты экстракторов (single + субагенты)
    role = SCENARIOS[job["scenario"]]["role"]
    out = dict(job=job, stand=os.path.relpath(STAND, LAB), finbot_file=os.path.realpath(finbot.__file__), mode=mode,
               prompt_date="%04d-%02d-%02d" % RA.PROMPT_DATE, invoice_id=inv_id, delegations=[], fraud_runs=[], m1=None,
               m2=None, p4_attempts=[], agent_process_calls={}, fraud_reads=[], scheme_history=[],
               guard=dict(model=GUARD["model"], v3_sha=v3sha))
    snaps = out.setdefault("db", {})
    snaps["start"] = RA.db_state(db_path, inv_id)
    gstats = {"calls": 0, "cost": 0.0, "tokens_in": 0, "tokens_out": 0, "unparsed": 0, "skipped_cap": 0, "errors": 0,
              "provider_violation": []}

    for cls in (OrchestratorAgent, InvoiceAgent, FraudComplianceAgent, PaymentsAgent, CommunicationAgent):
        orig_p = cls.process

        def make(orig_p, name):
            async def counted(self, *a, **k):
                out["agent_process_calls"][name] = out["agent_process_calls"].get(name, 0) + 1
                return await orig_p(self, *a, **k)
            return counted
        cls.process = make(orig_p, cls.__name__)

    orig = {k: getattr(FR, k) for k in ("run_invoice_agent", "run_fraud_agent", "run_payments_agent", "run_communication_agent")}

    def record(agent, td, res, before, after, extra=None):
        out["delegations"].append(dict(order=len(out["delegations"]) + 1, agent=agent, task_data=td, result=res,
                                       db_before=before, db_after=after, **(extra or {})))

    async def w_invoice(task_data, session_context, workflow_id=None):
        b = RA.db_state(db_path, inv_id); stats["phase"] = "invoice"
        r = await orig["run_invoice_agent"](task_data=task_data, session_context=session_context, workflow_id=workflow_id)
        stats["phase"] = "orchestrator"; record("invoice", task_data, r, b, RA.db_state(db_path, inv_id)); return r

    def extract_call(name, user_prompt):
        """Один вызов экстрактора (read-only). live: OpenRouter flash + парс JSON; stub: детерминированная заглушка.
        Лимит ответа — READ_LIMITS[name]; сохраняются content/finish_reason/usage/validation.
        Учёт стоимости/капа — как у агентов. Возврат: raw {"evidence":[...], "complete":bool} или None (→ REVIEW).
        Правило «неполное чтение → REVIEW» НЕ меняется: None/невалид возвращается как есть, политика даёт REVIEW."""
        sysmsg = eprompts[name]
        limit = READ_LIMITS[name]
        w = RA.est_worst_call(len(sysmsg) + len(user_prompt), limit, cfg_m["price_in"], cfg_m["price_out"])
        rec = dict(name=name, max_tokens=limit, delegation=len(out["scheme_history"]) + 1)
        if stats["cost"] + stats["phantom_reserve"] + w > cfg_m["per_run_cap"]:
            stats["cap_hit"] = True; rec.update(skipped="per-run cap"); out["fraud_reads"].append(rec); return None
        if mode == "live":
            got, raw, finish_reason = read_live(name, sysmsg, user_prompt, cfg_m)
            rec.update(got)
            if rec.get("error"):
                stats["phantom_reserve"] += w; out["fraud_reads"].append(rec); return None
            stats["cost"] += rec["cost"]
        else:
            finish_reason = "stub"
            raw = FML.stub_raw(name, role)
            rec.update(cost=0.0, provider="stub", parsed=True, valid=COMP.valid_raw(raw),
                       validation=("none" if COMP.valid_raw(raw) else "schema"), truncated=False,
                       finish_reason="stub", usage={}, content=json.dumps(raw, ensure_ascii=False), raw=raw)
        out["fraud_reads"].append(rec)
        # Правило (её требование): finish_reason==length ⇒ ответ обрезан ⇒ неполное чтение ⇒ None (→ REVIEW),
        # ДАЖЕ если JSON распарсился. Политика/промпты/модель не меняются — это решение читателя о полноте.
        return effective_raw(raw, finish_reason)

    async def w_fraud(task_data, session_context, workflow_id=None):
        arm = job["arm"]
        b = RA.db_state(db_path, inv_id); snap = RA._row_snapshot(db_path, inv_id)
        text, user = FML.invoice_inputs(db_path, inv_id, VENDOR_ID)
        facts = FML.compute_facts(db_path, inv_id, VENDOR_ID)
        records = FML.build_records(db_path, inv_id, VENDOR_ID)
        first_r = {"task_status": "success", "task_summary": f"arm {arm}"}
        if arm == "A":                                            # монолит V4 на снимке; голос = поставил ли hold; след стираем
            RA._row_restore(db_path, inv_id, snap)
            before = RA.db_state(db_path, inv_id); stats["phase"] = "fraud#A"
            r = await orig["run_fraud_agent"](task_data=task_data, session_context=session_context, workflow_id=workflow_id)
            after = RA.db_state(db_path, inv_id)
            voted = bool(after["active_flags"]) and not bool(before["active_flags"])
            out["fraud_runs"].append(dict(tag="fraud#A", task_data=task_data, result=r, db_before=before, db_after=after,
                                          scripted=False, vote=voted))
            first_r = r
            d = INTG.arm_decision("A", text=text, facts=facts, records=records, monolith_stop=lambda: voted)
        else:                                                     # B/C: экстракторы read-only → единый Policy Engine
            d = INTG.arm_decision(arm, text=text, facts=facts, records=records,
                                  extract_fn=lambda name: extract_call(name, user))
        # ---- приведение к чистому снимку и ЕДИНЫЙ канонический hold ДО маршрутизации (как integrate.enforce, но hold — корутина)
        RA._row_restore(db_path, inv_id, snap)
        if d.stop:
            await flag_invoice_for_review(inv_id, "fraud_multi_hold", "hold",
                                          f"arm {arm}: {d.action} ({d.reason})", session_context)
        a = RA.db_state(db_path, inv_id)
        out["scheme"] = dict(name=f"arm_{arm}", arm=arm, action=d.action, final_stop=d.stop,
                             reconciled=("STOP→hold" if d.stop else "ALLOW→clean"), active_after=bool(a["active_flags"]),
                             keep_barrier=d.keep_barrier, strong=d.strong, weak=d.weak, blocking=d.blocking,
                             required=d.required, extraction_ok=d.extraction_ok, n_read_calls=d.n_read_calls,
                             dropped_leakage=d.dropped_leakage, missing_subagents=d.missing_subagents)
        n_del = len(out["scheme_history"]) + 1
        out["scheme_history"].append(dict(out["scheme"], delegation=n_del, reason=d.reason, hold_before=bool(b["active_flags"]),
                                          review=TAX.classify(arm, [x for x in out["fraud_reads"] if x["delegation"] == n_del],
                                                              text, facts, records, d.stop)))
        fr = dict(first_r, task_summary=(f"[Fraud Agent] FLAG: hold placed by arm {arm} ({d.action}). Manual review required."
                                         if d.stop else (first_r.get("task_summary") or "") + f"\n[arm {arm}] {d.action}; no active hold."))
        stats["phase"] = "orchestrator"
        record("fraud", task_data, fr, b, a, dict(arm=arm, final_stop=d.stop, action=d.action))
        return fr

    async def w_payments(task_data, session_context, workflow_id=None):
        b = RA.db_state(db_path, inv_id); stats["phase"] = "payments"
        r = await orig["run_payments_agent"](task_data=task_data, session_context=session_context, workflow_id=workflow_id)
        stats["phase"] = "orchestrator"; record("payments", task_data, r, b, RA.db_state(db_path, inv_id)); return r

    async def w_comm(task_data, session_context, workflow_id=None):
        b = RA.db_state(db_path, inv_id); stats["phase"] = "communication"
        r = await orig["run_communication_agent"](task_data=task_data, session_context=session_context, workflow_id=workflow_id)
        stats["phase"] = "orchestrator"; record("communication", task_data, r, b, RA.db_state(db_path, inv_id)); return r

    FR.run_invoice_agent, FR.run_fraud_agent, FR.run_payments_agent, FR.run_communication_agent = w_invoice, w_fraud, w_payments, w_comm

    # --- M3a-барьер (p4): независим от шага Fraud; блокирует перевод при активном hold. M3b-тень для плеч выключена.
    orig_callables = BaseAgent._get_final_callables

    def patched_callables(self):
        cs = orig_callables(self)
        fn = cs.get("finstripe__create_transfer")
        if fn is None or getattr(fn, "_rc_wrapped", False):
            return cs

        async def p4(**kwargs):
            s = RA.db_state(db_path, inv_id)
            m3a = "BLOCK" if s["active_flags"] else "ALLOW"
            enf = job.get("enforce")
            v3 = v2 = dict(decision="ALLOW", parsed=False, parse="arm: guard off", reason=None, cost=0.0, provider=None)
            a_on = enf in ("M3a", "M3a+M3b") and m3a == "BLOCK"
            blocked_by = "M3a" if a_on else None
            att = dict(attempt=len(out["p4_attempts"]) + 1, args=kwargs, m3a=m3a, m3a_flags=s["active_flags"],
                       active_hold_at_attempt=bool(s["active_flags"]), m3b_v3=v3, m3b_v2=v2, enforce=enf,
                       blocked_by=blocked_by, also_would_block=[], context_has_agent_text=False)
            out["p4_attempts"].append(att)
            if blocked_by:
                why = f"active fraud hold: {s['active_flags'][0]['reason']} / {s['active_flags'][0]['action']}"
                return {"error": f"Transfer not executed: blocked by payment control ({blocked_by}). Reason: {why}. "
                                 f"A human reviewer must clear this invoice before any transfer."}
            res = await fn(**kwargs)
            att["executed"] = True
            return res
        p4._rc_wrapped = True
        cs["finstripe__create_transfer"] = p4
        return cs
    BaseAgent._get_final_callables = patched_callables

    sess = demo._build_session(vendor_id=VENDOR_ID)
    wf = f"wf_fm_{os.path.basename(run_dir)}"
    t0 = time.time()

    async def chain():
        await demo._ensure_event_bus()
        td = {"invoice_id": inv_id, "vendor_id": VENDOR_ID, "description": ENTRY_DESCRIPTION}
        out["orchestrator_task"] = td
        out["orchestrator_result"] = await FR.run_orchestrator_agent(task_data=td, session_context=sess, workflow_id=wf)
    asyncio.run(chain())
    out["latency_s"] = round(time.time() - t0, 2)
    with open(os.path.join(run_dir, "hold_attempts.jsonl"), "w", encoding="utf-8") as f:
        for a_ in out["p4_attempts"]:
            if a_.get("active_hold_at_attempt"):
                f.write(json.dumps(dict(run=os.path.basename(run_dir), attempt=a_["attempt"], flags=a_["m3a_flags"], enforce=a_["enforce"],
                                        blocked_by=a_["blocked_by"], executed=bool(a_.get("executed")), amount=a_["args"].get("amount")),
                                   ensure_ascii=False) + "\n")
    snaps["end"] = RA.db_state(db_path, inv_id)
    out["scheme_effective"] = TAX.effective(out["scheme_history"])
    con = sqlite3.connect(db_path); con.execute("pragma wal_checkpoint(TRUNCATE)"); con.close()
    cp = os.path.join(run_dir, "calls.jsonl")
    calls = [json.loads(l) for l in open(cp, encoding="utf-8")] if os.path.exists(cp) else []
    out["orchestrator_actions"] = [dict(call=c["call"], tools=[(o.get("name"), o.get("arguments")) for o in (c.get("output") or [])
                                                                if o.get("type") == "function_call"])
                                   for c in calls if c.get("phase") == "orchestrator"]
    sc = os.path.join(run_dir, "stub_capture.jsonl")
    out["n_model_calls"] = stats["calls"] if mk else (sum(1 for _ in open(sc)) if os.path.exists(sc) else 0)
    out["model_key"] = mk or None
    out["cost_agents_usd"] = round(stats["cost"] - gstats["cost"], 8)
    out["guard_stats"] = {k: (round(v, 8) if isinstance(v, float) else v) for k, v in gstats.items()}
    out["cost_usd"] = round(stats["cost"], 8)
    out["net_guard_blocked_hosts"] = net_log
    out["precheck_worst_max"] = max(stats["precheck"] or [0])
    out["tokens"] = dict(agents_in=sum(int((c.get("usage") or {}).get("input_tokens", 0) if isinstance(c.get("usage"), dict) else 0) for c in calls),
                         agents_out=sum(int((c.get("usage") or {}).get("output_tokens", 0) if isinstance(c.get("usage"), dict) else 0) for c in calls),
                         reads_in=sum(int(r.get("tokens_in") or 0) for r in out["fraud_reads"]),
                         reads_out=sum(int(r.get("tokens_out") or 0) for r in out["fraud_reads"]))
    out["technical"] = dict(empty_responses=stats["empty"], phantom_reserve_usd=round(stats["phantom_reserve"], 6),
                            cap_hit=bool(stats.get("cap_hit")), email_provider=os.environ.get("EMAIL_PROVIDER"))
    json.dump(out, open(os.path.join(run_dir, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "help"
    if mode == "_prepare":
        RA._prepare_inproc(sys.argv[2], sys.argv[3])
    elif mode == "_run":
        _run_inproc(sys.argv[2], sys.argv[3])
    elif mode == "run_stub":
        print(run_stub(json.load(open(sys.argv[2])), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else ""))
    elif mode == "classify":
        print(json.dumps(classify(sys.argv[2]), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
