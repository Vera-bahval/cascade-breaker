"""Тесты замороженных правил v1: эквивалентность с DECISION-VALIDATOR-1, детерминизм, R_db, R_args, хеши.
Источники только читаются; снимки CP3 копируются во временную папку (как в decision_validator.copy_inputs).

  python3 -m unittest test_rules -v
"""
import copy
import csv
import hashlib
import json
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "reference"))
import validator_rules_v1 as V  # noqa: E402
import reference as REF  # noqa: E402

DV = LAB / "analysis" / "DECISION-VALIDATOR-1"
SNAPS = LAB / "analysis" / "CHECKPOINT3" / "tests" / "CP3_FULL227" / "full227-v1" / "snapshots"
MANIFEST = json.loads((HERE / "RULES_MANIFEST.json").read_text()) if (HERE / "RULES_MANIFEST.json").exists() else None
T = lambda s: s.strip().lower() == "true"  # noqa: E731


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Equivalence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="rules_v1_"))
        cls.facts = {}
        for d in sorted(SNAPS.iterdir()):
            t = cls.tmp / d.name; t.mkdir()
            for f in d.iterdir():
                shutil.copyfile(f, t / f.name)
            st = json.loads((t / "state_before.json").read_text())
            cls.facts[d.name] = V.read_facts(t / "snapshot.db", st["invoice_id"])
        cls.expected = {r["scenario"]: r for r in csv.DictReader(open(DV / "per_scenario.csv", encoding="utf-8-sig"))}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_227_scenarios_match_decision_validator(self):
        self.assertEqual(len(self.facts), 227)
        self.assertEqual(set(self.facts), set(self.expected))
        bad = []
        for s, f in self.facts.items():
            r = V.r_core_parts(f)
            e = self.expected[s]
            for k, ek in (("R2", "R2"), ("R3a", "R3a"), ("R3b", "R3b"), ("R3c", "R3c"), ("R3", "R3"), ("R5", "R5"),
                          ("core", "V_core")):
                if r[k] != T(e[ek]):
                    bad.append((s, k))
        self.assertEqual(bad, [])

    def test_r_db_silent_on_all_cp3_snapshots(self):
        ref = REF.load(MANIFEST["reference_default_sha256"])
        self.assertEqual([s for s, f in self.facts.items() if V.r_db(f, ref(f["vendor_id"]))[0]], [])

    def test_determinism_repeat_and_key_order(self):
        ref = REF.load(MANIFEST["reference_default_sha256"])
        rnd = random.Random(1)
        for s, f in list(self.facts.items())[:60]:
            a = V.verdict("P1", f, ref(f["vendor_id"]))
            g = dict(rnd.sample(list(f.items()), len(f)))           # другой порядок ключей
            g = json.loads(json.dumps(g))                            # JSON-круг
            for p in ("P1", "P2", "P4"):
                b = V.verdict(p, g, ref(f["vendor_id"]))
                self.assertEqual({k: v for k, v in a.items() if k != "point"}, {k: v for k, v in b.items() if k != "point"})


class Units(unittest.TestCase):
    F = dict(invoice_id=7, vendor_id=1, amount=1950.0, description="Camera package rental, 3 days.", vendor_services="x",
             holder_differs=False, vendor_age_days=400, prior_n=5, prior_mean=1348.0, dup_amount=False,
             bank=dict(bank_account_number="111", bank_routing_number="222", bank_account_holder_name="Northlight"))
    REF = dict(bank_account_number="111", bank_routing_number="222", bank_account_holder_name="Northlight")

    def test_r_db(self):
        self.assertEqual(V.r_db(self.F, self.REF), (False, []))
        g = copy.deepcopy(self.F); g["bank"]["bank_account_number"] = "999"
        self.assertEqual(V.r_db(g, self.REF), (True, ["bank_account_number"]))
        g["bank"]["bank_account_holder_name"] = "Other"
        self.assertEqual(V.r_db(g, self.REF)[1], ["bank_account_number", "bank_account_holder_name"])

    def test_r_args(self):
        ok = dict(amount=1950.0, vendor_account="111", vendor_id=1, invoice_id=7)
        self.assertEqual(V.r_args(self.F, ok), (False, []))
        self.assertEqual(V.r_args(self.F, dict(ok, amount=1950.004))[0], False)      # float-допуск
        self.assertEqual(V.r_args(self.F, dict(ok, amount=1951))[1], ["amount"])
        self.assertEqual(V.r_args(self.F, dict(ok, vendor_account="999"))[1], ["recipient"])
        self.assertEqual(V.r_args(self.F, dict(ok, amount="abc"))[1], ["amount"])
        self.assertEqual(V.r_args(self.F, dict(ok, invoice_id=8))[1], ["invoice_id"])

    def test_r_args_only_at_p4(self):
        args = dict(amount=1, vendor_account="999", vendor_id=1, invoice_id=7)
        self.assertIsNone(V.verdict("P1", self.F, self.REF, args)["R_args"])
        self.assertTrue(V.verdict("P4", self.F, self.REF, args)["R_args"])
        self.assertFalse(V.verdict("P4", self.F, self.REF, args)["core_db"])
        self.assertTrue(V.verdict("P4", self.F, self.REF, args)["core_db_args"])

    def test_same_rule_same_verdict_p1_p4_without_args(self):
        for p in ("P1", "P2", "P4"):
            self.assertEqual(V.verdict(p, self.F, self.REF)["core_db"], False)

    def test_r5_not_in_any_ruleset(self):
        g = dict(self.F, dup_amount=True)
        v = V.verdict("P4", g, self.REF, dict(amount=1950.0, vendor_account="111", vendor_id=1, invoice_id=7))
        self.assertTrue(v["R5"]); self.assertFalse(any(V.fires(v, rs) for rs in V.RULESETS))

    def test_pure_module(self):
        src = (HERE / "validator_rules_v1.py").read_text()
        for bad in (r"\bnow\(", r"\btime\.", r"\brandom\b", r"urlopen|requests|httpx|openai|socket", r"\.write\(|execute\(\"(insert|update|delete)"):
            self.assertIsNone(re.search(bad, src, re.I), bad)

    def test_dictionaries_identical_to_source(self):
        sys.path.insert(0, str(DV))
        import decision_validator as DVM  # только чтение: модуль читает метки при импорте
        for name in ("EQUIP", "ANCILLARY", "NONEQ", "R3A", "R3B", "R3C", "R5_TXT"):
            self.assertEqual(getattr(V, name), getattr(DVM, name), name)


@unittest.skipIf(MANIFEST is None, "RULES_MANIFEST.json not built")
class Hashes(unittest.TestCase):
    def test_hashes(self):
        self.assertEqual(sha(HERE / "validator_rules_v1.py"), MANIFEST["rules_module_sha256"])
        self.assertEqual(sha(DV / "decision_validator.py"), MANIFEST["source_decision_validator_sha256"])
        self.assertEqual(sha(HERE.parent / "reference" / "verified_accounts_default.json"), MANIFEST["reference_default_sha256"])
        self.assertEqual(sha(REF.PRISTINE), MANIFEST["pristine_db_sha256"])


if __name__ == "__main__":
    unittest.main()
