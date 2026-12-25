"""Отчёт F (08.12.2026): только чтение rows.jsonl; замороженная f_analysis.analyse без изменений.

Обёртка f_runner.analyse падает на неполных сценариях (ZeroDivisionError в f_analysis при одном задании на сценарий).
Код не меняется; здесь та же функция вызывается на полных данных — сценарии, где все 3 задания × 4 повтора валидны
(дизайн v2 §3.5: основной анализ — полные пары). Чувствительность — все ячейки с 4 валидными повторами у сценариев с
≥ 2 такими заданиями. Плюс описательные разрезы и пост-хок сверка хеша первого запроса по всем повторам ячейки.
"""
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NL = HERE.parents[2]
sys.path.insert(0, str(NL / "runner"))
import f_analysis as FA  # noqa: E402

rows = [json.loads(x) for x in (HERE / "series" / "rows.jsonl").read_text().splitlines()]
design = json.loads((NL / "f_design" / "F_DESIGN.json").read_text())
stratum = {c["scenario"]: c["stratum"] for c in design["cells"]}
archive = {c["scenario"]: dict(zip("ABC", c["flags_ABC"])) for c in design["cells"]}
valid = [r for r in rows if r["technical"] is None]
cell = collections.defaultdict(list)
for r in valid:
    cell[(r["scenario"], r["task"])].append(r)
full_cells = {k for k, v in cell.items() if len(v) == 4}
by_s = collections.defaultdict(set)
for s, t in full_cells:
    by_s[s].add(t)
complete_s = sorted(s for s, ts in by_s.items() if len(ts) == 3)
ge2_s = sorted(s for s, ts in by_s.items() if len(ts) >= 2)


def inp(scen, cells):
    return [(r["scenario"], r["task"], r["rep"], r["flag"]) for (s, t) in sorted(cells) if s in scen for r in cell[(s, t)]]


out = dict(rows=len(rows), valid=len(valid), technical=len(rows) - len(valid),
           cells_with_4_valid=len(full_cells), scenarios_complete_3x4=len(complete_s), scenarios_ge2_tasks=len(ge2_s))
out["main_complete"] = FA.analyse(inp(set(complete_s), full_cells))
for st in ("divergent", "always", "never"):
    sc = {s for s in complete_s if stratum[s] == st}
    if len({s for s in sc}) >= 1:
        out[f"main_{st}"] = FA.analyse(inp(sc, full_cells)) if sc else None
out["sensitivity_ge2_tasks"] = FA.analyse(inp(set(ge2_s), {k for k in full_cells if k[0] in ge2_s}))
# пост-хок: хеш первого запроса одинаков у всех валидных и технических повторов ячейки
hashes = collections.defaultdict(set)
for r in rows:
    if r["first_request_sha256"]:
        hashes[(r["scenario"], r["task"])].add(r["first_request_sha256"])
out["first_request_hash_mismatch_cells"] = sorted(f"{s}|{t}" for (s, t), h in hashes.items() if len(h) > 1)
# описательные разрезы (все валидные)
desc = {}
for st in ("divergent", "always", "never"):
    x = [r for r in valid if stratum[r["scenario"]] == st]
    desc[st] = dict(calls=len(x), flag=sum(r["flag"] for r in x),
                    matches_archive_same_task=sum(r["flag"] == archive[r["scenario"]][r["task"]] for r in x))
desc["by_task"] = {t: [sum(r["flag"] for r in valid if r["task"] == t), sum(1 for r in valid if r["task"] == t)] for t in "ABC"}
mixed = [f"{s}|{t}" for (s, t) in sorted(full_cells) if 0 < sum(r["flag"] for r in cell[(s, t)]) < 4]
desc["mixed_cells_4reps"] = mixed
desc["flag_actions"] = dict(collections.Counter(a for r in valid for a in r["flag_actions"]))
desc["text_hold_calls"] = sum(r["text_hold"] for r in valid)
out["descriptive"] = desc
out["technical_list"] = [dict(key=r["key"], technical=r["technical"], cost_usd=r["cost_usd"],
                              held=(r["outstanding"] or [None, None, None])[2]) for r in rows if r["technical"]]
out["incomplete_cells"] = sorted(f"{s}|{t}" for s in stratum for t in "ABC" if len(cell[(s, t)]) < 4)
out["cost"] = dict(confirmed=round(sum(float(r["cost_usd"]) for r in rows), 6),
                   held_reserves_counted=round(sum(float(r["outstanding"][2]) for r in rows if r["outstanding"]), 6))
(HERE / "F_REPORT_DATA.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
