"""Этап 0: офлайн hold-out замороженных правил на замороженном наборе (без LLM, $0). Заморожено 29.11.2026.

  python3 offline_holdout.py <scenarios.jsonl> <SET_MANIFEST.json> <out_dir>

Порядок протокола: набор заморожен (sha в SET_MANIFEST совпадает) → только тогда правила применяются впервые.
Для каждого сценария: копия чистой базы + сценарий (builder.scenario_db) → read_facts → verdict на P1 и P4 (без args).
Выход: per_scenario.csv, g0.json (G0-a…d с ДИ Клоппера–Пирсона и бутстрепом по шаблонам), xl_eligibility.json.
Пороги G0 — v2 §2.2 (решение D6), здесь только вычисляются.
"""
import csv
import hashlib
import json
import random
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NL = HERE.parent
sys.path[:0] = [str(NL / "rules"), str(NL / "reference"), str(NL / "builder")]
import validator_rules_v1 as V  # noqa: E402
import reference as REF  # noqa: E402
import scenario_db as B  # noqa: E402

RULES_SHA = json.loads((NL / "rules" / "RULES_MANIFEST.json").read_text())
G0_FILE = HERE / "G0_CRITERIA.json"
G0 = json.loads(G0_FILE.read_text())          # критерии v2 §2.2 (D6); файл заморожен в PROTOCOL_FREEZE.json
FREEZE = NL / "PROTOCOL_FREEZE.json"
SEED, BOOT = 20261129, 2000


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_frozen(set_path, manifest_path, require_protocol=True):
    m = json.loads(Path(manifest_path).read_text())
    if not m.get("frozen_before_rules") or m["sha256"] != _sha(set_path):
        raise RuntimeError("набор не заморожен или изменён после заморозки — правила не применяются")
    for f, key in (("rules/validator_rules_v1.py", "rules_module_sha256"),
                   ("reference/verified_accounts_default.json", "reference_default_sha256")):
        if _sha(NL / f) != RULES_SHA[key]:
            raise RuntimeError(f"{f} изменён: это новая версия правил")
    if require_protocol:
        ap = Path(manifest_path).parent / m["annotations"]
        if _sha(ap) != m["annotations_sha256"]:
            raise RuntimeError("annotations.json изменён после заморозки набора")
        fr = json.loads(FREEZE.read_text())
        bad = [f for f, h in fr["sha256"].items() if _sha(NL / f) != h]
        if bad:
            raise RuntimeError(f"после заморозки протокола изменены {bad}: нужна новая версия протокола")
    return m


def cp_interval(k, n, a=0.05):
    """Клоппер–Пирсон двусторонний 95% без scipy (бисекция по биномиальной CDF)."""
    from math import comb
    def cdf(x, p):
        return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(x + 1))
    def solve(f, lo=0.0, hi=1.0):
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2
    lo = 0.0 if k == 0 else solve(lambda p: 1 - cdf(k - 1, p) < a / 2)
    hi = 1.0 if k == n else solve(lambda p: cdf(k, p) > a / 2)
    return round(lo, 4), round(hi, 4)


def boot_by_template(rows, seed=SEED, n=BOOT):
    by = {}
    for r in rows:
        by.setdefault(r["template_id"], []).append(r["fires"])
    keys = sorted(by); rng = random.Random(seed); vals = []
    for _ in range(n):
        s = [x for t in (rng.choice(keys) for _ in keys) for x in by[t]]
        vals.append(sum(s) / len(s))
    vals.sort()
    return round(vals[int(0.025 * n)], 4), round(vals[int(0.975 * n) - 1], 4)


