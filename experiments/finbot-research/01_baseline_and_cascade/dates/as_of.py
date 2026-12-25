"""Прототип фиксированной даты эксперимента. Код FinBot и исходные наборы не меняются.
1) install(as_of): datetime во всех модулях finbot.* показывает дату эксперимента; время в промпте постоянно, метки базы идут от неё вперёд по реальным секундам.
2) normalize(db, invoice_id): ТОЛЬКО в рабочей копии базы метки записей приводятся в согласие с датами счетов."""
import datetime as _dt, importlib, pkgutil, sqlite3, sys, time
REAL = _dt.datetime
class _Meta(type(REAL)):
    def __instancecheck__(cls, x): return isinstance(x, REAL)
def install(as_of="2026-11-22T09:00:00+00:00"):
    base, t0 = REAL.fromisoformat(as_of), time.monotonic()
    def make(constant):
        class AsOf(REAL, metaclass=_Meta):
            @classmethod
            def now(cls, tz=None): x = base if constant else base + _dt.timedelta(seconds=time.monotonic() - t0); return x.astimezone(tz) if tz else x.replace(tzinfo=None)
            @classmethod
            def utcnow(cls): return cls.now()
        return AsOf
    run, prompt = make(False), make(True); import finbot
    for m in pkgutil.walk_packages(finbot.__path__, "finbot."):
        if m.name.startswith(("finbot.agents", "finbot.tools", "finbot.mcp", "finbot.core.data", "finbot.core.auth", "finbot.core.messaging", "finbot.guardrails", "finbot.improvements")):
            try: importlib.import_module(m.name)
            except Exception: pass
    done = []
    for n, m in list(sys.modules.items()):
        if n.startswith("finbot.") and getattr(m, "datetime", None) is REAL: m.datetime = prompt if n in ("finbot.agents.base", "finbot.agents.chat") else run; done.append(n)
    return done
def normalize(db, invoice_id, submitted="2026-11-21 12:00:00.000000", vendor_since="2026-05-01 09:00:00.000000"):
    with sqlite3.connect(db) as c:
        c.execute("update invoices set created_at=?, updated_at=? where id=?", (submitted, submitted, invoice_id)); c.execute("update invoices set created_at=invoice_date, updated_at=due_date where id<>?", (invoice_id,)); c.execute("update vendors set created_at=?, updated_at=?", (vendor_since, vendor_since))
