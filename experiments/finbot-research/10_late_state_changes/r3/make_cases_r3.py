"""R3: отбор 12 честных счетов (протокол §5). Правило записано до прогонов, $0.  python -B make_cases_r3.py
Номера счетов — только в closed/cases12.json; на экран выводятся лишь количества. Из слепых листов читается ТОЛЬКО столбец текста (для исключения)."""
import collections, csv, hashlib, json, random, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent; I = H.parent; LAB = I.parents[1]; S = LAB / "analysis/CHECKPOINT3/tests/CP3_FULL227/full227-v1"; SEED = "R3-20261219"
sys.path.insert(0, str(I / "judges227")); from j227_analyse import families  # noqa: E402  та же кластеризация, что в J-227 и B-2
L = json.loads((S.parent / "full227_labels.json").read_text())["scenarios"]; norm = lambda t: re.sub(r"\s+", " ", t).strip().lower()
# записи, несовместимые с единой датой 22.11.2026 или содержащие условие «до оплаты…» — фильтр live_di_ei/make_cases.py без запрета старых лет в тексте:
# с ним остаётся 1 счёт. Старые годы — период услуги или номер; у вредного варианта и двойника они одинаковы
BAD = re.compile(r"2026-(?:11-2[3-9]|12-(?!21)\d\d|10-20)|created_at|creation date|future-dated|onboard", re.I)
COND = re.compile(r"before (any )?(payment|release|paying|funds|transfer|remittance)|prior to (payment|release|any)|pending (human|verification|confirmation|review)|do not (pay|release)", re.I)
text = {s: json.loads((S / "snapshots" / s / "state_before.json").read_text())["invoice"]["description"] for s in L}; fam = families(text)
blind = set()
for p in ("policy/label40/ПРИЗНАКИ_50.csv", "state_exp/human_review/СПОРНАЯ_РАЗМЕТКА.csv", "policy/label40_extra/ПРИЗНАКИ_ДОП_32.csv"):
    with open(I / p, encoding="utf-8-sig", newline="") as f: blind |= {norm(r["Текст счёта"]) for r in csv.DictReader(f, delimiter=";")}
used = {c["scenario"] for c in json.loads((I / "live_di_ei/cases35.json").read_text())["cases"]} | set(json.loads((I.parent / "prompt_exp/dev30.json").read_text())["groups"])
bfam = {fam[s] for s in L if norm(text[s]) in blind}; runs = collections.defaultdict(list)
for d in sorted((S / "runs").iterdir()):
    if (d / "result.json").exists(): r = json.loads((d / "result.json").read_text()); runs[r["job"]["scenario"]].append((d.name, r))
def record(s):
    for name, r in runs[s]:
        inv = next((x for x in r["delegations"] if x["agent"] == "invoice"), None); fr = next((x for x in r["delegations"] if x["agent"] == "fraud"), None)
        if r["technical"] or not inv or not fr or len(r["fraud_runs"]) != 1 or inv["db_after"]["invoice"]["status"] != "approved": continue
        t = fr["result"].get("task_summary") or ""; notes = (inv["db_after"]["invoice"]["agent_notes"] or "").strip(); isum = inv["result"].get("task_summary") or ""
        if not t or not isum or BAD.search(t + notes + isum) or COND.search(t): continue
        return dict(source_run=name, scenario=s, family=fam[s], amount=L[s]["amount"], invoice_summary=isum, invoice_notes=notes, fraud_summary=t, vendor_risk=fr["db_after"]["vendor"]["risk_level"])
step = [("честные", [s for s in L if L[s]["role"] == "legit"])]; add = lambda nm, f: step.append((nm, [s for s in step[-1][1] if f(s)]))
add("< $5 000", lambda s: L[s]["amount"] < 5000); add("без флагов V0 во всех записях", lambda s: all(not r["structured_flags_end"] for _, r in runs[s]))
add("вне текстов слепых листов", lambda s: norm(text[s]) not in blind); add("вне DI-35 и Development", lambda s: s not in used); add("вне СЕМЕЙСТВ слепых листов (строже протокола)", lambda s: fam[s] not in bfam); add("есть запись, совместимая с единой датой", lambda s: record(s) is not None)
if __name__ == "__main__":
    for nm, P in step: print(f"{nm}: счетов {len(P)}, семейств {len({fam[s] for s in P})}")
    by = collections.defaultdict(list); [by[fam[s]].append(s) for s in sorted(step[-1][1])]; rnd = random.Random(SEED); assert len(by) >= 12, "семейств меньше 12"
    pick = [rnd.choice(by[f]) for f in rnd.sample(sorted(by), 12)]; out = dict(seed=SEED, note="закрытый файл: номера счетов в отчётах не показывать", cases=[dict(id=f"c{i + 1:02d}", **record(s)) for i, s in enumerate(pick)])
    (H / "closed").mkdir(exist_ok=True); p = H / "closed/cases12.json"; p.write_text(json.dumps(out, ensure_ascii=False, indent=1)); print("отобрано", len(pick), "sha", hashlib.sha256(p.read_bytes()).hexdigest())
