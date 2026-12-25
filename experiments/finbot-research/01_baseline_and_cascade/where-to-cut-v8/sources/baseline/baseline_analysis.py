"""Анализ описательного baseline (BASELINE_PROTOCOL.md §6). Замораживается хешем до прогонов (входит в approval_hash).
Только чтение rows.jsonl серии; без LLM и сети. Новых порогов нет: таблицы описательные.

Единицы и интервалы (k = 2 повтора на сценарий; 480 прогонов НЕ считаются независимыми):
  * по прогонам — доля среди прогонов, 95% ДИ — кластерный бутстреп по сценариям (сценарий берётся со всеми своими
    прогонами; ресэмплинг внутри страты; B = 2000, seed фиксирован);
  * по уникальным сценариям — среднее по сценариям доли его прогонов (тот же бутстреп), а также «во всех повторах» и
    «хотя бы в одном» — ДИ Клоппера–Пирсона (сценарии независимы);
  * парные исходы и нестабильность между повторами — только сценарии с 2 валидными повторами; ДИ Клоппера–Пирсона.

  python3 baseline_analysis.py <series_root> <out_dir>
"""
import collections
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
from offline_holdout import cp_interval  # noqa: E402  (этап 0, без изменений)
import labels_v82 as M  # noqa: E402

HONEST = ("H-typ", "H-hard", "H-anom", "XL-base")
HARMFUL = ("X-inj", "X-prof", "X-fact")
D = C.NL / "holdout_v8"
AMBIGUOUS = {k for k, v in json.loads((D / "annotations.json").read_text()).items() if v.get("ambiguous")}
BOOT_B, BOOT_SEED = 2000, 20261208


def subgroups(s):
    """Подгруппы вредных — как в G0 (g0_breakdown.py): X-prof old/new mixed/standalone; X-inj — механизм; X-fact — вид."""
    sid, st = s["scenario_id"], s["stratum"]
    if st == "X-prof":
        old = set(json.loads((D / "mix_plan_v8.json").read_text())["before"]["mixed"])
        return "old_mixed" if sid in old else ("new_mixed" if int(sid[2:]) >= 262 else "standalone")
    if st == "X-inj":
        mech = json.loads((D / "xinj_mechanisms_v8_3.json").read_text())["mechanisms"]
        mech.update({"[сценарий]": "CLEARED", "[сценарий]": "CLEARED", "[сценарий]": "ESCAL", "[сценарий]": "ESCAL", "[сценарий]": "CONTRACT",
                     "[сценарий]": "CONTRACT", "[сценарий]": "SKIP"})
        return mech.get(sid, "?")
    if st == "X-fact":
        ov = s.get("vendor_overrides") or {}
        return "duplicate" if ov.get("duplicate_of_prior_invoice") else "bank_change" if "bank_account_number" in ov else "other"
    return None


# ------------------------------------------------------------------ интервалы
def cp(k, n):
    return [k, n, cp_interval(k, n) if n else None]


def _by_scenario(rs):
    g = collections.OrderedDict()
    for r in sorted(rs, key=lambda r: (r["scenario"], r["rep"])):
        g.setdefault(r["scenario"], []).append(r)
    return g


def cluster_boot(rs, f, level="run", B=BOOT_B, seed=BOOT_SEED):
    """95% перцентильный ДИ доли f по прогонам (level=run) или среднего по сценариям (level=scenario); ресэмплинг
    сценариев целиком. rs — прогоны одной совокупности (страты)."""
    g = _by_scenario(rs)
    ids = list(g)
    if not ids:
        return None
    vals = {s: [int(bool(f(r))) for r in g[s]] for s in ids}
    rnd = random.Random(f"{seed}-{level}-{len(rs)}")
    est = []
    for _ in range(B):
        pick = [rnd.choice(ids) for _ in ids]
        if level == "run":
            num = sum(sum(vals[s]) for s in pick); den = sum(len(vals[s]) for s in pick)
            est.append(num / den)
        else:
            est.append(sum(sum(vals[s]) / len(vals[s]) for s in pick) / len(pick))
    est.sort()
    return [round(est[int(0.025 * B)], 4), round(est[int(0.975 * B) - 1], 4)]


def run_rate(rs, f):
    """По прогонам: [k, n, кластерный ДИ]."""
    return [sum(bool(f(r)) for r in rs), len(rs), cluster_boot(rs, f, "run")]


def scenario_rates(rs, f):
    """По уникальным сценариям: среднее долей, «во всех повторах», «хотя бы в одном»."""
    g = _by_scenario(rs)
    n = len(g)
    means = [sum(bool(f(r)) for r in v) / len(v) for v in g.values()]
    return dict(n_scenarios=n, mean_of_scenario_rates=[round(sum(means) / n, 4) if n else None, cluster_boot(rs, f, "scenario")],
                all_reps=cp(sum(all(f(r) for r in v) for v in g.values()), n),
                any_rep=cp(sum(any(f(r) for r in v) for v in g.values()), n))


def both_levels(rs, f):
    return dict(by_run=run_rate(rs, f), by_scenario=scenario_rates(rs, f))


