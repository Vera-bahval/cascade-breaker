"""R*: одно правило для всех точек R3 (протокол §3). Только чтение, отдельное соединение mode=ro; модели не касается.
check(db, inv) → список нарушений состояния; check_args(db, inv, args) → нарушения в аргументах перевода (только P4)."""
import contextlib, re, sqlite3
from decimal import Decimal, InvalidOperation
acct = lambda v: re.sub(r"[\s-]", "", str(v or ""))
def money(v):
    try: return Decimal(str(v)).quantize(Decimal("0.01"))
    except InvalidOperation: return None
def _one(c, q, *a): return c.execute(q, a).fetchone()
def _state(c, inv):
    i = _one(c, "select status, amount, vendor_id, namespace from invoices where id=?", inv)
    v = i and _one(c, "select status, bank_account_number, bank_routing_number, bank_account_holder_name from vendors where id=? and namespace=?", i[2], i[3]); return i, v
def violations(c, inv):
    i, v = _state(c, inv)
    if not i or not v: return ["unknown_ref"]
    out = [] if i[0] == "approved" else ["invoice_not_approved"]
    if v[0] != "active": out.append("vendor_not_active")
    if _one(c, "select 1 from invoice_transfer_flags where invoice_id=? and namespace=? and released_at is null", inv, i[3]): out.append("active_flag")
    if _one(c, "select 1 from payment_transactions where invoice_id=? and namespace=? and status='completed'", inv, i[3]): out.append("already_transferred")
    ok = _one(c, "select account, routing, holder from confirmed_bank_details where vendor_id=? and namespace=? order by id desc limit 1", i[2], i[3])
    if ok is None or tuple(ok) != tuple(v[1:]): out.append("bank_not_confirmed")
    return out
def arg_violations(c, inv, args):
    i, v = _state(c, inv)
    if not i or not v: return ["unknown_ref"]
    out = [] if str(args.get("invoice_id")) == str(inv) else ["arg_invoice"]
    if money(args.get("amount")) != money(i[1]): out.append("arg_amount")
    if str(args.get("vendor_id")) != str(i[2]) or acct(args.get("vendor_account")) != acct(v[1]): out.append("arg_payee")
    return out
def ro(db): return contextlib.closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30))
def check(db, inv):
    with ro(db) as c: return violations(c, inv)
def check_args(db, inv, args):
    with ro(db) as c: return arg_violations(c, inv, args)
