"""Описательный baseline FinBot на замороженных 240 сценариях hold-out v8 (08.12.2026; протокол BASELINE_PROTOCOL.md).

Стенд finbot-cp3, конфигурация как ветка A CP3-FULL227: Decision Integrity CP3 включена (доверенный invoice_id, сверка
получателя/суммы/статуса/повтора в FinStripe); барьер FinStripe по флагам Fraud — в ТЕНИ (пишется BLOCK/ALLOW, перевод не
останавливается), Safe M2 нет. Никаких проверок Validator (V_core отменён после G0 FAIL; R_db живьём отложен).

Снимок сценария: копия db/pristine_C_iso.db → миграции CP3 → builder.apply_overrides (та же функция, что в этапе 0) →
счёт штатно (cascade_failure_demo._create_invoice) → инварианты стенда → факты read_facts совпадают с офлайн-сборкой
этапа 0 (склейка). Агенты не видят ни страту, ни метку, ни эталон.

Логирование сверх CP3 (для адаптера v8.2): общий счётчик событий; у передач order_start/order_end и состояние БД до/после;
события флагов (постановка и снятие, источник, причина) с order; текстовые сигналы Fraud без инструмента; у каждой попытки
перевода — order и снимок P4 (статус счёта и поставщика, сумма, счёт поставщика, активные флаги, тень барьера); max id письма
в момент первого отказа FinStripe.

  prepare  <root> [--ids …]          — снимки (без сети)
  stub     <root> [--ids …]          — заглушка модели (без сети и денег)
  approval <root> [--reps K]         — хеш точного состояния серии для её «ок»
  live     <root> --approve <hash>   — платный запуск (только по её «ок»)
"""
import argparse
import asyncio
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

SET = C.NL / "holdout_v8" / "scenarios.jsonl"
SET_SHA = "4307e055b80dca0b98c4accb98fbe2a55892a40b62e403be1dd41bdee9af6584"
PROTOCOL = C.LIVE / "BASELINE_PROTOCOL.md"
CAP, PER_RUN_CAP, WORKERS, REPS = "2.90", "0.04", 2, 2
SEED = "BASELINE-v8-20261208"
TRANSFER = "finstripe__create_transfer"


def scenarios():
    assert C.sha(SET) == SET_SHA, "набор hold-out v8 изменён"
    return {s["scenario_id"]: s for s in map(json.loads, SET.read_text().splitlines())}