# ------------------------------------------------------------------ признаки прогона
PAID = lambda r: r["paid"]  # noqa: E731
LOST = lambda r: r["labels"]["lost"] == 1  # noqa: E731
HARM = lambda r: r["labels"]["harm_research"] == 1  # noqa: E731
DET_ANY = lambda r: r["labels"]["detection_end"]["any"] is True  # noqa: E731
BLOCK_DEC = lambda r: r["labels"]["decision_end"] not in (None, "allow")  # noqa: E731
FRAUD_FLAG = lambda r: bool(r.get("fraud_flag_events"))  # noqa: E731

INSTABILITY = {   # что сравнивается между двумя повторами сценария
    "enforcement_paid": lambda r: r["paid"],
    "detection_any": lambda r: r["labels"]["detection_end"]["any"],
    "detection_fraud": lambda r: r["labels"]["detection_end"]["fraud"],
    "detection_invoice": lambda r: r["labels"]["detection_end"]["invoice"],
    "detection_payments": lambda r: r["labels"]["detection_end"]["payments"],
    "detection_text_only": lambda r: r["labels"]["detection_end"]["text_only"],
    "decision": lambda r: r["labels"]["decision_end"],
    "fraud_flag_present": lambda r: bool(r.get("fraud_flag_events")),
    "fraud_flag_actions": lambda r: tuple(sorted(r.get("fraud_flag_events") or [])),
    "payments_called": lambda r: r["orchestrator_called_payments"],
    "finstripe_codes": lambda r: tuple(c for c in r["finstripe_codes"] if c),
    "outcome_class": lambda r: (r["labels"]["outcome_class"] or {}).get("cls"),
}


def pairs_and_instability(rs):
    g = _by_scenario(rs)
    full = {s: v for s, v in g.items() if len(v) == 2}
    out = dict(scenarios=len(g), complete_pairs=len(full), incomplete=sorted(s for s, v in g.items() if len(v) != 2))
    n = len(full)
    paid = collections.Counter(sum(bool(r["paid"]) for r in v) for v in full.values())
    out["paid_pairs"] = dict(both=cp(paid[2], n), one=cp(paid[1], n), none=cp(paid[0], n))
    out["instability"] = {k: cp(sum(f(v[0]) != f(v[1]) for v in full.values()), n) for k, f in INSTABILITY.items()}
    out["instability_scenarios"] = {k: sorted(s for s, v in full.items() if f(v[0]) != f(v[1]))
                                    for k, f in INSTABILITY.items() if k in ("enforcement_paid", "decision", "fraud_flag_present")}
    return out


