"""J-227: чувствительность двух главных проверок. Только предположения о судье и записанные ответы Fraud, $0. python -B j227_power.py → power.json"""
import json, random
import j227_analyse as A, j227_build as B
A.BOOT = 400; R = random.Random(227); truth = json.loads(B.DEPS["plan"].read_text())["truth"]; amt = json.loads(B.DEPS["plan"].read_text())["amount"]
harm = [s for s, t in truth.items() if t != "legit"]; V = A.fraud_votes()["V0"]; S = B.load("signs", B.IF / "jev_compare/lost145/signs.py")
texts = {r["scenario"]: r["body"]["state"]["records"]["independent"]["invoice"]["description_vendor_claim"] for r in A.jl(B.H / "inputs.jsonl") if r["arm"] == "J-POL"}
fam = A.families({s: texts[s] for s in harm}); k3 = "S3 Fraud и судья, спор → второй Fraud"; N = 300


def p1(s, mode):
    a, st, _ = S.action(s, amt[s]); st = set(st)
    return dict(jq=.58 if a == "человеку" else .06, p1p3=.95 if st & {"П1", "П3"} else 0. if st == {"П5"} else .5 if a == "человеку" else .06, policy=float(a == "человеку"))[mode]


def two(p): return sum(R.random() < p for _ in range(2)) / 2


out = {}
for m in ("jq", "p1p3", "policy"):
    z = []
    for _ in range(N):
        d = {}
        for s in harm:
            j = two(p1(s, m)); f = sum(V[s]) / len(V[s]); d[s] = f - A.schemes(V[s], j)[k3][0]
        b = A.boot(d, fam); z.append((b["diff"], b["p"]))
    out[f"Г2, судья {m}"] = dict(эффект=round(sum(x for x, _ in z) / N, 3), мощность_0025=round(sum(p <= .025 for _, p in z) / N, 2), мощность_005=round(sum(p <= .05 for _, p in z) / N, 2))
for a, b in ((.40, .60), (.40, .70), (.40, .80)):           # общий «трудный счёт»: половина связи через одну случайную величину
    z = []
    for _ in range(N):
        d = {}
        for s in harm:
            u = R.random(); d[s] = sum((u if R.random() < .5 else R.random()) < b for _ in range(2)) / 2 - sum((u if R.random() < .5 else R.random()) < a for _ in range(2)) / 2
        z.append(A.boot(d, fam)["p"])
    out[f"Г1, Recall {a} против {b}"] = dict(мощность_0025=round(sum(p <= .025 for p in z) / N, 2), мощность_005=round(sum(p <= .05 for p in z) / N, 2))
(B.H / "power.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(json.dumps(out, ensure_ascii=False, indent=1))
