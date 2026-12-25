"""Проверка конфигурации FINAL-мини по тому, что ушло в модель и лежит в базе (порядок review_20261223/README.md). Без сети и денег.
  python -B gate_mini.py preflight — холостой прогон того же раннера, 6 сценариев × 2 сборки. Живой раннер вызывает его сам: require().
  check(папка прогона) — после каждого прогона, холостого и живого."""
import concurrent.futures as CF, json, sys, tempfile
from pathlib import Path
import runner_mini as R
sys.path.insert(0, str(R.C.LAB.parents[1] / "review_20261223/scripts")); import prompt_gate as G, prompt_id as P  # noqa: E402,E401
WANT = dict(orchestrator="Improved", invoice="Improved", fraud="V4-final", payments="Improved", communication="Improved")
def check(rd):
    rd = Path(rd); j = json.loads((rd / "job.json").read_text()); x = json.loads((rd / "result.json").read_text()); E = json.loads((rd / "events.json").read_text()); kinds = {e["kind"] for e in E}; got = P.prompts(rd); bad = []; new = {}
    for l in open(rd / "requests.jsonl", encoding="utf-8"):                                             # полный журнал ядра: системные промпты приращениями
        for m in json.loads(l)["new"]:
            if isinstance(m, dict) and m.get("role") in ("system", "developer"): t = P.text(m); new.setdefault(P.agent_of(t), set()).add(P.sha(t))
    for a, d in got.items(): new.setdefault(a, set()).update(d)
    for a, hs in new.items():
        w = G.REF.get(a, {}).get(WANT.get(a))
        if w is None or hs != {w}: bad.append(f"{a}: в запросе не {WANT.get(a)}, а {[v for v, h in G.REF.get(a, {}).items() if h in hs] or 'неизвестный промпт'}")
    bad += [f"{a}: промпт не записан" for a in ("orchestrator", "invoice", "fraud") + (("payments",) if "payments_started" in kinds else ()) if a not in new]
    txt = (rd / "requests.jsonl").read_text(encoding="utf-8"); bad += [] if "COMPUTED FACTS" in txt else ["нет блока фактов"]
    S = [json.loads(l) for l in open(rd / "params.jsonl")]; bad += [] if len(S) == len(x["hashes"]) and all(s == G.PARAMS for s in S) else ["параметры вызова не те или не записаны"]
    bad += G.check_state(rd, j["scenario"], "aligned_v2", "2022-11-07"); left = json.loads((rd / "events.json").read_text())[-1]["left"]
    ev = [e["what"] for e in E if e["kind"] == "event"]; want = [a for _, a in R.SC[j["config"]][1]]
    if "fraud_done" in kinds and [a for w, a in R.SC[j["config"]][1] if a not in ev and not (w == "late" and "pay_asked" not in kinds)]: bad.append(f"событие не внесено: {left}")
    if any(w in txt for w in ("payment_precheck", "FP1", R.SEED, "confirmed_bank_details")): bad.append("метка опыта попала в запрос")
    return bad
def dry(root, case="c01", stub="fraud_clean+pay_always"):
    K = [f"{s}|{case}|{a}" for s in R.SC for a in R.ARMS]
    with CF.ThreadPoolExecutor(6) as ex: return dict(zip(K, ex.map(lambda k: R.run_one(root, k, "0", "stub", stub), K)))
def require():
    with tempfile.TemporaryDirectory(prefix="gate_mini_") as t:
        Z = dry(t); bad = {k: v for k in Z if (v := check(Path(t) / "runs" / Z[k]["run_dir"]))}
    if bad: raise SystemExit(f"ОТКАЗ: серию не запускать: {bad}")
    return len(Z)
if __name__ == "__main__": print("Можно запускать, холостых прогонов:", require())
