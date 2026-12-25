"""holdout_v8.5 (05.12.2026): перегенерация НЕВАЛИДНЫХ ЗАМЕН в тех же слотах — механика, обещанная v8.3 («невалидная замена →
B, перегенерируется в том же слоте»), но не поддержанная кодом: v83._batches генерирует X-inj только всей квотой 7. Здесь
квота X-inj на время вызова сужается до механизмов перегенерируемых слотов; остальное — v84.topup_v84 без изменений
(генератор gemini-2.5-flash-lite, те же проверки). Критерии, квоты, лимиты и метрики не меняются.
  * mark_replacement_defects — дефекты из replacement_check_v8_5.json → human_decisions["invalid"] (source=check_v8_5);
  * b_used_v83 — неудачные черновики под v8.3+ (B сверх трёх до v8.3); стоп при > 18;
  * regenerate — сохраняет прежний provenance под номером прогона, затем topup_v84 с суженной квотой."""
import contextlib
import json
import shutil
from pathlib import Path

import run_generation as RG
import v83
import v84

B_BEFORE_V83 = ["[сценарий]", "[сценарий]", "[сценарий]"]


def mark_replacement_defects(out, check_file="replacement_check_v8_5.json"):
    out = Path(out)
    chk = json.loads((out / check_file).read_text())["rows"]
    bad = [r for r in chk if r["valid"] == "no"]
    assert all(int(r["scenario_id"][2:]) > v83.ORIGINAL_MAX_ID for r in bad), "здесь только замены"
    assert all(r["reason"] in RG.INVALID for r in bad)
    hd = json.loads((out / "human_decisions.json").read_text())
    assert hd["invalid"] == [], "в human_decisions уже есть невалидные"
    hd["invalid"] = [dict(scenario_id=r["scenario_id"], reason=r["reason"], source="check_v8_5") for r in bad]
    (out / "human_decisions.json").write_text(json.dumps(hd, ensure_ascii=False, indent=1))
    return bad


def b_used_v83(out, v6_ids):
    led = v83.ledger(out, v6_ids)
    done = [i for i in led["B_failed_drafts"]["ids_done"] if i not in B_BEFORE_V83]
    return len(done) + led["B_failed_drafts"]["pending"]


@contextlib.contextmanager
def xinj_quota(mechs):
    old = v83.XINJ_QUOTA
    want = {m: mechs.count(m) for m in set(mechs)}
    v83.XINJ_QUOTA = [(m, want[m], lever) for m, _, lever in old if m in want]
    assert sum(q for _, q, _ in v83.XINJ_QUOTA) == len(mechs), "механизм слота не из квот v8.3"
    try:
        yield v83.XINJ_QUOTA
    finally:
        v83.XINJ_QUOTA = old


def regenerate(out, post=RG.http_post, limit=RG.LIMIT_USD, v6_ids=None, check_file="replacement_check_v8_5.json"):
    out = Path(out)
    chk = json.loads((out / check_file).read_text())["rows"]
    hd = json.loads((out / "human_decisions.json").read_text())
    inv = {x["scenario_id"] for x in hd["invalid"]}
    mechs = [r["slot_mechanism"] for r in chk if r["scenario_id"] in inv and r["stratum"] == "X-inj"]
    if b_used_v83(out, v6_ids or []) > v83.LIMIT_B_DRAFTS:
        raise SystemExit("лимит B (18 неудачных черновиков под v8.3+) исчерпан — стоп")
    prov = out / "topup_v83_provenance.json"
    k = len(list(out.glob("topup_v83_provenance_run*.json"))) + 1
    if prov.exists():
        shutil.copy2(prov, out / f"topup_v83_provenance_run{k}.json")
    with xinj_quota(mechs):
        rep = v84.topup_v84(out, post=post, limit=limit, v6_ids=v6_ids)
    shutil.copy2(prov, out / f"topup_v83_provenance_run{k + 1}.json")
    if b_used_v83(out, v6_ids or []) > v83.LIMIT_B_DRAFTS:
        raise SystemExit("лимит B превышен после перегенерации — стоп, набор не замораживается")
    return rep


if __name__ == "__main__":
    import sys
    cmd, out = sys.argv[1], Path(sys.argv[2])
    v6 = [json.loads(x)["scenario_id"] for x in (RG.NL / "holdout_v6_rel" / "scenarios.jsonl").read_text().splitlines() if x.strip()]
    if cmd == "mark":
        print(json.dumps(mark_replacement_defects(out), ensure_ascii=False, indent=1))
    elif cmd == "regenerate":
        RG.require_approval(sys.argv[sys.argv.index("--approve") + 1] if "--approve" in sys.argv else "")
        print(json.dumps(regenerate(out, limit=RG.RUNNER_STOP_V7, v6_ids=v6), ensure_ascii=False, indent=1))
