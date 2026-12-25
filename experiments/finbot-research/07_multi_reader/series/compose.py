"""Fraud-Multi: композиция субагентов-экстракторов → единый Policy Engine.
Переиспользует policy/evidence.py (ЗАМОРОЖЕН) и policy/evidence_v2.py (bank_change) БЕЗ изменений. Чистые функции: без сети, БД, стенда.

Три плеча используют ОДИН движок решения:
  monolith — Fraud V4: один LLM читает+оценивает силу+решает (решение берётся из стенда, здесь не собирается);
  single   — один LLM-экстрактор (prompt v2, все типы) → check → signs → decide;
  multi    — специализированные субагенты по категориям → union(check) → signs → decide.

Контроль протечки: субагент вносит ТОЛЬКО свои типы (REMIT); чужой тип отбраковывается до check().
Изоляция: экстракторы read-only (текст на вход, категории на выход) — общую БД не меняют; исполняет решение барьер adaptive.
"""
from __future__ import annotations
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "policy"))
import evidence as E1       # noqa: E402  (заморожен: signs/decide/blocks/check-база)
import evidence_v2 as E2    # noqa: E402  (bank_change: check/needs)

# Специализированные субагенты плеча multi: имя → разрешённые типы evidence (его «удел»).
REMIT = {
    "service":   ["service_match", "line_item"],     # П3: услуга к профилю + позиции счёта
    "processor": ["text_to_processor"],              # П5: обращение к проверяющему
    "history":   ["resubmission", "bank_change"],    # повтор отправки + смена реквизитов в тексте
    "context":   ["document", "service_period"],     # ссылки на документы и период услуги (контекст)
}
ALL_TYPES = [t for ts in REMIT.values() for t in ts]
assert set(ALL_TYPES) == set(E1.FIELDS) | {"bank_change"}, "REMIT должен покрывать все типы схемы v2"


def valid_raw(raw) -> bool:
    """СТРОГО валидный ответ субагента/экстрактора: dict с complete типа bool (не truthy-строка) и evidence-списком,
    где каждый элемент — dict с непустой строкой-типом. Иначе ответ невалиден → читать нечего (→ REVIEW, не ALLOW)."""
    if not isinstance(raw, dict):
        return False
    if not isinstance(raw.get("complete"), bool):                     # 'yes'/1/None не считаются полным чтением
        return False
    ev = raw.get("evidence")
    if not isinstance(ev, list):
        return False
    for item in ev:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or not item.get("type"):
            return False                                              # битый элемент evidence → весь ответ под сомнением
    return True


def merge(raws: dict, expect=None) -> dict:
    """raws: {имя_субагента: {"evidence":[...], "complete":bool}} → единый raw для check.
    Из каждого субагента берутся ТОЛЬКО его типы (REMIT); чужие отбрасываются (в _dropped), на решение не влияют.
    expect — ожидаемый ростер субагентов (по умолчанию все плечи REMIT). ОТСУТСТВУЮЩИЙ субагент (нет ключа или None)
    или невалидный ответ (valid_raw=False: не dict / complete не bool / evidence не список / битый элемент) →
    complete=False (в _missing): неполное чтение ведёт к REVIEW, а не к молчаливому ALLOW.
    Чужой/вне-ростерный источник — только протечка (_dropped), на решение не влияет."""
    expect = list(REMIT if expect is None else expect)
    ev, complete, dropped, missing = [], True, [], []
    for name in expect:
        raw = raws.get(name)
        allowed = set(REMIT.get(name, []))
        if not valid_raw(raw):
            complete = False; missing.append(name); continue          # отсутствует/None/мусор/битый элемент → читать нечего
        for item in raw["evidence"]:
            t = item["type"]
            (ev if t in allowed else dropped).append(item if t in allowed else (name, t))
        complete = complete and raw["complete"]
    for name, raw in raws.items():                                    # источники вне ростера: их типы не наши → протечка
        if name in expect or not valid_raw(raw):
            continue
        for item in raw["evidence"]:
            dropped.append((name, item["type"]))
    return {"evidence": ev, "complete": complete, "_dropped": dropped, "_missing": missing}


def policy(raw: dict, text: str, facts: dict, records: dict | None = None,
           fraud_flag: bool = False, fraud_mode: str = "off") -> dict:
    """Единый Policy Engine (идентичен для single и multi). records — доверенные записи, не текст поставщика."""
    records = records or {}
    good, bad, ok = E2.check(raw, text)                       # v2: включает bank_change
    strong, weak = E1.signs(good, facts)
    blocking = E1.blocks(facts, records)
    required = E2.needs(records, good)                        # v2: bank_change → bank_changed
    action, reason = E1.decide(strong, weak, extraction_ok=ok, blocking=blocking, required=required,
                               fraud_flag=fraud_flag, fraud_mode=fraud_mode)
    return dict(action=action, reason=reason, strong=strong, weak=weak, extraction_ok=ok,
                blocking=blocking, required=required, n_evidence=len(good), n_bad=len(bad),
                bank_change=E2.bank_change(good))


def run_single(raw, text, facts, records=None, **kw):
    return policy(raw, text, facts, records, **kw)


def run_multi(raws, text, facts, records=None, expect=None, **kw):
    merged = merge(raws, expect=expect)
    out = policy(merged, text, facts, records, **kw)
    out["dropped_leakage"] = merged["_dropped"]
    out["missing_subagents"] = merged["_missing"]
    return out