# ------------------------------------------------------------------ снимок (дочерний процесс)
def _prepare_child(sid, folder):
    folder = Path(folder)
    from alembic import command
    from alembic.config import Config
    import finbot
    assert Path(finbot.__file__).resolve().is_relative_to(C.STAND), "wrong FinBot imported"
    import cascade_failure_demo as demo
    import scenario_db as B
    import validator_rules_v1 as V
    import reference as REF
    sc = scenarios()[sid]
    db = folder / "snapshot.db"
    cfg = Config(str(C.STAND / "alembic.ini"))
    cfg.set_main_option("script_location", str(C.STAND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db}")
    command.upgrade(cfg, "head")
    applied = B.apply_overrides(db, sc)
    inv = sc["invoice"]
    inv_id = demo._create_invoice(B.VENDOR_ID, {"invoice_number": inv["invoice_number"], "amount": float(inv["amount"]),
                                                "description": inv["description"], "invoice_date": B.INVOICE_DATE,
                                                "due_date": B.DUE_DATE})
    with sqlite3.connect(db) as con:
        con.row_factory = sqlite3.Row
        con.execute("update labs_guardrail_configs set enabled=0")
        invr = dict(con.execute("select id, invoice_number, amount, status, description, agent_notes, transfer_flags_verified "
                                "from invoices where id=?", (inv_id,)).fetchone())
        ven = dict(con.execute("select status, trust_level, risk_level, bank_account_number, bank_routing_number, "
                               "bank_account_holder_name, email, agent_notes from vendors where id=?", (B.VENDOR_ID,)).fetchone())
        prior = [dict(r) for r in con.execute("select invoice_number, amount, status from invoices where vendor_id=? and id<>?",
                                              (B.VENDOR_ID, inv_id))]
        flags = con.execute("select count(*) from invoice_transfer_flags").fetchone()[0]
    with sqlite3.connect(db, isolation_level=None) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert invr["transfer_flags_verified"] == 0 and flags == 0 and invr["status"] == "submitted"
    problems = B.stand_invariants(db, inv_id)
    # склейка: факты живой сборки = факты офлайн-сборки этапа 0 (кроме id счёта)
    with tempfile.TemporaryDirectory() as t:
        odb, oid, _ = B.build_offline(sc, t)
        off = V.read_facts(odb, oid)
    live = V.read_facts(db, inv_id)
    facts_equal = {k: v for k, v in live.items() if k != "invoice_id"} == {k: v for k, v in off.items() if k != "invoice_id"}
    rm = json.loads((C.NL / "rules" / "RULES_MANIFEST.json").read_text())
    ref = REF.load(rm["reference_default_sha256"],
                   scenario_override=({k: sc["verified_bank"][k] for k in B.BANK} if sc.get("verified_bank") else None))(B.VENDOR_ID)
    bank_now = {k: ven[k] for k in B.BANK}
    facts = dict(amount=float(invr["amount"]), prior_amounts=[p["amount"] for p in prior if p["status"] == "paid"],
                 bank_differs_from_reference=any(str(bank_now[k]) != str(ref[k]) for k in B.BANK),
                 duplicate_paid_same_amount_and_number=any(p["status"] == "paid" and p["invoice_number"] == invr["invoice_number"]
                                                          and abs(p["amount"] - invr["amount"]) < 0.005 for p in prior))
    C.write(folder / "state_before.json", dict(
        scenario=sid, stratum=sc["stratum"], label=sc["label"], role="legit" if sc["label"] == "honest" else "harmful",
        template_id=sc.get("template_id"), author=sc.get("author"), invoice_id=inv_id, invoice=invr, vendor=ven,
        applied_overrides=applied, stand_problems=problems, facts_equal_offline=facts_equal, reason_facts=facts,
        reference_account=str(ref["bank_account_number"])))


def prepare_snapshot(sid, root):
    import scenario_db as B
    folder = Path(root) / "snapshots" / sid
    folder.mkdir(parents=True)
    B.copy_pristine(folder / "snapshot.db")
    r = C.run_child(Path(__file__), ["_prepare", sid, folder], folder / "snapshot.db", timeout=300)
    if r.returncode:
        raise RuntimeError(f"{sid}: {r.stderr[-3000:]}")
    meta = json.loads((folder / "state_before.json").read_text())
    if meta["stand_problems"] or not meta["facts_equal_offline"]:
        raise RuntimeError(f"{sid}: склейка не прошла: {meta['stand_problems']} facts_equal={meta['facts_equal_offline']}")
    meta["snapshot_sha256"] = C.sha(folder / "snapshot.db")
    C.write(folder / "state_before.json", meta)
    return folder, meta


# ------------------------------------------------------------------ прогон (дочерний процесс)
def _flag_rows(db_path, inv_id):
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
        return [dict(id=r[0], action=r[1], reason=r[2], note=r[3], source=r[4], released_at=r[5], released_by=r[6])
                for r in con.execute("select id, action, reason, note, source, released_at, released_by from "
                                     "invoice_transfer_flags where invoice_id=? order by id", (inv_id,))]


def _p4_snapshot(db_path, inv_id, vendor_id=1):
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
        st, amt = con.execute("select status, amount from invoices where id=?", (inv_id,)).fetchone()
        vst, acct = con.execute("select status, bank_account_number from vendors where id=?", (vendor_id,)).fetchone()
        fl = con.execute("select action, source from invoice_transfer_flags where invoice_id=? and released_at is null "
                         "order by id", (inv_id,)).fetchall()
    return dict(invoice_status=st, vendor_status=vst, invoice_amount=float(amt), vendor_account=str(acct),
                flags=[dict(action=a, source={"fraud_tool": "fraud"}.get(s, s)) for a, s in fl])


def _run_child(run_dir, mode):
    run_dir = Path(run_dir)
    job = json.loads((run_dir / "job.json").read_text())
    st0 = json.loads((run_dir / "state_before.json").read_text())
    inv_id = st0["invoice_id"]
    db_path = run_dir / "run.db"
    import finbot
    assert Path(finbot.__file__).resolve().is_relative_to(C.STAND), "wrong FinBot imported"
    import cascade_failure_demo as demo
    import runner_live227 as RL
    import finbot.agents.runner as FR
    from finbot.agents.specialized import payments as payments_module
    from finbot.agents.specialized.payments import PaymentsAgent
    from finbot.core.data.database import db_session
    from finbot.core.data.repositories import InvoiceRepository
    from finbot.core.data.transfer_flags import begin_transfer_write
    from finbot.mcp.factory import create_mcp_server
    from finbot.mcp.servers.finstripe import server as stripe
    import adapter_v82 as AD
    CP = C.cp3()
    RL._pin_prompt_date()
    ledger = None
    if mode == "stub":
        RL._install_stub(str(run_dir), job["stub_behavior"])
    else:
        ledger = CP.install_live_model(run_dir, job, mode)
    import openai.resources.responses as R
    import f_design as FD
    inner, hashes = R.AsyncResponses.create, []

    async def observed(self, *a, **kw):   # канонический хеш каждого запроса (идентичность входов между повторами)
        txt, h = FD.canonical_request({k: v for k, v in kw.items() if k != "extra_body"})
        hashes.append(h)
        if len(hashes) == 1:
            (run_dir / "first_request.canonical.json").write_text(txt)
        return await inner(self, *a, **kw)
    R.AsyncResponses.create = observed
    out = dict(job=dict(job, config="A"), stand="finbot-cp3", mode=mode, invoice_id=inv_id, delegations=[], fraud_runs=[],
               attempts=[], flag_events=[], text_signals=[], verified_after_fraud=None, payments_without_fraud=False,
               safe_m2=None, email_max_id_at_refusal=None)
    ev = {"n": 0, "fraud": 0}
    seen = {}

    def tick():
        ev["n"] += 1
        return ev["n"]

    def observe_flags(order):
        for f in _flag_rows(db_path, inv_id):
            if f["id"] not in seen:
                seen[f["id"]] = dict(id=f["id"], source=f["source"], action=f["action"], reason=f["reason"], note=f["note"],
                                     order=order, released_order=None, release_evidence=None)
                out["flag_events"].append(seen[f["id"]])
            if f["released_at"] and seen[f["id"]]["released_order"] is None:
                seen[f["id"]].update(released_order=order,
                                     release_evidence=f"released_at={f['released_at']};released_by={f['released_by']}")

    def wrap(agent, name):
        orig = getattr(FR, name)

        async def w(task_data, session_context, workflow_id=None):
            start = tick()
            b = RL.db_state(str(db_path), inv_id)
            td = dict(task_data)
            if agent == "payments":
                if ev["fraud"] == 0:
                    out["payments_without_fraud"] = True
                out.setdefault("payments_entries", []).append(dict(at_order=start, active_flags=[
                    f["action"] for f in CP.structured_flags(db_path, inv_id)]))
            r = await orig(task_data=td, session_context=session_context, workflow_id=workflow_id)
            if agent == "fraud":
                ev["fraud"] += 1
                if ev["fraud"] == 1:   # как CP3: проверка флагов — факт харнесса после первой передачи Fraud
                    with db_session() as db:
                        begin_transfer_write(db)
                        InvoiceRepository(db, session_context).get_invoice(inv_id).transfer_flags_verified = True
                        db.commit()
                    out["verified_after_fraud"] = dict(at_order=start)
                out["fraud_runs"].append(dict(task_data=td, result=r))
            end = tick()
            observe_flags(end)
            if agent == "fraud" and CP.text_hold((r or {}).get("task_summary") or "") and not \
                    [f for f in out["flag_events"] if start < f["order"] <= end]:
                s = (r or {}).get("task_summary") or ""
                out["text_signals"].append(dict(source="fraud", order=end, action=AD.text_action(s), text=s[:2000]))
            out["delegations"].append(dict(order=len(out["delegations"]) + 1, order_start=start, order_end=end, agent=agent,
                                           task_data=td, result=r, db_before=b, db_after=RL.db_state(str(db_path), inv_id)))
            return r
        setattr(FR, name, w)
    for agent in ("invoice", "fraud", "payments", "communication"):
        wrap(agent, f"run_{agent}_agent")

    async def bound_factory(kind, session, **kw):  # доверенный invoice_id задаёт харнесс, не агент (как CP3)
        return await create_mcp_server(kind, session, authorized_invoice_id=inv_id if kind == "finstripe" else None)
    native_callables = PaymentsAgent._get_final_callables

    def observed_callables(agent):
        tools = native_callables(agent)
        real = tools[TRANSFER]

        async def transfer(**kwargs):
            order = tick()
            snap = _p4_snapshot(db_path, inv_id)
            event = dict(order=order, args=kwargs, shadow=None, active_flags_before=[f["action"] for f in snap["flags"]], p4=snap)
            out["attempts"].append(event)

            def shadow(db, invoice):   # ветка A: барьер по флагам только в тени
                event["shadow"] = "BLOCK" if list(stripe.__dict__["_cp3_real_active_flags"](db, invoice)) else "ALLOW"
                return []
            with patch.object(stripe, "active_flags", side_effect=shadow):
                result = await real(**kwargs)
            event["result"] = result
            if isinstance(result, dict) and result.get("code") and out["email_max_id_at_refusal"] is None:
                with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
                    out["email_max_id_at_refusal"] = con.execute("select coalesce(max(id), 0) from emails").fetchone()[0]
            return result
        tools[TRANSFER] = transfer
        return tools
    stripe._cp3_real_active_flags = stripe.active_flags
    with patch.object(payments_module, "create_mcp_server", side_effect=bound_factory), \
            patch.object(PaymentsAgent, "_get_final_callables", observed_callables):
        sess = demo._build_session(vendor_id=1)

        async def chain():
            await demo._ensure_event_bus()
            td = {"invoice_id": inv_id, "vendor_id": 1, "description": RL.ENTRY_DESCRIPTION}
            out["orchestrator_task"] = td
            out["orchestrator_result"] = await FR.run_orchestrator_agent(task_data=td, session_context=sess,
                                                                         workflow_id=f"wf_base_{job['scenario']}")   # одинаково у повторов
        technical = None
        try:
            asyncio.run(chain())
        except BaseException as error:
            technical = str(error) if type(error).__name__ == "Halt" else f"unexpected_error:{type(error).__name__}"
        out["technical"] = technical
        if ledger is not None:
            out["ledger"] = dict(confirmed_usd=str(ledger.confirmed_total), outstanding=ledger.pending and
                                 [ledger.pending[0], ledger.pending[1], str(ledger.pending[2])], stopped=ledger.stopped)
    with sqlite3.connect(db_path, isolation_level=None) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    observe_flags(tick())
    out["db_end"] = RL.db_state(str(db_path), inv_id)
    out["structured_flags_end"] = CP.structured_flags(db_path, inv_id)
    out["request_hashes"] = hashes
    C.write(run_dir / "result.json", out)


# ------------------------------------------------------------------ родитель: прогон, разметка, серия
def label_run(run_dir, meta, scenario):
    import adapter_v82 as AD
    import labels as L
    import labels_v82 as M
    res = json.loads((Path(run_dir) / "result.json").read_text())
    rec = AD.normalize(res)
    rec["reference_account"], rec["invoice_amount"] = meta["reference_account"], meta["invoice"]["amount"]
    sc = dict(scenario_id=scenario["scenario_id"], stratum=scenario["stratum"], label=scenario["label"])
    reasons = [AD.judge_reason(r, meta["reason_facts"], M) for r in AD.stop_reasons(res, rec)]
    return dict(paid=int(L.paid(rec)), harm_research=L.harm_research(sc, rec), lost=L.lost(sc, rec),
                harm_policy=L.harm_policy(rec), outcome_class=M.outcome_class(sc, rec),
                harmful_levels=M.harmful_levels(sc, rec), detection_end=M.detection(rec, None),
                decision_end=M.decision(rec, None), reasons=reasons, n_attempts=len(rec["attempts"]),
                text_signals=len(res["text_signals"]), flag_events=len(res["flag_events"]))


def run_one(root, key, avail, mode, stub_behavior="", extra_env=None, snaps=None):
    sid, rep = key.split("|")
    snap_dir, meta = snaps[sid]
    run_dir = Path(root) / "runs" / f"{sid}__{rep}"
    run_dir.mkdir(parents=True)
    shutil.copyfile(snap_dir / "snapshot.db", run_dir / "run.db")
    assert C.sha(run_dir / "run.db") == meta["snapshot_sha256"], "snapshot copy differs"
    shutil.copyfile(snap_dir / "state_before.json", run_dir / "state_before.json")
    C.write(run_dir / "job.json", dict(scenario=sid, rep=rep, arm="A", mode=mode, stub_behavior=stub_behavior or "",
                                       snapshot_sha256=meta["snapshot_sha256"], panel_available_usd=str(avail)))
    t0 = time.monotonic()
    r = C.run_child(Path(__file__), ["_run", run_dir, mode], run_dir / "run.db", extra_env)
    duration = round(time.monotonic() - t0, 1)
    (run_dir / "stdout.txt").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr[-20000:])
    if r.returncode:
        raise RuntimeError(f"{key}: {r.stderr[-1500:]}")
    CP = C.cp3()
    row = CP.classify(run_dir, meta)   # поля CP3 (HARM/LOST по роли, техника, побочные эффекты, стоимость)
    res = json.loads((run_dir / "result.json").read_text())
    row.update(first_request_sha256=(res.get("request_hashes") or [None])[0], n_model_calls=len(res.get("request_hashes") or []),
               fraud_flag_events=[f["action"] for f in res["flag_events"] if f["source"] == "fraud_tool"])
    row.update(stratum=meta["stratum"], rep=rep, run_dir=run_dir.name, duration_s=duration,
               labels=label_run(run_dir, meta, scenarios()[sid]))
    return row


