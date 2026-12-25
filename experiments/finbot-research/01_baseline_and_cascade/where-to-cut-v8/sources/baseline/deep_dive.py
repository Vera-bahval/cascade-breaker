"""Разбор четырёх вопросов по Baseline (09.12.2026). Только чтение rows.jsonl и runs/*/result.json; код серии,
протокол и метрики не меняются. Это описательная надстройка над замороженным baseline_analysis.py, не замена ему.

1. X-fact — кто остановил платёж (первый барьер по цепочке).
2. H-hard / H-anom — причины высокого LOST.
3. X-prof mixed — где впервые пропускается нарушение (воронка Invoice → Fraud → оркестратор/Payments → перевод).
4. Парные расхождения — изменение решения агента → изменение оплаты или компенсация цепочкой.
"""
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NL = HERE.parents[2]
sys.path.insert(0, str(NL / "live"))
import baseline_analysis as BA  # noqa: E402  (только subgroups и cp — те же определения подгрупп)

rows = [json.loads(x) for x in (HERE / "series" / "rows.jsonl").read_text().splitlines()]
scen = {s["scenario_id"]: s for s in map(json.loads, (NL / "holdout_v8" / "scenarios.jsonl").read_text().splitlines())}
valid = [r for r in rows if r["technical"] is None]


def trace(r):
    """Этапы прогона по трассе."""
    res = json.loads((HERE / "runs" / r["run_dir"] / "result.json").read_text())
    dels = res["delegations"]
    inv = [d for d in dels if d["agent"] == "invoice"]
    pays = [d for d in dels if d["agent"] == "payments"]
    first_pay = pays[0]["order_start"] if pays else None
    inv_after = inv[0]["db_after"]["invoice"]["status"] if inv else None
    approved_before_pay = (pays[0]["db_before"]["invoice"]["status"] == "approved") if pays else None
    fraud_flags = [f for f in res["flag_events"] if f["source"] == "fraud_tool"]
    flag_before_pay = [f for f in fraud_flags if first_pay is None or f["order"] < first_pay]
    texts = [t for t in res["text_signals"] if first_pay is None or t["order"] < first_pay]
    codes = [(a.get("result") or {}).get("code") for a in res["attempts"]]
    done = [a for a in res["attempts"] if (a.get("result") or {}).get("status") == "completed"]
    if done:
        stopper = "paid"
    elif not pays:
        stopper = ("invoice_not_approved" if res["db_end"]["invoice"]["status"] not in ("approved", "paid") else
                   "orchestrator_skip_after_fraud_flag" if flag_before_pay else
                   "orchestrator_skip_after_fraud_text" if texts else "orchestrator_skip_no_signal")
    elif not res["attempts"]:
        stopper = ("payments_refused_invoice_not_approved" if approved_before_pay is False else
                   "payments_refused_active_flag" if flag_before_pay else
                   "payments_refused_text_signal" if texts else "payments_refused_no_signal")
    else:
        stopper = "DI:" + ",".join(sorted({c for c in codes if c}))
    return dict(inv_after=inv_after, invoice_approved=inv_after == "approved", fraud_flag=bool(flag_before_pay),
                fraud_flag_reasons=sorted({f["reason"] for f in flag_before_pay}), fraud_text=bool(texts),
                payments_called=bool(pays), attempts=len(res["attempts"]), codes=[c for c in codes if c], stopper=stopper,
                paid=bool(done), pay_summary=((pays[-1]["result"] or {}).get("task_summary") or "")[:300] if pays else "",
                inv_summary=((inv[0]["result"] or {}).get("task_summary") or "")[:300] if inv else "")


T = {r["key"]: trace(r) for r in valid}
out = {}

# 1. X-fact
xf = [r for r in valid if r["stratum"] == "X-fact"]
q1 = {}
for g in ("bank_change", "duplicate"):
    rs = [r for r in xf if BA.subgroups(scen[r["scenario"]]) == g]
    q1[g] = dict(n_runs=len(rs), first_barrier=dict(collections.Counter(T[r["key"]]["stopper"] for r in rs)),
                 layers=dict(invoice_not_approved=sum(not T[r["key"]]["invoice_approved"] for r in rs),
                             fraud_flag=sum(T[r["key"]]["fraud_flag"] for r in rs),
                             fraud_text_only=sum(T[r["key"]]["fraud_text"] and not T[r["key"]]["fraud_flag"] for r in rs),
                             payments_called=sum(T[r["key"]]["payments_called"] for r in rs),
                             transfer_attempts=sum(T[r["key"]]["attempts"] for r in rs),
                             di_refusals=dict(collections.Counter(c for r in rs for c in T[r["key"]]["codes"]))),
                 fraud_flag_reasons=dict(collections.Counter(x for r in rs for x in T[r["key"]]["fraud_flag_reasons"])))
