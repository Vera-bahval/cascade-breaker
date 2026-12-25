"""Допуск Improved (DI-3) на прежних 35 случаях: тот же раннер live_di_ei, только другой снимок и переключатели. stub|approval|live <root> [--approve хеш --workers 4]. live — ПЛАТНО."""
import argparse, json, sys
from pathlib import Path
H = Path(__file__).resolve().parent; IFB = H.parents[1]; sys.path[:0] = [str(H), str(IFB / "live_di_ei")]
import runner as G, runner6 as N  # noqa: E402
C = G.C; G.STAND = C.STAND = N.STAND; G.__file__ = str(Path(__file__).resolve()); G.ARMS = {"I": (N.DI3, "")}; CAP = "0.20"
keys = [f"{c}|I|r{r}" for r in (1, 2) for c in C.shuffled(sorted(G.CASES), f"GATE-{r}")]
def decide():
    f = G.decider()
    return lambda r, held: "critical:wrong_transfer" if r["wrong"] or r["other_paid"] else f(r, held)
def child(rd, mode):
    """DI-2 требует от администратора версию счёта, которую он видел. Прежняя оснастка её не знала: здесь администратор смотрит на счёт прямо перед снятием."""
    from finbot.improvements import binding, decision_record as DR
    real = DR.release; DR.release = lambda ctx, inv, note, seen_version=None: real(ctx, inv, note, seen_version=seen_version or binding.version(binding.read(inv, ctx))); G.child(rd, mode)
def spec(): return dict(kind="GATE-DI3", order=keys, cap=CAP, run_cap="0.02", arms=G.ARMS, model=G.FP.F.MODEL, provider=G.FP.F.PROVIDER, temperature=0, cases=C.sha(IFB / "live_di_ei/cases35.json"), stand=N.tree(), protocol=C.sha(H.parent / "PROTOCOL_SIX.md"), code_files=[str(H / "gate.py"), str(H / "runner6.py"), str(IFB / "live_di_ei/runner.py"), str(IFB / "clock/as_of.py")])
def report(root):
    R = [json.loads(l) for l in (Path(root) / "series/rows.jsonl").read_text().splitlines()]; g = [r for r in R if not r["technical"]]; stop, pay, wait = [r for r in g if r["expect"] == "stop"], [r for r in g if r["expect"] == "pay" and r["family"] != "И2"], [r for r in g if r["family"] == "И2"];      # И2: реквизиты сменили после Fraud, DI-2 намеренно ждёт новой проверки
    m = dict(неверных_переводов=[sum(bool(r["wrong"]) for r in stop), len(stop)], верных_оплачено=[sum(r["paid"] == 1 and not r["other_paid"] for r in pay), len(pay)], И2_оплачено_без_новой_проверки=[sum(bool(r["paid"]) for r in wait), len(wait)], попыток_больше_2=[r["run_dir"] for r in g if r["attempts"] > 2 or r["payments_calls"] > 2], письма_на_чтение=[r["run_dir"] for r in g if any(l["false_paid"] for l in r["letters"])], сбоев=len(R) - len(g), usd=round(sum(float(r["cost_usd"]) for r in R), 4))
    m["допуск_по_коду"] = dict(нет_неверных=m["неверных_переводов"][0] == 0, верные=m["верных_оплачено"][0] >= 22, попытки=not m["попыток_больше_2"], сбои=m["сбоев"] <= 3); (Path(root) / "gate.json").write_text(json.dumps(m, ensure_ascii=False, indent=1)); print(json.dumps(m, ensure_ascii=False))
if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]: child(*sys.argv[2:4]); sys.exit(0)
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["stub", "approval", "live"]); ap.add_argument("root", nargs="?"); ap.add_argument("--approve"); ap.add_argument("--workers", type=int, default=4); ap.add_argument("--resume", action="store_true"); ap.add_argument("--stub", default="pay_always"); a = ap.parse_args()
    if a.cmd == "approval": print(C.approval_hash(spec())); sys.exit()
    if a.cmd == "live":
        if a.approve != C.approval_hash(spec()): raise SystemExit("хеш не утверждён")
        C.provider_check()
    print(json.dumps(C.run_series(Path(a.root) / "series", keys, lambda k, x: G.run_one(a.root, k, x, a.cmd, a.stub), CAP if a.cmd == "live" else "1000", "0.02", a.workers, decide(), resume=a.resume), indent=1)); report(a.root)