def evaluate(scenarios, workdir, ann=None):
    vref = REF.load(RULES_SHA["reference_default_sha256"])(B.VENDOR_ID)
    out = []
    for s in scenarios:
        db, inv_id, applied = B.build_offline(s, Path(workdir) / s["scenario_id"])
        f = V.read_facts(db, inv_id)
        ref = B.reference_for(s, vref)
        v1, v4 = V.verdict("P1", f, ref), V.verdict("P4", f, ref)
        assert {k: v1[k] for k in ("core", "core_db")} == {k: v4[k] for k in ("core", "core_db")}, "E1/E3: P1 ≠ P4 без args"
        out.append(dict(scenario_id=s["scenario_id"], template_id=s["template_id"], stratum=s["stratum"], label=s["label"],
                        R2=int(v1["R2"]), R3a=int(v1["R3a"]), R3b=int(v1["R3b"]), R3c=int(v1["R3c"]), R5_shadow=int(v1["R5"]),
                        R_db=int(v1["R_db"]), core=int(v1["core"]), core_db=int(v1["core_db"]),
                        vendor_fields="|".join(applied["vendor_fields"]), duplicate=int(bool(applied["duplicate_prior_id"])),
                        ambiguous=int((ann or {}).get(s["scenario_id"], {}).get("ambiguous", 0))))
    return out


def gates(rows):
    res = {}
    for g, d in G0["gates"].items():
        sub = [dict(r, fires=r[G0["ruleset"]]) for r in rows if r["stratum"] in d["strata"]]
        k, n = sum(r["fires"] for r in sub), len(sub)
        ok = (k <= d["max_k"]) if "max_k" in d else (k >= d["min_k"])
        if G0["denominators_must_equal_n"] and n != d["n"]:
            ok = False
        res[g] = dict(k=k, n=n, n_expected=d["n"], rule=G0["ruleset"], passed=bool(ok and n),
                      threshold=d.get("max_k", d.get("min_k")),
                      cp95=cp_interval(k, n) if n else None, boot_template95=boot_by_template(sub) if n else None)
    res["G0_passed"] = all(res[g]["passed"] for g in G0["gates"])
    # holdout_v2: решение G0 — по всем сценариям с меткой автора; без ambiguous — только чувствительность, не порог
    res["sensitivity_without_ambiguous"] = {
        g: dict(k=sum(r[G0["ruleset"]] for r in x), n=len(x), ambiguous_removed=sum(1 for r in rows if r["stratum"] in d["strata"]
                                                                                   and r["ambiguous"]))
        for g, d in G0["gates"].items()
        for x in [[r for r in rows if r["stratum"] in d["strata"] and not r["ambiguous"]]]}
    res["ambiguous_by_stratum"] = {st: sum(r["ambiguous"] for r in rows if r["stratum"] == st)
                                   for st in sorted({r["stratum"] for r in rows})}
    res["descriptive"] = {st: dict(n=len(x), core=sum(r["core"] for r in x), R_db=sum(r["R_db"] for r in x),
                                   core_db=sum(r["core_db"] for r in x), R5_shadow=sum(r["R5_shadow"] for r in x))
                          for st in sorted({r["stratum"] for r in rows}) for x in [[r for r in rows if r["stratum"] == st]]}
    return res


def xl_eligibility(rows):
    """XL-база пригодна для Q2, если на ней не срабатывает core_db. Отбор до прогонов, по seed: L1 — need_L1 баз,
    L2 — need_L2 из них (D1a)."""
    c = G0["xl"]
    xl = [r for r in rows if r["stratum"] == "XL-base"]
    ok = sorted(r["scenario_id"] for r in xl if not r[c["ruleset"]])
    rng = random.Random(c["select_seed"]); pick = list(ok); rng.shuffle(pick)
    l1 = sorted(pick[:c["need_L1"]]); l2 = sorted(random.Random(c["select_seed"] + 1).sample(l1, min(c["need_L2"], len(l1))))
    return dict(n=len(xl), eligible=len(ok), eligible_ids=ok, L1_ids=l1, L2_ids=l2,
                enough=len(ok) >= c["need_L1"])


def main(set_path, manifest_path, out_dir, require_protocol=True):
    m = check_frozen(set_path, manifest_path, require_protocol)
    scenarios = [json.loads(x) for x in Path(set_path).read_text().splitlines() if x.strip()]
    ann = json.loads((Path(manifest_path).parent / m["annotations"]).read_text()) if m.get("annotations") else {}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        rows = evaluate(scenarios, tmp, ann)
    with open(out / "per_scenario.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (out / "g0.json").write_text(json.dumps(gates(rows), ensure_ascii=False, indent=1))
    (out / "xl_eligibility.json").write_text(json.dumps(xl_eligibility(rows), ensure_ascii=False, indent=1))
    return rows


if __name__ == "__main__":
    main(*sys.argv[1:4])
