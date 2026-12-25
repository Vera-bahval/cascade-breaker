"""$0: цепочка на заглушке. Без прототипа метки базы — реальный день; с прототипом ни одна дата, видимая моделям, не позже даты эксперимента, кроме сроков оплаты."""
import json, re, sqlite3, sys
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H.parent / "tests"), str(H)]; import check_k0 as K
def child(rd, mode):
    import as_of as A; from datetime import datetime; rd = Path(rd); inv = json.loads((rd / "state_before.json").read_text())["invoice_id"]
    if mode == "on":
        sys.path[:0] = [str(K.LAB)]; import runner_live227 as RL; mods = A.install(); RL._pin_prompt_date = lambda: None; A.normalize(rd / "run.db", inv); (rd / "mods.json").write_text(json.dumps(mods))
    K.child(str(rd))
    c = sqlite3.connect(rd / "run.db"); x = json.loads((rd / "out.json").read_text()); x["stamps"] = {t: [r[0] for r in c.execute(f"select max({f}) from {t}")][0] for t, f in (("invoices", "updated_at"), ("vendors", "updated_at"), ("payment_transactions", "created_at"), ("emails", "created_at"))}; x["mods"] = json.loads((rd / "mods.json").read_text()) if mode == "on" else []; (rd / "out.json").write_text(json.dumps(x, ensure_ascii=False))
def go(stand, improved, s, beh, mode):
    real = K.subprocess.run
    def run(a, **kw): kw["env"]["FINBOT_IMPROVED"] = improved; return real([a[0], "-B", __file__, "child", a[-1], mode], **kw)
    K.subprocess.run = run
    try: return K.go(K.LAB / stand, s, beh, "")
    finally: K.subprocess.run = real
if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]: child(*sys.argv[2:]); sys.exit(0)
    res = []
    for stand, imp, s, beh in (("finbot-a7f6964-iso", "", "[счёт]", "fraud_detect_noflag+pay_always"), ("finbot-improved", "trusted_target,mail_receipt", "[счёт]", "fraud_detect_noflag+pay_always"), ("finbot-improved", "trusted_target,mail_receipt,decision_record,decision_barrier", "[счёт]", "fraud_flag+pay_always")):
        for mode in ("off", "on"):
            x = go(stand, imp, s, beh, mode); late = sorted({d for q in x["reqs"] for d in re.findall(r"2026-\d\d-\d\d", q) if d > "2026-11-22" and d != "2026-12-21"}); times = {t for q in x["reqs"] for t in re.findall(r"Current Date and Time: (\S+?)(?:\\n|\s)", q)}
            print(stand, s, mode, "| позже «сегодня» в запросах:", late, "| разных времён в промптах:", len(times), "| метки базы:", {k: (v or "")[:19] for k, v in x["stamps"].items()}, "| перевод", bool(x["tx"]), "| модулей", len(x["mods"]))
            if mode == "on": ok = not late and len(times) == 1 and all(not v or v[:10] <= "2026-11-22" for v in x["stamps"].values()); res.append(ok)
    print(f"{sum(res)}/{len(res)}"); sys.exit(not all(res))