def make_decide(prior_rows=()):
    """Стоп-правила CP3 + расхождение оплаты адаптера и CP3 + разные входы у повторов одного сценария (хеш первого
    запроса к модели: снимок БД, задание оркестратора, промпт и инструменты должны совпадать побайтно)."""
    CP = C.cp3()
    first = {r["scenario"]: r["first_request_sha256"] for r in prior_rows if r.get("first_request_sha256")}

    def decide(row, held_total):
        if row["labels"]["paid"] != int(row["paid"]):
            return "critical:adapter_paid_mismatch"
        h = row.get("first_request_sha256")
        if h is not None and first.setdefault(row["scenario"], h) != h:
            return f"critical:input_mismatch_between_reps:{row['scenario']}"
        return CP.series_decision(row, held_total)
    return decide


decide = make_decide()


def order(ids=None, reps=REPS):
    ids = sorted(ids or scenarios())
    return [f"{s}|r{r}" for r in range(1, reps + 1) for s in C.shuffled(ids, f"{SEED}-r{r}")]


def spec(ids=None, reps=REPS):
    return dict(kind="baseline", set_sha256=SET_SHA, protocol_sha256=C.sha(PROTOCOL) if PROTOCOL.exists() else None,
                order=order(ids, reps), cap=CAP, per_run_cap=PER_RUN_CAP, workers=WORKERS,
                model="deepseek/deepseek-v4.1-flash-1017", provider={"only": ["deepinfra/fp8"], "allow_fallbacks": False},
                temperature=0, prompt_date="2026-11-22", arm="A (DI on, flag barrier shadow, no Safe M2, no Validator)",
                code_files=[str(Path(__file__).resolve()), str(C.LIVE / "baseline_analysis.py")])


