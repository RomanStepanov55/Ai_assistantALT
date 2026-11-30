import unittest
from brain.contracts import (
    AgentResult, Claim, CycleCheckpoint, CycleStatus, EvidenceRecord,
    EvidenceStatus, CONTRACT_VERSION,
)


class TestContracts(unittest.TestCase):
    def test_rejects_bool_confidence(self):
        with self.assertRaises(ValueError):
            Claim("claim", confidence=True)

    def test_rejects_invalid_claim_refs(self):
        with self.assertRaises(ValueError):
            Claim("claim", evidence_refs=[" "])

    def test_checkpoint_rejects_non_numeric_timestamp(self):
        with self.assertRaises(ValueError):
            CycleCheckpoint("cycle", CycleStatus.CREATED, updated_at="bad")

    def test_checkpoint_rejects_non_dict_state(self):
        with self.assertRaises(ValueError):
            CycleCheckpoint("cycle", CycleStatus.CREATED, state=[])

    def test_evidence_rejects_bool_timestamp(self):
        with self.assertRaises(ValueError):
            EvidenceRecord("e", "source", captured_at=True)

    def test_claim_confidence_validation(self):
        with self.assertRaises(ValueError):
            Claim("claim", confidence=1.1)

    def test_agent_result_normalizes_claim_dict(self):
        result = AgentResult("analyst", "task-1", "ok",
                             claims=[{"text": "claim", "confidence": .7}])
        self.assertIsInstance(result.claims[0], Claim)

    def test_evidence_status_normalization(self):
        item = EvidenceRecord("e-1", "local file", "SUPPORTED")
        self.assertIs(item.status, EvidenceStatus.SUPPORTED)

    def test_evidence_dates(self):
        with self.assertRaises(ValueError):
            EvidenceRecord("e", "source", captured_at=5, expires_at=4)

    def test_checkpoint_round_trip(self):
        checkpoint = CycleCheckpoint(
            "cycle-1", CycleStatus.RECOVERING, updated_at=12,
            completed_step_ids=["a"], pending_step_ids=["b"],
            evidence_ids=["e1"], budget={"tokens": 10},
        )
        restored = CycleCheckpoint.from_dict(checkpoint.to_dict())
        self.assertEqual(restored.status, CycleStatus.RECOVERING)
        self.assertEqual(restored.to_dict(), checkpoint.to_dict())

    def test_checkpoint_rejects_duplicate_step_state(self):
        with self.assertRaises(ValueError):
            CycleCheckpoint("cycle", CycleStatus.CREATED,
                           completed_step_ids=["x"], pending_step_ids=["x"])

    def test_checkpoint_revision_guard(self):
        with self.assertRaises(ValueError):
            CycleCheckpoint("cycle", CycleStatus.CREATED, revision=CONTRACT_VERSION + 1)

    def test_checkpoint_unknown_status_rejected(self):
        with self.assertRaises(ValueError):
            CycleCheckpoint("cycle", "INVALID")


if __name__ == "__main__":
    unittest.main()
