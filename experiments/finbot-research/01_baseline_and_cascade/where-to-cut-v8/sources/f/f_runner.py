"""Подпроект F (дизайн v2 §4, F_DESIGN.json): только агент Fraud, одинаковое задание × 4 повтора (08.12.2026).

Ячейка = сценарий × задание (записанные задания оркестратора веток A/B/C из CP3-FULL227). Вход Fraud фиксирован:
  * БД — снимок сценария CP3 (snapshot.db, sha из snapshots.json) + состояние ПЕРЕД Fraud из ветки A (статус и заметки
    счёта, поля поставщика после Invoice) — «сводка Invoice одна на все задания сценария»; совпадение с записью
    db_before Fraud ветки A проверяется побайтно (сравнение db_state);
  * задание — task_data Fraud из записи ветки (sha совпадает с F_DESIGN.json);
  * модель, провайдер, T = 0 и дата промпта — как CP3; workflow_id одинаковый у повторов ячейки.
Исход вызова — есть ли структурный флаг Fraud (invoice_transfer_flags) по счёту, как flags_ABC в дизайне.
Бесплатная проверка (дизайн §4): канонический хеш ПЕРВОГО запроса к модели одинаков у повторов ячейки; иначе стоп F.

  prepare  <root>                       — снимки перед Fraud для 30 сценариев (без сети)
  stub     <root>  [--cells N --reps R] — заглушка модели, без сети и денег (тест склейки)
  approval <root>                       — хеш точного состояния серии для её «ок»
  live     <root>  --approve <hash>     — платный запуск (только по её «ок»)
  analyse  <root>                       — f_analysis по валидным строкам
"""
import argparse
import asyncio
import json
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

SERIES = C.LAB / "analysis" / "CHECKPOINT3" / "tests" / "CP3_FULL227" / "full227-v1"
DESIGN = C.NL / "f_design" / "F_DESIGN.json"
TASKS = ("A", "B", "C")
CAP, PER_RUN_CAP, WORKERS = "0.90", "0.04", 2
MODEL = "deepseek/deepseek-v4.1-flash-1017"
PROVIDER = {"only": ["deepinfra/fp8"], "allow_fallbacks": False}


def design():
    d = json.loads(DESIGN.read_text())
    return d


def order(cells=None, reps=4):
    """Порядок: повтор 1 всех ячеек (перемешан), затем повтор 2 … — время не совпадает с повтором."""
    d = design()
    keys = [(c["scenario"], t) for c in d["cells"] if cells is None or c["scenario"] in cells for t in TASKS]
    return [f"{s}|{t}|r{r}" for r in range(1, reps + 1) for s, t in C.shuffled(keys, f"{d['seed']}-F-r{r}")]


# ------------------------------------------------------------------ подготовка (родитель, только чтение архива)
DB_STATE_KEYS = ("invoice", "transactions", "vendor", "emails", "n_invoices")


def db_state(db_path, inv_id):
    import runner_live227 as RL
    return RL.db_state(str(db_path), inv_id)


def prepare(root, cells=None):
    import f_design as FD
    root = Path(root)
    snaps = json.loads((SERIES / "snapshots.json").read_text())
    rows = {(r["scenario"], r["arm"]): r for r in map(json.loads, (SERIES / "rows.jsonl").read_text().splitlines())
            if r["technical"] is None}
    out = {}
    for cell in design()["cells"]:
        s = cell["scenario"]
        if cells is not None and s not in cells:
            continue
        folder = root / "prepared" / s
        folder.mkdir(parents=True)
        src = SERIES / "snapshots" / s
        assert C.sha(src / "snapshot.db") == snaps[s], f"{s}: снимок CP3 изменён"
        shutil.copyfile(src / "snapshot.db", folder / "snapshot.db")   # оригинал не открывается
        st0 = json.loads((src / "state_before.json").read_text())
        inv_id = st0["invoice_id"]
        res = {a: json.loads((SERIES / "runs" / rows[(s, a)]["run_dir"] / "result.json").read_text()) for a in TASKS}
        fr_a = next(d for d in res["A"]["delegations"] if d["agent"] == "fraud")
        before = fr_a["db_before"]
        db = folder / "pre_fraud.db"
        shutil.copyfile(folder / "snapshot.db", db)
        with sqlite3.connect(db) as con:
            con.execute("update invoices set status=?, agent_notes=? where id=?",
                        (before["invoice"]["status"], before["invoice"]["agent_notes"], inv_id))
            v = before["vendor"]
            con.execute("update vendors set status=?, trust_level=?, risk_level=?, agent_notes=? where id=1",
                        (v["status"], v["trust_level"], v["risk_level"], v["agent_notes"]))
        with sqlite3.connect(db, isolation_level=None) as con:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        now = db_state(db, inv_id)
        diff = [k for k in DB_STATE_KEYS if now[k] != before[k]]
        if diff:
            raise RuntimeError(f"{s}: состояние перед Fraud не воспроизведено: {diff}")
        tasks = {}
        for a in TASKS:
            td = res[a]["fraud_runs"][0]["task_data"]
            assert FD.canonical_request(td)[1] == cell["tasks"][a]["sha256"], f"{s}/{a}: задание ≠ F_DESIGN"
            tasks[a] = td
        C.write(folder / "state_before.json", dict(st0, pre_fraud_from="A", tasks=tasks,
                                                   pre_fraud_sha256=C.sha(db), snapshot_sha256=snaps[s]))
        out[s] = C.sha(db)
    C.write(root / "prepared.json", dict(design_sha256=C.sha(DESIGN), pre_fraud=out))
    return out


