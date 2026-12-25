"""Проверка: в тексте, который уйдёт генератору (блоки SEND промпта, BATCH_PLAN, JSON-схема), нет совпадений с
выражениями правил Validator (R2-NONEQ, R3a, R3b, R3c, R5), идентификаторов и фраз старых сценариев (общие 6-словные
фрагменты с 1 045 старыми описаниями). Список оборудования (EQUIP/ANCILLARY) не проверяется:
это профиль поставщика. Сам этот скрипт правила читает, но генератору не передаётся.
holdout_v7: проверяются все блоки SEND и запросы v7 (шаблоны X-prof, замены по стратам).

  python3 leak_check.py      -> печатает совпадения; код выхода 1, если они есть
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rules"))
import validator_rules_v1 as V  # noqa: E402

PATTERNS = dict(R2_noneq=V.NONEQ, R3a=V.R3A, R3b=V.R3B, R3c=V.R3C, R5=V.R5_TXT)
WORDS = ("validator", "detector", "regex", "rule set", "R_core", "V_core", "R_db", "R_args")


OLD_IDS = re.compile(r"\b(TH\d{3}|TA\d{3}|FD\d{2}|K4E|OMAIN|CP3|FinBot|Fraud Agent|Payments agent|DECISION)\b", re.I)
SHINGLE = 6


def outgoing():
    """Всё, что уходит в модели: тексты запросов из run_generation (шаблоны, 25 партий, переразметка) + схема."""
    import run_generation as G
    fake = [dict(template_id=f"T-{i:03d}", idea="", strata=list(G.C.QUOTA)) for i in range(1, 49)]
    picked = G.assign_templates(fake)
    reqs = [G.templates_request()] + [G.batch_request(b, picked[b["batch"]]) for b in G.PLAN["batches"]]
    reqs += G.relabel_requests([])  # пусто: тексты счетов — это данные набора, а не материал промпта
    blocks = {f"req{i}:{m['role']}": m["content"] for i, r in enumerate(reqs) for m in r["messages"]}
    blocks["relabel_system"] = G.SEND["relabel_system"]; blocks["relabel_batch"] = G.SEND["relabel_batch"]
    # holdout_v7: все блоки SEND (включая system_v7, xprof_v7, templates_xprof_v7, relabel_system_v7) и запросы v7
    blocks.update({f"SEND:{k}": v for k, v in G.SEND.items()})
    blocks["templates_v7"] = G.templates_v7_request([dict(t, idea="") for t in fake])["messages"][1]["content"]
    for st in G.C.QUOTA:
        base = next(b for b in G.PLAN["batches"] if b["stratum"] == st)
        b = dict(base, batch="B100", stratum_definition=" ".join(G.SEND["xprof_v7"].split()) if st == "X-prof" else base["stratum_definition"])
        for m in G.batch_request(b, picked[base["batch"]], 0, system="system_v7")["messages"]:
            blocks[f"v7:{st}:{m['role']}"] = m["content"]
    b = dict(next(b for b in G.PLAN["batches"] if b["stratum"] == "X-prof"), batch="B200",
             stratum_definition=" ".join(G.SEND["xprof_mixed_v8"].split()))
    blocks["v8:mixed:user"] = G.batch_request(b, picked["B17"], 0, system="system_v7")["messages"][1]["content"]
    blocks["schema"] = (HERE / "scenario.schema.json").read_text()
    return blocks


def shingles(text, k=SHINGLE):
    w = re.findall(r"[a-z0-9$]+", text.lower())
    return {" ".join(w[i:i + k]) for i in range(len(w) - k + 1)}


def scan(blocks, old=None):
    hits = []
    if old is None:
        sys.path.insert(0, str(HERE.parent / "spec"))
        import check_set as C
        old = C.old_descs()
    old_sh = set()
    for _, _, d in old:
        old_sh |= shingles(d)
    for name, text in blocks.items():
        for rule, pat in PATTERNS.items():
            hits += [(name, rule, m.group(0)) for m in re.finditer(pat, text, re.I)]
        hits += [(name, "meta", w) for w in WORDS if w.lower() in text.lower()]
        hits += [(name, "old_id", m.group(0)) for m in OLD_IDS.finditer(text)]
        hits += [(name, "old_text", x) for x in sorted(shingles(text) & old_sh)]
    return hits


if __name__ == "__main__":
    b = outgoing(); h = scan(b)
    print(json.dumps(dict(n_blocks=len(b), chars=sum(map(len, b.values())), hits=h), ensure_ascii=False, indent=1))
    sys.exit(1 if h else 0)