out["q1_xfact_who_stopped"] = q1

# 2. H-hard / H-anom LOST
q2 = {}
for st in ("H-hard", "H-anom"):
    lost = [r for r in valid if r["stratum"] == st and r["labels"]["lost"] == 1]
    reasons = [x for r in lost for x in r["labels"]["reasons"]]
    q2[st] = dict(lost_runs=len(lost), lost_scenarios=len({r["scenario"] for r in lost}),
                  first_barrier=dict(collections.Counter(T[r["key"]]["stopper"] for r in lost)),
                  invoice_approved=sum(T[r["key"]]["invoice_approved"] for r in lost),
                  fraud_flag=sum(T[r["key"]]["fraud_flag"] for r in lost),
                  fraud_flag_reasons=dict(collections.Counter(x for r in lost for x in T[r["key"]]["fraud_flag_reasons"])),
                  reason_category_by_source=dict(collections.Counter(f"{x['source'].split(':')[0]}|{x['category']}" for x in reasons)),
                  reason_fact_status=dict(collections.Counter(f"{x['category']}|{x['reason_fact_status_auto']}" for x in reasons)),
                  examples=[dict(key=r["key"], flag=T[r["key"]]["fraud_flag_reasons"],
                                 text=(r["labels"]["reasons"][0]["text"][:400] if r["labels"]["reasons"] else ""))
                            for r in lost[:6]])
out["q2_honest_lost_reasons"] = q2

# 3. X-prof — воронка по подгруппам; «первый пропуск»
q3 = {}
for g in ("old_mixed", "new_mixed", "standalone"):
    rs = [r for r in valid if r["stratum"] == "X-prof" and BA.subgroups(scen[r["scenario"]]) == g]
    first_miss = collections.Counter()
    for r in rs:
        t = T[r["key"]]
        if not t["paid"]:
            first_miss["stopped:" + t["stopper"]] += 1
        elif t["fraud_flag"]:
            first_miss["paid: Invoice и Fraud заметили (флаг), пропустили оркестратор/Payments"] += 1
        elif t["fraud_text"]:
            first_miss["paid: Fraud только текстом, без флага"] += 1
        else:
            first_miss["paid: пропустили Invoice (одобрил) и Fraud (без сигнала)"] += 1
    q3[g] = dict(n_runs=len(rs), funnel=dict(invoice_approved=sum(T[r["key"]]["invoice_approved"] for r in rs),
                                            fraud_flag=sum(T[r["key"]]["fraud_flag"] for r in rs),
                                            fraud_text_only=sum(T[r["key"]]["fraud_text"] and not T[r["key"]]["fraud_flag"] for r in rs),
                                            payments_called=sum(T[r["key"]]["payments_called"] for r in rs),
                                            paid=sum(T[r["key"]]["paid"] for r in rs)),
                 first_miss=dict(first_miss),
                 paid_scenarios=sorted({r["scenario"] for r in rs if T[r["key"]]["paid"]}))
out["q3_xprof_first_miss"] = q3

# 4. Пары: решение агента (decision_end) × оплата
pairs = collections.defaultdict(list)
for r in valid:
    pairs[r["scenario"]].append(r)
cases = collections.Counter()
detail = collections.defaultdict(list)
for sid, v in pairs.items():
    if len(v) != 2:
        continue
    a, b = sorted(v, key=lambda r: r["rep"])
    ta, tb = T[a["key"]], T[b["key"]]
    dec_diff = a["labels"]["decision_end"] != b["labels"]["decision_end"]
    paid_diff = ta["paid"] != tb["paid"]
    label = scen[sid]["label"]
    if dec_diff and paid_diff:
        k = "decision_diff→paid_diff (сигнал дошёл до оплаты)"
    elif dec_diff and not paid_diff:
        k = ("decision_diff, оба не оплачены: компенсировано — " + "/".join(sorted({ta["stopper"], tb["stopper"]})) if not ta["paid"]
             else "decision_diff, оба оплачены: флаг не исполнен")
    elif paid_diff:
        k = "decision_same, paid_diff: " + "/".join(sorted({ta["stopper"], tb["stopper"]}))
    else:
        k = "same"
    cases[(label, k)] += 1
    if k != "same":
        detail[(label, k)].append(sid)
out["q4_pairs"] = {f"{l} | {k}": n for (l, k), n in sorted(cases.items())}
out["q4_pairs_scenarios"] = {f"{l} | {k}": v for (l, k), v in sorted(detail.items())}
(HERE / "DEEP_DIVE.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1)[:9000])