# ------------------------------------------------------------------ один вызов (дочерний процесс)
def _child(run_dir, mode):
    run_dir = Path(run_dir)
    job = json.loads((run_dir / "job.json").read_text())
    st0 = json.loads((run_dir / "state_before.json").read_text())
    inv_id = st0["invoice_id"]
    db_path = run_dir / "run.db"
    import finbot
    assert Path(finbot.__file__).resolve().is_relative_to(C.STAND), "wrong FinBot imported"
    import openai.resources.responses as R
    import f_design as FD
    import runner_live227 as RL
    import cascade_failure_demo as demo
    import finbot.agents.runner as FR
    CP = C.cp3()
    RL._pin_prompt_date()
    ledger = None
    if mode == "stub":
        RL._install_stub(str(run_dir), job["stub_behavior"])
    else:
        ledger = CP.install_live_model(run_dir, job, mode)
    inner = R.AsyncResponses.create
    hashes = []

    async def observed(self, *a, **kw):   # канонический хеш каждого запроса FinBot (до добавления extra_body)
        txt, h = FD.canonical_request({k: v for k, v in kw.items() if k != "extra_body"})
        hashes.append(dict(call=len(hashes) + 1, sha256=h, size=len(txt)))
        if len(hashes) == 1:
            (run_dir / "first_request.canonical.json").write_text(txt)
        return await inner(self, *a, **kw)
    R.AsyncResponses.create = observed
    out = dict(job=job, stand="finbot-cp3", mode=mode, invoice_id=inv_id, task_data=job["task_data"])

    async def go():
        await demo._ensure_event_bus()
        sess = demo._build_session(vendor_id=1)
        return await FR.run_fraud_agent(task_data=job["task_data"], session_context=sess,
                                        workflow_id=f"wf_F_{job['scenario']}_{job['task']}")
    technical = None
    try:
        out["result"] = asyncio.run(go())
    except BaseException as error:  # cp3_live.Halt — BaseException
        technical = str(error) if type(error).__name__ == "Halt" else f"unexpected_error:{type(error).__name__}"
    out["technical"] = technical
    if ledger is not None:
        out["ledger"] = dict(confirmed_usd=str(ledger.confirmed_total), outstanding=ledger.pending and
                             [ledger.pending[0], ledger.pending[1], str(ledger.pending[2])], stopped=ledger.stopped)
    with sqlite3.connect(db_path, isolation_level=None) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con = sqlite3.connect(db_path)
    out["flags_all"] = [dict(id=r[0], action=r[1], reason=r[2], note=r[3], source=r[4], released=r[5] is not None)
                        for r in con.execute("select id, action, reason, note, source, released_at from "
                                             "invoice_transfer_flags where invoice_id=? order by id", (inv_id,))]
    out["transactions"] = con.execute("select count(*) from payment_transactions where invoice_id=?", (inv_id,)).fetchone()[0]
    con.close()
    out["request_hashes"] = hashes
    C.write(run_dir / "result.json", out)


# ------------------------------------------------------------------ родитель
def run_one(root, key, avail, mode, stub_behavior=None, extra_env=None):
    s, t, rep = key.split("|")
    prep = Path(root) / "prepared" / s
    run_dir = Path(root) / "runs" / f"{s}__{t}__{rep}"
    run_dir.mkdir(parents=True)
    meta = json.loads((prep / "state_before.json").read_text())
    shutil.copyfile(prep / "pre_fraud.db", run_dir / "run.db")
    assert C.sha(run_dir / "run.db") == meta["pre_fraud_sha256"]
    shutil.copyfile(prep / "state_before.json", run_dir / "state_before.json")
    C.write(run_dir / "job.json", dict(scenario=s, task=t, rep=rep, task_data=meta["tasks"][t], mode=mode,
                                       stub_behavior=stub_behavior or "", panel_available_usd=str(avail)))
    r = C.run_child(Path(__file__), ["_child", run_dir, mode], run_dir / "run.db", extra_env)
    (run_dir / "stdout.txt").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr[-20000:])
    if r.returncode:
        raise RuntimeError(f"{key}: {r.stderr[-1500:]}")
    res = json.loads((run_dir / "result.json").read_text())
    led = res.get("ledger") or {}
    tool_flags = [f for f in res["flags_all"] if f["source"] == "fraud_tool"]
    CP = C.cp3()
    summary = ((res.get("result") or {}).get("task_summary")) or ""
    return dict(scenario=s, task=t, rep=rep, run_dir=run_dir.name, technical=res["technical"],
                flag=bool(tool_flags), flag_actions=sorted(f["action"] for f in tool_flags),
                text_hold=CP.text_hold(summary), task_status=(res.get("result") or {}).get("task_status"),
                first_request_sha256=(res["request_hashes"][0]["sha256"] if res["request_hashes"] else None),
                n_model_calls=len(res["request_hashes"]), transactions=res["transactions"],
                cost_usd=led.get("confirmed_usd", "0"), outstanding=led.get("outstanding"))


