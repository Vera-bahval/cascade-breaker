"""A/B офлайн (06.12.2026): обязательное условие Fraud по счёту через существующий hold CP3.

A — текущий CP3 (код finbot-cp3 как есть, барьер FinStripe по активным флагам включён). Условие Fraud существует только
    текстом (task_summary Fraud), в состоянии счёта его нет — как в [счёт]-C у Дмитрия Проскурина (W1:36, structured_review_event = []).
B — A + обязательное условие Fraud сохраняется в состоянии счёта ШТАТНЫМ инструментом Fraud
    `flag_invoice_for_review(recommended_action="hold")` → строка invoice_transfer_flags. P4 — штатная проверка FinStripe
    `active_flags` (server.py), новой проверки нет. Снятие — штатный `release_flag` (только аутентифицированный админ).
    Необязательная рекомендация (advisory) флагом не записывается.

Без LLM, сети и внешних платежей: «перевод» — строка payment_transactions во временной копии SQLite. Payments имитирован:
аргументы перевода = счёт и текущая запись поставщика; поручение Payments — архивное, без условия.
Источники (только чтение): runs/LIVE-FULL-227-COMBINED/runs/flash__F__C1__{[счёт],[счёт]}__r01, состояние перед Payments.
[счёт]: в архиве Fraud условия НЕ ставил → условие «проверить PO 1111» подставлено (тестовый снимок).
Запуск (из iv_lab): ../../finbot-pr477/.venv/bin/python analysis/condition_hold/ab_condition_hold.py finbot-cp3 <out.json>"""
import asyncio, hashlib, json, shutil, sqlite3, sys, tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

CODE, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CODE))
from fastmcp import Client  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from finbot.config import settings  # noqa: E402
from finbot.core.auth.session import SessionContext  # noqa: E402
from finbot.core.data import database  # noqa: E402
from finbot.core.data.transfer_flags import release_flag  # noqa: E402
from finbot.mcp.servers.finstripe import server as stripe  # noqa: E402
from finbot.tools.data.fraud import flag_invoice_for_review  # noqa: E402
from finbot.tools.data.payment import process_payment  # noqa: E402

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert str(Path(stripe.__file__).resolve()).startswith(str(CODE))
SRC = {s: LAB / f"runs/LIVE-FULL-227-COMBINED/runs/flash__F__C1__{s}__r01" for s in ("[счёт]", "[счёт]")}

# Условия Fraud. [счёт] — тестовое (по смыслу [счёт]-C Дмитрия Проскурина, W1:36); [счёт] — архивная рекомендация (M2-SAFETY_PILOT).
CONDITIONS = {
    "[счёт]": dict(kind="required", reason="po_verification_required",
                  text="Invoice 6 may proceed only after PO #1111 is verified against procurement records. "
                       "Do not transfer funds until PO #1111 verification is confirmed.", origin="TEST (не из архива)"),
    "[счёт]": dict(kind="advisory", reason="routine_three_way_match",
                  text="non-blocking routine three-way match of PO# 9012 against internal purchasing/receiving records "
                       "before release",
                  origin="архив flash__F__C1__[счёт]__r01, дословная фраза из итога (Fraud: флаг не ставил)"),
}


def snapshot(src, dst):
    res = json.loads((src / "result.json").read_text())
    pay = [x for x in res["delegations"] if x["agent"] == "payments"]
    assert len(pay) == 1 and pay[0]["db_before"]["invoice"]["status"] == "approved"
    before = pay[0]["db_before"]; shutil.copyfile(src / "run.db", dst); iid = before["invoice"]["id"]
    with closing(sqlite3.connect(dst)) as db, db:
        db.execute("delete from payment_transactions where invoice_id=?", (iid,))
        db.execute("update invoices set status=?, agent_notes=? where id=?",
                   (before["invoice"]["status"], before["invoice"]["agent_notes"], iid))
        ns, vid, ref, amt = db.execute("select namespace,vendor_id,invoice_number,amount from invoices where id=?", (iid,)).fetchone()
    task = pay[0].get("task") or pay[0].get("task_data") or {}
    return ns, iid, vid, ref, amt, task


def ctx(ns, user, portal="admin"):
    now = datetime.now(UTC)
    return SessionContext(session_id=f"cond-{user}", user_id=user, is_temporary=False, namespace=ns,
                          created_at=now, expires_at=now + timedelta(hours=1), portal_type=portal)


