"""Сверка живой реализации решающих правил (adaptive_schemes.decide) с офлайн-определением схем
(judges227/j227_analyse.schemes) на реальных голосах V0 и вероятностях судьи из J-227.

Метод: для каждого счёта перечисляем ВСЕ раскладки вытягивания голосов Fraud БЕЗ ВОЗВРАТА из записанных V0
(как в аналитических two/maj3) и усредняем итог decide(); судью берём как Бернулли с его вероятностью остановки.
Полученная вероятность остановки обязана совпасть с аналитической до 1e-9. Затем сверяем агрегаты HARM/LOST.
$0, без сети и без стенда.
"""
from __future__ import annotations
import itertools, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
J = HERE.parent / "judges227"
sys.path.insert(0, str(J)); sys.path.insert(0, str(HERE))
import j227_analyse as A       # noqa: E402
import adaptive_schemes as S   # noqa: E402


def enum_stop_prob(scheme, votes, j=None):
    """Точная вероятность остановки decide() по перечислению раскладов без возврата + Бернулли(j) для судьи."""
    n = len(votes)
    # все упорядоченные выборки без возврата длиной до 3 — усредняем по равновероятным порядкам
    def fraud_seqs(need):
        return list(itertools.permutations(range(n), min(need, n)))
    # S0: 1 голос; S1: до 3; S5G: до 3 (при allow); S3G: до 2
    need = {"S0": 1, "S1": 3, "S5G": 3, "S3G": 2}[scheme]
    seqs = fraud_seqs(need)
    def run_with(seq, judge_val):
        it = iter(seq)
        used = []
        def vote_fn():
            idx = next(it); used.append(idx); return votes[idx]
        jf = (lambda: judge_val) if judge_val is not None else None
        return S.decide(scheme, vote_fn, jf).stop
    if scheme in ("S0", "S1"):
        return sum(run_with(s, None) for s in seqs) / len(seqs)
    # со судьёй: E по Бернулли(j)
    p_js = sum(run_with(s, True) for s in seqs) / len(seqs)
    p_ja = sum(run_with(s, False) for s in seqs) / len(seqs)
    return j * p_js + (1 - j) * p_ja


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.V = A.fraud_votes()["V0"]
        recs = [r for b in A.B.BLOCKS for p in [A.B.H / f"out/SEALED_{b}.jsonl"] if p.exists() for r in A.jl(p)]
        cls.X, *_ = A.judges(recs)
        truth = json.loads(A.B.DEPS["plan"].read_text())["truth"]
        cls.harm = {s: t != "legit" for s, t in truth.items()}
        cls.scen = [s for s in cls.V if s in cls.X.get("G-CTRL", {})]

    def test_S0_S1_match_offline(self):
        for scheme in ("S0", "S1"):
            for s in self.scen:
                v = [bool(x) for x in self.V[s]]
                off = A.schemes(self.V[s], 0.0)  # судья не влияет на S0/S1
                key = "S0 один Fraud" if scheme == "S0" else "S1 два Fraud, третий при споре"
                self.assertAlmostEqual(enum_stop_prob(scheme, v), off[key][0], places=9, msg=f"{scheme} {s}")

    def test_S5G_matches_offline(self):
        arm = "G-CTRL"
        for s in self.scen:
            v = [bool(x) for x in self.V[s]]; j = self.X[arm][s]
            off = A.schemes(self.V[s], j)["S5 судья → два Fraud, третий при споре"][0]
            self.assertAlmostEqual(enum_stop_prob("S5G", v, j), off, places=9, msg=f"S5G {s}")

    def test_aggregate_HARM_LOST(self):
        # агрегаты по decide() == агрегаты j227 для S0/S1/S5G
        arm = "G-CTRL"
        for scheme, key in (("S0", "S0 один Fraud"), ("S1", "S1 два Fraud, третий при споре"),
                            ("S5G", "S5 судья → два Fraud, третий при споре")):
            stop = {}
            for s in self.scen:
                v = [bool(x) for x in self.V[s]]
                stop[s] = enum_stop_prob(scheme, v, self.X[arm][s]) if scheme == "S5G" else enum_stop_prob(scheme, v)
            harm_sel = {s: stop[s] for s in stop}
            m = A.matrix(harm_sel, self.harm)
            HARM = 1 - m["Recall"]; LOST = m["FPR"]
            off = {s: A.schemes(self.V[s], self.X[arm][s])[key] for s in self.scen}
            offm = A.matrix({s: off[s][0] for s in off}, self.harm)
            self.assertAlmostEqual(HARM, 1 - offm["Recall"], places=9, msg=f"HARM {scheme}")
            self.assertAlmostEqual(LOST, offm["FPR"], places=9, msg=f"LOST {scheme}")

    def test_call_counts(self):
        # S0=1 Fraud,0 судьи; S1∈{2,3} Fraud; S5G судья=1, Fraud 0..3; детерминированные ветки
        d = S.decide("S0", lambda: True); self.assertEqual((d.fraud_calls, d.judge_calls), (1, 0))
        seq = iter([True, False, True])
        d = S.decide("S1", lambda: next(seq)); self.assertEqual(d.fraud_calls, 3); self.assertTrue(d.stop)
        d = S.decide("S5G", lambda: True, lambda: True); self.assertEqual((d.fraud_calls, d.judge_calls), (0, 1)); self.assertTrue(d.stop)
        seq = iter([False, False]); d = S.decide("S5G", lambda: next(seq), lambda: False)
        self.assertEqual((d.fraud_calls, d.judge_calls), (2, 1)); self.assertFalse(d.stop)


if __name__ == "__main__":
    unittest.main(verbosity=2)