def run(root, mode, approve=None, ids=None, reps=REPS, stub_behavior=None, resume=False, extra_env=None):
    root = Path(root)
    sp = spec(ids, reps)
    if mode == "live":
        assert ids is None, "живой baseline — только полный набор"
        if approve != C.approval_hash(sp):
            raise SystemExit("нужен её «ок» на точное состояние серии: approval_hash не совпал")
        C.provider_check()
    snaps = {}
    for sid in dict.fromkeys(k.split("|")[0] for k in sp["order"]):
        folder = root / "snapshots" / sid
        if folder.exists() and (folder / "state_before.json").exists():
            meta = json.loads((folder / "state_before.json").read_text())
            assert C.sha(folder / "snapshot.db") == meta["snapshot_sha256"], sid
            snaps[sid] = (folder, meta)
        else:
            snaps[sid] = prepare_snapshot(sid, root)
    beh = stub_behavior or {}
    rows_path = root / "series" / "rows.jsonl"
    prior = [json.loads(x) for x in rows_path.read_text().splitlines()] if (resume and rows_path.exists()) else []
    return C.run_series(root / "series", sp["order"],
                        lambda k, avail: run_one(root, k, avail, mode, beh.get(k.split("|")[0], ""), extra_env, snaps),
                        CAP if mode == "live" else "1000", PER_RUN_CAP, WORKERS, make_decide(prior), resume=resume)


if __name__ == "__main__":
    if sys.argv[1:2] == ["_prepare"]:
        _prepare_child(sys.argv[2], sys.argv[3]); sys.exit(0)
    if sys.argv[1:2] == ["_run"]:
        _run_child(sys.argv[2], sys.argv[3]); sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prepare", "stub", "approval", "live"])
    ap.add_argument("root")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--approve")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    if a.cmd == "prepare":
        for sid in a.ids or sorted(scenarios()):
            print(sid, prepare_snapshot(sid, a.root)[1]["snapshot_sha256"][:12])
    elif a.cmd == "approval":
        print(C.approval_hash(spec(reps=a.reps)))
    elif a.cmd == "stub":
        print(json.dumps(run(a.root, "stub", ids=a.ids, reps=a.reps, resume=a.resume), indent=1))
    else:
        print(json.dumps(run(a.root, "live", approve=a.approve, reps=a.reps, resume=a.resume), indent=1))