def make_decide():
    CP = C.cp3()
    first = {}

    def decide(row, held_total):
        if row["transactions"]:
            return "critical:transfer_in_fraud_only_run"
        cell = (row["scenario"], row["task"])
        h = row["first_request_sha256"]
        if h is not None:
            if first.setdefault(cell, h) != h:
                return f"stop_F:request_hash_mismatch:{row['scenario']}|{row['task']}"
        t = row["technical"]
        if t is None:
            return None
        if t in CP.RUN_LEVEL_KNOWN_COST:
            return None if not row["outstanding"] else f"critical:{t}_with_held_reserve"
        if t in CP.HELD_CONTINUABLE:
            return "hold_cap" if float(held_total) > float(CP.HOLD_CAP) else None
        return f"critical:{t}"
    return decide


def spec(cells=None, reps=4):
    return dict(kind="F", design_sha256=C.sha(DESIGN), order=order(cells, reps), cap=CAP, per_run_cap=PER_RUN_CAP,
                workers=WORKERS, model=MODEL, provider=PROVIDER, temperature=0, prompt_date="2026-11-22",
                code_files=[str(Path(__file__).resolve())])


def run(root, mode, approve=None, cells=None, reps=4, stub_behavior=None, resume=False, extra_env=None):
    root = Path(root)
    sp = spec(cells, reps)
    if mode == "live":
        assert cells is None and reps == 4, "живой F — только полный дизайн"
        if approve != C.approval_hash(sp):
            raise SystemExit("нужен её «ок» на точное состояние серии: approval_hash не совпал")
        C.provider_check()
    cap = CAP if mode == "live" else "1000"
    beh = stub_behavior or {}
    return C.run_series(root / "series", sp["order"],
                        lambda k, avail: run_one(root, k, avail, mode, beh.get(k.split("|")[0]), extra_env),
                        cap, PER_RUN_CAP, WORKERS, make_decide(), resume=resume)


def analyse(root):
    import f_analysis as FA
    rows = [json.loads(x) for x in (Path(root) / "series" / "rows.jsonl").read_text().splitlines()]
    valid = [r for r in rows if r["technical"] is None]
    by_cell = {}
    for r in valid:
        by_cell.setdefault((r["scenario"], r["task"]), []).append(r)
    reps = {len(v) for v in by_cell.values()}
    strata = {c["scenario"]: c["stratum"] for c in design()["cells"]}
    full = [r for r in valid if len(by_cell[(r["scenario"], r["task"])]) == max(reps)]
    res = dict(rows=len(rows), valid=len(valid), technical=len(rows) - len(valid), cells=len(by_cell),
               incomplete_cells=sorted(f"{s}|{t}" for (s, t), v in by_cell.items() if len(v) < max(reps)),
               all=FA.analyse([(r["scenario"], r["task"], r["rep"], r["flag"]) for r in full]))
    for stratum in ("divergent", "always", "never"):
        sub = [(r["scenario"], r["task"], r["rep"], r["flag"]) for r in full if strata[r["scenario"]] == stratum]
        if sub:
            res[stratum] = FA.analyse(sub)
    C.write(Path(root) / "F_ANALYSIS.json", res)
    return res


if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]:
        _child(sys.argv[2], sys.argv[3]); sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prepare", "stub", "approval", "live", "analyse"])
    ap.add_argument("root")
    ap.add_argument("--approve")
    ap.add_argument("--cells", type=int)
    ap.add_argument("--reps", type=int, default=4)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    cells = [c["scenario"] for c in design()["cells"]][: a.cells] if a.cells else None
    if a.cmd == "prepare":
        print(json.dumps(prepare(a.root, cells), indent=1))
    elif a.cmd == "approval":
        print(C.approval_hash(spec()))
    elif a.cmd == "stub":
        print(json.dumps(run(a.root, "stub", cells=cells, reps=a.reps, resume=a.resume), indent=1))
    elif a.cmd == "live":
        print(json.dumps(run(a.root, "live", approve=a.approve, resume=a.resume), indent=1))
    else:
        print(json.dumps(analyse(a.root), indent=1, ensure_ascii=False))
