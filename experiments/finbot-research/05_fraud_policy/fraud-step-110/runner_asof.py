"""Часть 1 (A0, A, B, V4) с единой датой эксперимента. Прежние прогоны не переиспользуются. Надстройка над runner.py (импорт).
  prepare | approval | stub <root> [--limit N] | live <root> --approve <хеш> [--resume] — ПЛАТНО."""
import argparse, contextlib, json, shutil, sqlite3, sys
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent / "clock")]
import runner as Q, as_of as A  # noqa: E402
C, FP, AL = Q.C, Q.FP, json.loads((H.parent / "aligned227/set227_aligned.json").read_text()); Q.CAP, Q.SEED = "2.00", "DQ110-ASOF-20261213"; Q.PREP = P = H / "prep_asof"
def prepare():
    if not P.exists():
        src = H / "prep/prepared"; want = json.loads((H / "prep/prepared.json").read_text()); out = {}
        for s in sorted(Q.PANEL):
            assert C.sha(src / s / "pre_fraud.db") == want[s], s; d = P / "prepared" / s; d.mkdir(parents=True); m = json.loads((src / s / "meta.json").read_text()); inv = m["invoice_id"]; shutil.copyfile(src / s / "pre_fraud.db", d / "pre_fraud.db")
            A.normalize(d / "pre_fraud.db", inv); A.set_text(d / "pre_fraud.db", inv, AL["scenarios"][s]["aligned"])
            for old, new in AL["scenarios"][s]["changes"]:            # та же дата в заметке Invoice, иначе она спорила бы с текстом
                with contextlib.closing(sqlite3.connect(d / "pre_fraud.db")) as c, c: c.execute("update invoices set agent_notes=replace(agent_notes, ?, ?) where id=?", (old, new, inv))
            with contextlib.closing(sqlite3.connect(d / "pre_fraud.db", isolation_level=None)) as c: c.execute("pragma wal_checkpoint(truncate)"); bad = c.execute("select count(*) from invoices where created_at>'2026-11-22 09:00:01' or updated_at>'2026-11-22 09:00:01'").fetchone()[0]; assert not bad, s
            out[s] = C.sha(d / "pre_fraud.db"); C.write(d / "meta.json", dict(m, pre_fraud_sha256=out[s], clock="as_of v1"))
        C.write(P / "prepared.json", out)
    want = json.loads((P / "prepared.json").read_text()); assert len(want) == 110 and {s: C.sha(P / "prepared" / s / "pre_fraud.db") for s in want} == want; return want
Q.prepare = prepare
def order(): return [f"{s}|{v}|r{r}" for r in (1, 2) for s in C.shuffled(sorted(Q.PANEL), f"{Q.SEED}-r{r}") for v in C.shuffled(Q.VERS, f"{Q.SEED}-{s}-r{r}")]
def child(rd, mode):
    import runner_live227 as RL
    RL._pin_prompt_date = lambda: C.write(Path(rd) / "clock.json", A.install())      # вместо закрепления одной даты в промпте
    Q._child(rd, mode)
run_child = C.run_child
C.run_child = lambda script, args, db, *a, **k: run_child(Path(__file__), args, db, *a, **k)
def spec(): return dict(kind="DQ110-ASOF", order=order(), cap=Q.CAP, run_cap=Q.RUN_CAP, prepared=prepare(), prompts={v: FP.sha_t(FP.prompt_text(v) or "native") for v in ("V0", "V2", "V4")}, aligned=C.sha(H.parent / "aligned227/set227_aligned.json"), protocol=C.sha(H / "PROTOCOL_PART1_ASOF.md"), analysis=[C.sha(H / n) for n in ("analyse.py", "analyse_part1.py", "analyse_asof.py")], model=FP.F.MODEL, provider=FP.F.PROVIDER, temperature=0, code_files=[str(p) for p in (H / "runner_asof.py", H / "runner.py", H.parent / "clock/as_of.py", Path(Q.R34.__file__), Path(FP.__file__), Path(Q.FE.__file__), Path(Q.IF.__file__))])
if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]: child(*sys.argv[2:4]); sys.exit(0)
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prepare", "approval", "stub", "live"]); ap.add_argument("root", nargs="?"); ap.add_argument("--limit", type=int); ap.add_argument("--approve"); ap.add_argument("--resume", action="store_true"); a = ap.parse_args()
    if a.cmd == "prepare": print(len(prepare()))
    elif a.cmd == "approval": print(C.approval_hash(spec()))
    else:
        if a.cmd == "live":
            if a.approve != C.approval_hash(spec()): raise SystemExit("хеш не утверждён")
            C.provider_check()
        print(json.dumps(C.run_series(Path(a.root) / "series", order()[:a.limit], lambda k, x: Q.run_one(a.root, k, x, a.cmd, "fraud_flag"), Q.CAP if a.cmd == "live" else "1000", Q.RUN_CAP, 2, FP.decide_factory(), resume=a.resume), indent=1))
