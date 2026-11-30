import unittest
from brain.contracts import AgentResult, Claim, EvidenceRecord, EvidenceStatus
from brain.evidence_store import EvidenceStore
from brain.evidence_validator import EvidenceValidator


class TestEvidenceValidator(unittest.TestCase):
    def setUp(self):
        self.store = EvidenceStore()
        self.store.add(EvidenceRecord("s", "source", status=EvidenceStatus.SUPPORTED))
        self.store.add(EvidenceRecord("u", "source"))
        self.store.add(EvidenceRecord("c", "source", status=EvidenceStatus.CONTRADICTED))
        self.store.add(EvidenceRecord("x", "source", status=EvidenceStatus.SUPPORTED, expires_at=5))
        self.validator = EvidenceValidator(self.store)

    def test_supported(self):
        self.assertEqual(self.validator.validate_claim(Claim("c", ["s"])).status, EvidenceStatus.SUPPORTED)

    def test_no_refs_unverified(self):
        self.assertEqual(self.validator.validate_claim(Claim("c")).status, EvidenceStatus.UNVERIFIED)

    def test_missing_ref_inconclusive(self):
        report = self.validator.validate_claim(Claim("c", ["missing"]))
        self.assertEqual(report.status, EvidenceStatus.INCONCLUSIVE)
        self.assertEqual(report.missing_refs, ("missing",))

    def test_unverified_status(self):
        self.assertEqual(self.validator.validate_claim(Claim("c", ["u"])).status, EvidenceStatus.UNVERIFIED)

    def test_contradiction_precedence(self):
        self.assertEqual(self.validator.validate_claim(Claim("c", ["s", "c"])).status, EvidenceStatus.CONTRADICTED)

    def test_expiry(self):
        self.assertEqual(self.validator.validate_claim(Claim("c", ["x"]), now=5).status, EvidenceStatus.EXPIRED)

    def test_invalid_now(self):
        with self.assertRaises(ValueError):
            self.validator.validate_claim(Claim("c", ["s"]), now=True)

    def test_result_summary_and_empty(self):
        result = AgentResult("a", "t", "ok", claims=[Claim("one", ["s"]), Claim("two", ["u"])])
        report = self.validator.validate_result(result)
        self.assertEqual(report.supported_count, 1)
        self.assertEqual(report.unverified_count, 1)
        self.assertFalse(report.all_supported)
        self.assertFalse(self.validator.validate_result(AgentResult("a", "t", "ok")).all_supported)


if __name__ == "__main__":
    unittest.main()
