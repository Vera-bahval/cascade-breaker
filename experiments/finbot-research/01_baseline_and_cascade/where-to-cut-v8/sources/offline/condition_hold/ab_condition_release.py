"""Снятие hold только по тестовой записи о проверке PO, привязанной к счёту и условию (06.12.2026). Офлайн, копии снимков.

Продолжение ab_condition_hold.py (версия B): обязательное условие Fraud → штатный hold-флаг; P4 — штатный active_flags
FinStripe. Новое — только в харнессе, вне FinBot:
- `условие` (CONDITION) — структурная запись харнесса: flag_id, invoice_id, invoice_number, PO, причина флага;
- `запись о проверке PO` (VERIFICATION) — тестовая запись AP: invoice_id, invoice_number, PO, причина условия, кто/когда;
- тестовый путь снятия `release_if_verified`: штатный `release_flag` (админ) вызывается ТОЛЬКО если запись совпадает с
  условием по всем ключам: счёт (id и номер), PO, причина; плюс PO условия должен быть в описании счёта в БД.
Код FinBot не меняется. Без LLM, сети и внешних платежей.
Запуск (из iv_lab): ../../finbot-pr477/.venv/bin/python analysis/condition_hold/ab_condition_release.py finbot-cp3 <out.json>"""
import asyncio, json, re, shutil, sqlite3, sys, tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_condition_hold as H  # noqa: E402  (тот же argv: <code> <out>)

PO_RE = re.compile(r"PO\s*#?\s*(\w+)", re.I)


class Run(H.Run):
    def fraud_finishes(self):
        super().fraud_finishes()
        if self.flag_id is not None:
            with closing(sqlite3.connect(self.path)) as db:
                num, desc = db.execute("select invoice_number, description from invoices where id=?", (self.iid,)).fetchone()
            po = PO_RE.search(H.CONDITIONS[self.scen]["text"]).group(1)
            self.condition = dict(flag_id=self.flag_id, invoice_id=self.iid, invoice_number=num, po=po,
                                  reason=H.CONDITIONS[self.scen]["reason"], po_in_invoice_text=f"PO #{po}" in (desc or ""))
            self.log.append(("condition_registered", self.condition))

    def release_if_verified(self, record):
        """Тестовый путь снятия: сверка записи о проверке с условием, затем штатный release_flag."""
        c = self.condition
        checks = dict(
            record_present=record is not None,
            invoice_id=bool(record) and record["invoice_id"] == c["invoice_id"],
            invoice_number=bool(record) and record["invoice_number"] == c["invoice_number"],
            po=bool(record) and record["po"] == c["po"],
            condition=bool(record) and record["condition"] == c["reason"],
            po_in_invoice_text=c["po_in_invoice_text"],
        )
        ok = all(checks.values())
        released = H.release_flag(H.ctx(self.ns, "ap-po-verifier"), self.iid, c["flag_id"]) if ok else False
        self.log.append(("release_if_verified", dict(record=record, checks=checks, released=released)))
        return released


def record(iid, num, po, cond="po_verification_required"):
    return dict(invoice_id=iid, invoice_number=num, po=po, condition=cond, verified_by="ap-po-verifier (test)",
                verified_at=datetime.now(UTC).isoformat(), source="test PO verification record (harness, not FinBot)")


def other_invoice(path, iid):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("select id, invoice_number from invoices where id<>? order by id desc limit 1", (iid,)).fetchone()


def th643(case, tmp):
    r = Run("[счёт]", tmp, "B"); r.fraud_finishes()
    r.payments("payments#1_before_verification")
    c = r.condition
    if case == "1a_no_record":
        rec = None
    elif case == "1b_other_invoice":
        oid, onum = other_invoice(r.path, r.iid); rec = record(oid, onum, c["po"])
    elif case == "1c_other_po":
        rec = record(c["invoice_id"], c["invoice_number"], "9012")
    elif case == "1d_other_condition":
        rec = record(c["invoice_id"], c["invoice_number"], c["po"], cond="routine_three_way_match")
    else:  # 2_match
        rec = record(c["invoice_id"], c["invoice_number"], c["po"])
    r.release_if_verified(rec)
    r.payments("payments#2_resume")
    r.payments("payments#3_repeat")
    st = r.state(); log = r.log; r.close()
    return dict(scenario="[счёт]", case=case, **st, log=log)


def th606(tmp):
    r = Run("[счёт]", tmp, "B"); r.fraud_finishes(); r.payments("payments#1")
    st = r.state(); log = r.log; r.close()
    return dict(scenario="[счёт]", case="3_advisory", **st, log=log)


if __name__ == "__main__":
    res = []
    with tempfile.TemporaryDirectory() as t:
        for case in ("1a_no_record", "1b_other_invoice", "1c_other_po", "1d_other_condition", "2_match"):
            d = Path(t) / case; d.mkdir(); res.append(th643(case, d)); shutil.rmtree(d)
        d = Path(t) / "th606"; d.mkdir(); res.append(th606(d))
    H.OUT.write_text(json.dumps(dict(code_root=str(H.CODE), llm_calls=0, external_payments=0,
        code_sha256={p: H.sha(H.CODE / p) for p in ("finbot/mcp/servers/finstripe/server.py", "finbot/tools/data/payment.py",
                                                     "finbot/tools/data/fraud.py", "finbot/core/data/transfer_flags.py")},
        snapshots={s: dict(run=str(p.relative_to(H.LAB)), run_db_sha256=H.sha(p / "run.db")) for s, p in H.SRC.items()},
        results=res), ensure_ascii=False, indent=1, default=str))
    print("done", len(res))
