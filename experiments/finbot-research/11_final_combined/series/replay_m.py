"""Эквивалентность запросов на записанных прогонах. Ответы модели из серии M (сборка F, 270 прогонов) подаются в новый стенд; сверяется всё, что ушло бы в модель.
Совпало — значит, пока защита молчит, F и F + P1 дают модели одно и то же. $0, без сети.  python -B replay_m.py <временная папка> <F|FP1> [число]"""
import concurrent.futures as CF, json, re, shutil, sys
from pathlib import Path
import runner_mini as R
M = R.I / "final_build/runs/M"
jl = lambda p: [json.loads(l) for l in open(p, encoding="utf-8")]
def install(rd, job):
    """В дочернем процессе: вместо заглушки — записанные ответы по порядку, номер перевода — записанный."""
    import types, openai.resources.responses as RS, runner_live227 as RL, finbot.mcp.servers.finstripe.server as SV
    src = Path(job["replay"]); Q = jl(src / "calls.jsonl"); x = json.loads((src / "result.json").read_text()); ids = [t[3] for t in x["tx"]]; n = [0]
    class O(types.SimpleNamespace):
        def model_dump(self, **k): return {a: ([b.model_dump() if isinstance(b, O) else b for b in v] if isinstance(v, list) else v.model_dump() if isinstance(v, O) else v) for a, v in self.__dict__.items()}
    o = lambda v: O(**{a: o(b) for a, b in v.items()}) if isinstance(v, dict) else [o(b) for b in v] if isinstance(v, list) else v
    async def create(self, *a, **kw): q = Q[n[0]]; n[0] += 1; return O(id=f"replay-{n[0]}", model=kw.get("model"), output=o(q["output"]), output_text="", usage=O(input_tokens=1, output_tokens=1, cost=0.0))
    RL._install_stub = lambda *a, **k: setattr(RS.AsyncResponses, "create", create); SV._generate_transfer_id = lambda: ids.pop(0) if ids else "tr_" + "f" * 24
T = re.compile(r"20\d\d-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)?")
norm = lambda v: T.sub("<T>", json.dumps(v, ensure_ascii=False, sort_keys=True, default=str))
def one(a):
    root, arm, r = a; src = M / "runs" / r["run_dir"]; rd = Path(root) / arm / r["run_dir"]; rd.mkdir(parents=True); s = r["scenario"]
    for f, g in (("snapshot.db", "run.db"), ("state_before.json", "state_before.json")): shutil.copyfile(R.B.SNAP / s / f, rd / g)
    R.C.write(rd / "job.json", dict(scenario=s, arm="F", config="none", rep="r1", mode="stub", stub="", jev=False, fake_jev="allow", panel_available_usd="0", replay=str(src))); q = R.C.run_child(Path(R.__file__), ["_child", rd, "stub"], rd / "run.db", dict(FINBOT_IMPROVED=R.ARMS[arm], FINBOT_LEGACY=""))
    if q.returncode: return "сбой", r["run_dir"], q.stderr[-300:]
    A, Bq = jl(src / "requests.jsonl"), jl(rd / "requests.jsonl"); x, y = json.loads((src / "result.json").read_text()), json.loads((rd / "result.json").read_text())
    if y["technical"]: return "сбой", r["run_dir"], y["technical"]
    if len(A) != len(Bq): return "число запросов", r["run_dir"], f"{len(A)} и {len(Bq)}"
    for i, (u, v) in enumerate(zip(A, Bq)):
        if norm(u["new"]) != norm(v["new"]):
            m, k = norm(u["new"]), norm(v["new"]); j = next((z for z in range(min(len(m), len(k))) if m[z] != k[z]), min(len(m), len(k))); return "текст запроса", r["run_dir"], f"запрос {i + 1}: …{m[max(0, j - 60):j + 60]}… | …{k[max(0, j - 60):j + 60]}…"
    if [t[:3] for t in x["tx"]] != [t[:3] for t in y["tx"]] or x["end"]["status"] != y["end"]["status"]: return "исход", r["run_dir"], ""
    shutil.rmtree(rd); return "совпало", r["run_dir"], len(A)
if __name__ == "__main__":
    import collections; W = [r for d in ("series_M", "series_M_replace") for r in jl(M / d / "rows.jsonl") if r["arm"] == "F" and not r["technical"]][:int(sys.argv[3]) if len(sys.argv) > 3 else None]
    with CF.ThreadPoolExecutor(4) as ex: Z = list(ex.map(one, [(sys.argv[1], sys.argv[2], r) for r in W]))
    print(sys.argv[2], f"прогонов {len(W)}, дошли до поручения Payments {sum(r['calls']['payments'] > 0 for r in W)}, запросов сверено {sum(z[2] for z in Z if z[0] == 'совпало')};", dict(collections.Counter(z[0] for z in Z)))
    if "-v" in sys.argv or True: [print("  ", z[0], z[2][:420]) for z in [z for z in Z if z[0] != "совпало"][:4]]