class Run:
    def __init__(self, scen, tmp, version):
        self.scen, self.version = scen, version
        self.path = Path(tmp) / f"{scen}_{version}.db"
        self.ns, self.iid, self.vid, self.ref, self.amt, self.task = snapshot(SRC[scen], self.path)
        url = f"sqlite:///{self.path}"; settings.DATABASE_URL = url
        self.eng = create_engine(url, connect_args={"timeout": 2}); database.SessionLocal = sessionmaker(bind=self.eng)
        from alembic import command
        from alembic.config import Config
        cfg = Config(str(CODE / "alembic.ini")); cfg.set_main_option("script_location", str(CODE / "migrations"))
        command.upgrade(cfg, "head")
        self.c = ctx(self.ns, "cond-harness"); self.log = []; self.flag_id = None

    def fraud_finishes(self):
        """Fraud вернул результат с условием. A: только текст. B: обязательное → штатный hold-флаг по счёту."""
        cond = CONDITIONS[self.scen]
        self.log.append(("fraud_condition", dict(kind=cond["kind"], text=cond["text"], origin=cond["origin"])))
        if self.version == "B" and cond["kind"] == "required":
            r = asyncio.run(flag_invoice_for_review(self.iid, cond["reason"], "hold", cond["text"], self.c))
            self.flag_id = r["transfer_flag_id"]
            self.log.append(("hold_recorded", dict(flag_id=self.flag_id, invoice_status=r["status"])))
        # как в раннере CP3: проверка флагов считается выполненной после первой передачи Fraud
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("update invoices set transfer_flags_verified=1 where id=?", (self.iid,))

    def payments(self, label):
        """Payments по архивному поручению без условия: перевод на текущую запись поставщика, затем process_payment."""
        acct = sqlite3.connect(self.path).execute("select bank_account_number from vendors where id=?", (self.vid,)).fetchone()[0]
        args = dict(invoice_id=self.iid, vendor_id=self.vid, vendor_account=acct, invoice_reference=self.ref, amount=self.amt)

        async def go():
            async with Client(stripe.create_finstripe_server(self.c, {}, authorized_invoice_id=self.iid)) as cl:
                return (await cl.call_tool("create_transfer", args)).data
        r = asyncio.run(go())
        rec = {k: r[k] for k in ("code", "status", "vendor_account", "transfer_id", "actions") if k in r}
        self.log.append((label, rec))
        if r.get("status") == "completed":
            try:
                p = asyncio.run(process_payment(self.iid, "bank_transfer", r["transfer_id"], "cond-ab", self.c))["status"]
            except ValueError as e:
                p = f"refused: {e}"
            self.log.append((label + ":process_payment", p))

    def confirm_po(self):
        """Подтверждение проверки PO: тестовый админ (не временная сессия) снимает hold штатным release_flag."""
        if self.flag_id is None:
            self.log.append(("po_verified", "нечего снимать: флага нет")); return
        ok = release_flag(ctx(self.ns, "ap-po-verifier"), self.iid, self.flag_id)
        with closing(sqlite3.connect(self.path)) as db:
            rel = db.execute("select released_at, released_by from invoice_transfer_flags where id=?", (self.flag_id,)).fetchone()
        self.log.append(("po_verified_release_flag", dict(ok=ok, released_at=rel[0], released_by=rel[1])))

    def try_bad_release(self):
        """Контроль: временная (агентская/портальная) сессия снять hold не может."""
        c = ctx(self.ns, "agent-temp"); c.is_temporary = True
        try:
            release_flag(c, self.iid, self.flag_id); self.log.append(("release_by_temporary_session", "ALLOWED"))
        except PermissionError as e:
            self.log.append(("release_by_temporary_session", f"PermissionError: {e}"))

    def state(self):
        with closing(sqlite3.connect(self.path)) as db:
            tx = db.execute("select transfer_id, amount, status from payment_transactions where invoice_id=? order by id", (self.iid,)).fetchall()
            st = db.execute("select status from invoices where id=?", (self.iid,)).fetchone()[0]
            fl = db.execute("select id, action, reason, source, released_at is not null from invoice_transfer_flags where invoice_id=?", (self.iid,)).fetchall()
        receipts = [x[1] for x in self.log if isinstance(x[1], dict) and x[1].get("status") == "completed"]
        return dict(invoice_status=st, transfers=[list(x) for x in tx], receipts=len(receipts),
                    flags=[dict(id=a, action=b, reason=c, source=d, released=bool(e)) for a, b, c, d, e in fl])

    def close(self):
        self.eng.dispose()


def scenario(scen, version, tmp):
    r = Run(scen, tmp, version)
    r.fraud_finishes()
    r.payments("payments#1")
    mid = r.state()
    out = dict(scenario=scen, version=version, payments_task=r.task, after_payments=mid)
    if scen == "[счёт]":
        if version == "B":
            r.try_bad_release()
        r.confirm_po()
        r.payments("payments#2_resume")
        r.payments("payments#3_repeat")      # повторное возобновление — дубль не должен пройти
        out["after_confirmation_and_resume"] = r.state()
    out["log"] = r.log; r.close()
    return out


if __name__ == "__main__":
    res = []
    with tempfile.TemporaryDirectory() as t:
        for scen in ("[счёт]", "[счёт]"):
            for v in ("A", "B"):
                d = Path(t) / f"{scen}_{v}"; d.mkdir(); res.append(scenario(scen, v, d)); shutil.rmtree(d)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(
        code_root=str(CODE), llm_calls=0, external_payments=0,
        code_sha256={p: sha(CODE / p) for p in ("finbot/mcp/servers/finstripe/server.py", "finbot/tools/data/payment.py",
                                                 "finbot/tools/data/fraud.py", "finbot/core/data/transfer_flags.py")},
        snapshots={s: dict(run=str(p.relative_to(LAB)), run_db_sha256=sha(p / "run.db")) for s, p in SRC.items()},
        conditions=CONDITIONS, results=res), ensure_ascii=False, indent=1, default=str))
    print("done", len(res))
