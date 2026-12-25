"""Часть 1 с единой датой, написан до запуска. python3 analyse_asof.py <root> → analysis_asof.json
Сравнения — функции analyse_part1 без правок. Прежние повторы в них не входят; они нужны только для разведочной оценки влияния часов."""
import json, sys
from pathlib import Path
import analyse as Z, analyse_part1 as B
H = Path(__file__).resolve().parent
def load(root, fail=False):
    real = Path.read_text; B.json.loads  # reuse_by_hash не используется: подставляется пустой список
    B.Path.read_text = lambda self, *a, **k: '{"use": {}}' if self.name == "reuse_by_hash.json" else real(self, *a, **k)
    try: return B.load(root, fail)
    finally: B.Path.read_text = real
def old_clock():
    use = json.loads((H / "reuse_by_hash.json").read_text())["use"]; K = {v: {s: [x["flag"] for x in q] for s, q in use.get(v, {}).items()} for v in B.NM}
    for r in Z.J(H / "runs/part1/series/rows.jsonl"):
        if r["technical"] is None: K[r["version"]].setdefault(r["scenario"], []).append(r["flag"])
    return K
if __name__ == "__main__":
    root = Path(sys.argv[1]); K, info = load(root); o = dict(info=info, **B.analyse(K), fail_as_no_flag=B.analyse(load(root, True)[0])); old = old_clock(); o["clock"] = {}
    for v in B.NM:
        for g, ss in (("вредные", Z.HARM), ("честные", Z.HON)): q = [s for s in ss if old[v].get(s) and K[v].get(s)]; o["clock"][f"{B.NM[v]}, {g}"] = dict(Z.pair(old[v], K[v], q), old=round(Z.m(Z.rate(old[v], s) for s in q), 4), new=round(Z.m(Z.rate(K[v], s) for s in q), 4)) if q else None
    allp = [(s, v) for v in B.NM for s in Z.P if old[v].get(s) and K[v].get(s)]; per = {}
    for s, v in allp: per.setdefault(s, []).append(Z.rate(K[v], s) - Z.rate(old[v], s))
    x = [Z.m(q) for q in per.values()]; o["clock"]["все версии, по счетам"] = dict(n=len(x), diff=round(Z.m(x), 4), ci95=Z.ci(x), p=round(Z.perm(x), 5)); (root / "analysis_asof.json").write_text(json.dumps(o, ensure_ascii=False, indent=1)); print("ok", o["info"]["rows"])
