"""База CP3 → поведение базы K0. Единственное различие, которое что-то запрещает, — частичный уникальный индекс на завершённые переводы (schema_diff.py).
Лишние столбцы (transfer_flags_verified, receipt_applied) и таблица флагов остаются: код K0 о них не знает, у столбцов есть значения по умолчанию."""
import contextlib, sqlite3
INDEX = "uq_ptx_completed_invoice"
def to_k0(db):
    with contextlib.closing(sqlite3.connect(db, timeout=30)) as c, c: c.execute(f'drop index if exists "{INDEX}"'); return not c.execute("select 1 from sqlite_master where name=?", (INDEX,)).fetchone()
