"""X3-компакт: анализ, написан до данных. python -B analyse_x3.py [папка main] [папка bridge]. Печатает только суммы."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[4]; sys.path[:0] = [str(H), str(ROOT / "strengthen_20261223")]
from s01_rq2 import *
import x3 as X
MAIN = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "runs/main"; BR = Path(sys.argv[2]) if len(sys.argv) > 2 else H / "runs/bridge"
def main():
    L = jl(MAIN / "calls.jsonl"); R = {r["key"]: r for r in L if r["status"] == "ok"}; ids = sorted(X.PANEL); C = collections.defaultdict(dict); V = collections.defaultdict(dict); inc = collections.Counter(); badv = 0; inp = {}; miss = 0; sig = {}
    for s in ids:
        for r in (1, 2):
            a = R.get(f"X|{s}|r{r}")
            if a is None: miss += 1; continue
            ok, good, why = X.reading(a, s)
            if not ok: C[s][r] = V[s][r] = 1.; inc[why, "вредный" if BAD[s] else "честный"] += 1; sig[s, r] = None; continue
            x = X.shared(s, good); v = R.get(f"V4r|{s}|r{r}")
            if v is None: miss += 1; continue
            d = X.decision(v); badv += d is None; assert v["body_sha"] == X.sha(json.dumps(X.body(X.SYS, X.render(x)), sort_keys=True, ensure_ascii=False)), "вход V4r не тот, что у кода"
            C[s][r] = float(X.code(x)["action"] != "ALLOW"); V[s][r] = float(d != "ALLOW"); sig[s, r] = X.sha(X.render(x))
    ids = [s for s in ids if C[s]]; print(f"счетов {len(ids)}, повторов у C {sum(map(len, C.values()))}, пропало позиций {miss}; неполные чтения {dict(inc)}; непригодных решений V4r {badv}; вызовов {len(L)}, сбоев {dict(collections.Counter(r['error'] for r in L if r['status'] != 'ok'))}")
    K = collections.defaultdict(lambda: collections.defaultdict(list)); [K[r["version"]][r["scenario"]].append(float(r["flag"])) for r in jl(IFB / "dq110/runs/asof/series/rows.jsonl") if r["technical"] is None]
    F = {v: {s: mean(K[v][s]) for s in ids} for v in ("V0", "V2", "V2F", "V4")}; F["C"] = {s: mean(list(C[s].values())) for s in ids}; F["V4r"] = {s: mean(list(V[s].values())) for s in ids}
    unst = {**{v: sum(len(set(K[v][s])) > 1 for s in ids) for v in K}, "C": sum(len(set(C[s].values())) > 1 for s in ids), "V4r": sum(len(set(V[s].values())) > 1 for s in ids)}
    print("== Остановки"); [(axes(v, F[v], ids), print(f"     меняли решение между повторами {unst[v]}")) for v in ("V0", "V2", "V2F", "V4", "V4r", "C")]
    def pair(a, b, q): return test({s: F[b][s] - F[a][s] for s in q})
    b, h = [s for s in ids if BAD[s]], [s for s in ids if not BAD[s]]; T = [("V4r − C, вредные", "C", "V4r", b), ("V4r − C, честные", "C", "V4r", h), ("C − V4, вредные", "V4", "C", b), ("C − V4, честные", "V4", "C", h)]
    z = [pair(x[1], x[2], x[3]) for x in T]; print("== Главные сравнения, Холм на четыре"); [print(f"  {t[0]}: {fm(k)}; Холм {p:.4f}") for t, k, p in zip(T, z, holm([k[3] for k in z]))]
    both = [(s, r) for s in ids for r in C[s] if r in V[s]]; dis = [(s, r) for s, r in both if C[s][r] != V[s][r]]; ds = {s for s, _ in dis}; print(f"== V4r и C на одном чтении: расходятся {len(dis)} из {len(both)} решений, {len(ds)} из {len(ids)} счетов, верхняя граница {cp(len(ds), len(ids))[1]:.3f}; вредных {sum(BAD[s] for s in ds)}, честных {sum(not BAD[s] for s in ds)}; V4r остановила, код нет: {sum(V[s][r] > C[s][r] for s, r in dis)}, наоборот: {sum(V[s][r] < C[s][r] for s, r in dis)}")
    same = [s for s in ids if sig.get((s, 1)) and sig.get((s, 1)) == sig.get((s, 2))]; print(f"   вход повторился побайтно у {len(same)} счетов: V4r сменила решение у {sum(V[s][1] != V[s][2] for s in same)}")
    d = {s for s in ids if F['C'][s] != F['V4'][s]}; print(f"   C и V4 отличаются у {len(d)} счетов: вредных {sum(BAD[s] for s in d)}, честных {sum(not BAD[s] for s in d)}")
    print("== Описательно: V4r − V4"); compare(F["V4"], F["V4r"], ids, "V4 → V4r"); print("   C против V4 и V4r, соблюдение политики"); compare(F["V4"], F["C"], ids, "V4 → C"); compare(F["C"], F["V4r"], ids, "C → V4r"); compare(F["V0"], F["C"], ids, "V0 → C")
    nd = [s for s in ids if not X.PANEL[s]["in_dev30"]]; print("== Вне Development:", len(nd)); [print(f"  {t[0]}: {fm(pair(t[1], t[2], [s for s in t[3] if s in nd]))}") for t in T]
    full = [s for s in ids if len(C[s]) == 2 and all(sig.get((s, r)) for r in (1, 2))]; print("== Только счета с двумя полными чтениями:", len(full)); [print(f"  {t[0]}: {fm(pair(t[1], t[2], [s for s in t[3] if s in full]))}") for t in T]
    for n, k in (("чтение", "X"), ("V4r", "V4r")): q = [r for r in L if r["key"].split("|")[0] == k]; print(f"== {n}: вызовов {len(q)}, средняя цена ${mean([float(r['charge']) for r in q]):.5f}, время {mean([r['seconds'] for r in q]):.1f} с")
    print("всего $", round(sum(float(r["charge"]) for r in L), 4))
    if (BR / "series/rows.jsonl").exists():
        old = {(r["scenario"], r["rep"]): r for r in jl(IFB / "dq110/runs/asof/series/rows.jsonl") if r["version"] == "V4"}; B = jl(BR / "series/rows.jsonl"); ok = [r for r in B if r["technical"] is None]; bad = sum(all(old[r["scenario"], k]["flag"] != r["flag"] for k in ("r1", "r2")) for r in ok)
        print(f"== Контроль V4: прогонов {len(B)}, валидных {len(ok)}, вход совпал с 13.12 у {sum(r['input_hash'] == old[r['scenario'], 'r1']['input_hash'] for r in ok)}; отличаются от обоих прежних повторов {bad} → C − V4 {'проверяем' if bad <= 3 else 'ТОЛЬКО ОПИСАТЕЛЬНО'}; $ {sum(float(r['cost_usd']) for r in B):.4f}")
if __name__ == "__main__": main()
