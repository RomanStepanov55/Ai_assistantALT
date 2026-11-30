import unittest
from brain.contracts import AgentResult, EvidenceRecord, EvidenceStatus
from brain.evidence_store import EvidenceStore
from brain.completion_manager import CompletionManager


class TestCompletionManager(unittest.TestCase):
    def setUp(self):
        self.store = EvidenceStore()
        self.store.add(EvidenceRecord("e1", "test", status=EvidenceStatus.SUPPORTED))
        self.manager = CompletionManager(self.store)

    def test_complete_with_supported_evidence(self):
        report = self.manager.evaluate([{"id":"c1","description":"criterion","evidence_refs":["e1"]}])
        self.assertTrue(report.complete)

    def test_unverified_evidence_blocks_completion(self):
        self.store.update_status("e1", EvidenceStatus.UNVERIFIED)
        report = self.manager.evaluate([{"id":"c1","description":"criterion","evidence_refs":["e1"]}])
        self.assertFalse(report.complete)

    def test_missing_evidence_blocks(self):
        report = self.manager.evaluate([{"id":"c1","description":"criterion","evidence_refs":["missing"]}])
        self.assertFalse(report.complete)

    def test_empty_criteria_not_complete(self):
        self.assertFalse(self.manager.evaluate([]).complete)

    def test_result_status_checked(self):
        agent = AgentResult("a", "task1", "failed")
        report = self.manager.evaluate([{"id":"c1","description":"criterion","evidence_refs":["e1"],"agent_result_ids":["task1"]}],agent_results=[agent])
        self.assertFalse(report.complete)


if __name__ == "__main__":
    unittest.main()