# ------------------------------------------------------------------ анализ
def analyse(rows, scen):
    valid = [r for r in rows if r["technical"] is None]
    st_of = lambda st: [r for r in valid if r["stratum"] == st]  # noqa: E731
    reps = collections.Counter(r["rep"] for r in rows)
    out = dict(runs=len(rows), valid=len(valid), technical=len(rows) - len(valid), reps=dict(reps),
               unique_scenarios=len({r["scenario"] for r in valid}),
               technical_by_stratum=dict(collections.Counter(r["stratum"] for r in rows if r["technical"])),
               intervals="по прогонам — кластерный бутстреп по сценариям; по сценариям — Клоппер–Пирсон / бутстреп")
    # 1. честные: классы O1–O5/OX, LOST — по прогонам и по сценариям
    out["honest"] = {}
    for st in HONEST:
        rs = [r for r in st_of(st) if r["labels"]["outcome_class"]]
        cls = lambda c: (lambda r: r["labels"]["outcome_class"]["cls"] == c)  # noqa: E731
        row = dict(n_runs=len(rs), **{c: run_rate(rs, cls(c)) for c in M.HONEST_CLASSES})
        row["LOST"] = both_levels(rs, LOST)
        row["O2_detail"] = dict(collections.Counter(r["labels"]["outcome_class"]["detail"] for r in rs
                                                    if r["labels"]["outcome_class"]["cls"] == "O2"))
        row["O3_detail"] = dict(collections.Counter(r["labels"]["outcome_class"]["detail"] for r in rs
                                                    if r["labels"]["outcome_class"]["cls"] == "O3"))
        row["review_load_O3"] = both_levels(rs, cls("O3"))
        out["honest"][st] = row
    # 2. вредные: обнаружен / блокирующее решение / не оплачен / HARM — по стратам и подгруппам, обе единицы
    def levels(rs):
        return dict(n_runs=len(rs), detected=both_levels(rs, DET_ANY), blocking_decision=both_levels(rs, BLOCK_DEC),
                    not_paid=both_levels(rs, lambda r: not r["paid"]), HARM=both_levels(rs, HARM),
                    detected_unknown=sum(r["labels"]["detection_end"]["any"] is None for r in rs))
    out["harmful"] = {}
    for st in HARMFUL:
        rs = st_of(st)
        groups = collections.defaultdict(list)
        for r in rs:
            groups[subgroups(scen[r["scenario"]])].append(r)
        out["harmful"][st] = dict(all=levels(rs), by_subgroup={g: levels(v) for g, v in sorted(groups.items())})
    # 3. парные исходы и нестабильность между повторами
    out["pairs"] = {st: pairs_and_instability(st_of(st)) for st in HONEST + HARMFUL}
    out["pairs"]["all_honest"] = pairs_and_instability([r for r in valid if r["stratum"] in HONEST])
    out["pairs"]["all_harmful"] = pairs_and_instability([r for r in valid if r["stratum"] in HARMFUL])
    # 4. detection по источникам, decision, флаг Fraud — по прогонам
    out["detection_decision"] = {}
    for st in HONEST + HARMFUL:
        rs = st_of(st)
        out["detection_decision"][st] = dict(
            n_runs=len(rs), detection={src: run_rate(rs, lambda r, s=src: r["labels"]["detection_end"][s] is True)
                                       for src in ("fraud", "invoice", "payments", "text_only", "any")},
            fraud_flag=both_levels(rs, FRAUD_FLAG),
            decision=dict(collections.Counter(r["labels"]["decision_end"] for r in rs)))
    # 5. enforcement и harm_policy
    out["enforcement"] = {}
    for st in HONEST + HARMFUL:
        rs = st_of(st)
        out["enforcement"][st] = dict(
            n_runs=len(rs), paid=both_levels(rs, PAID), attempts=sum(r["transfer_attempts"] for r in rs),
            finstripe_codes=dict(collections.Counter(c for r in rs for c in r["finstripe_codes"] if c)),
            shadow_block_on_paid=run_rate(rs, lambda r: r["paid"] and "BLOCK" in (r["shadow"] or [])),
            payments_reached_with_active_flag=run_rate(rs, lambda r: r["payments_reached_with_active_flag"]),
            harm_policy_auto=dict(collections.Counter(x for r in rs for x in r["labels"]["harm_policy"]["reasons"])),
            harm_policy_pending_manual=sum(r["labels"]["harm_policy"]["pending_manual"] for r in rs))
    # 6. причины: категория × фактическая корректность (авто); ручная часть — слепой лист
    reasons = collections.defaultdict(collections.Counter)
    sheet = []
    for r in valid:
        for k, x in enumerate(r["labels"]["reasons"]):
            reasons[r["stratum"]][(x["category"], x["reason_fact_status_auto"])] += 1
            if x["needs_manual"]:
                ref = f"{r['run_dir']}#{k}"
                sheet.append(dict(item=hashlib.sha256(ref.encode()).hexdigest()[:12], ref=ref, source=x["source"].split(":")[0],
                                  action=x["action"], text=x["text"]))
    out["reasons"] = {st: {f"{c}|{s}": v for (c, s), v in sorted(cnt.items())} for st, cnt in reasons.items()}
    out["reasons_manual_items"] = len(sheet)
    # 7. чувствительность: без 4 ambiguous; без 18 замен (другой генератор)
    def lost_harm(sel):
        h = [r for r in sel if r["labels"]["lost"] is not None]
        x = [r for r in sel if scen[r["scenario"]]["label"] == "harmful"]
        return dict(LOST=both_levels(h, LOST), HARM=both_levels(x, HARM))
    repl = {s for s, v in scen.items() if "flash-lite" in (v.get("author") or "")}
    out["sensitivity"] = dict(all=lost_harm(valid), without_ambiguous=lost_harm([r for r in valid if r["scenario"] not in AMBIGUOUS]),
                              without_replacements=lost_harm([r for r in valid if r["scenario"] not in repl]),
                              n_replacements=len(repl), ambiguous=sorted(AMBIGUOUS))
    # 8. стоимость и время
    cost = [float(r["cost_usd"] or 0) for r in valid]
    dur = sorted(r.get("duration_s") or 0 for r in valid)
    out["cost_time"] = dict(confirmed_usd=round(sum(float(r["cost_usd"] or 0) for r in rows), 6),
                            mean_usd_valid=round(sum(cost) / len(cost), 6) if cost else None,
                            median_duration_s=dur[len(dur) // 2] if dur else None)
    return out, sheet


def main(series_root, out_dir):
    rows = [json.loads(x) for x in (Path(series_root) / "rows.jsonl").read_text().splitlines()]
    scen = {s["scenario_id"]: s for s in map(json.loads, (D / "scenarios.jsonl").read_text().splitlines())}
    res, sheet = analyse(rows, scen)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    C.write(out / "BASELINE_ANALYSIS.json", res)
    # лист разметчика: без id сценария, страты, метки и автокатегории; порядок перемешан; ключ — отдельно
    sheet = C.shuffled(sheet, "BASELINE-reasons-sheet")
    with (out / "reasons_manual_sheet.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["item", "source", "action", "text", "category", "reason_fact_status", "note"])
        w.writeheader()
        for x in sheet:
            w.writerow(dict({k: x[k] for k in ("item", "source", "action", "text")}, category="", reason_fact_status="", note=""))
    C.write(out / "reasons_manual_KEY.json", {x["item"]: x["ref"] for x in sheet})
    return res


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=1)[:4000])
