import unittest
from brain.contracts import CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager, StateConflict


class TestCognitiveStateManager(unittest.TestCase):
    def setUp(self):
        self.manager = CognitiveStateManager.create("c1", "goal", updated_at=1)

    def test_snapshot_is_defensive(self):
        snap = self.manager.snapshot()
        snap.checkpoint.state["mutated"] = {"nested": [1]}
        self.assertNotIn("mutated", self.manager.snapshot().checkpoint.state)
        self.manager.update_state({"nested": {"items": [1]}})
        exposed = self.manager.snapshot()
        exposed.checkpoint.state["nested"]["items"].append(2)
        self.assertEqual(self.manager.snapshot().checkpoint.state["nested"]["items"], [1])

    def test_revision_and_optimistic_conflict(self):
        self.assertEqual(self.manager.update_state({"x": 1}, expected_revision=0), 1)
        with self.assertRaises(StateConflict):
            self.manager.update_state({"y": 2}, expected_revision=0)

    def test_transition_updates_owned_status(self):
        self.manager.transition(CycleStatus.UNDERSTANDING)
        self.assertEqual(self.manager.snapshot().checkpoint.status, CycleStatus.UNDERSTANDING)

    def test_step_overlap_rejected_without_mutation(self):
        with self.assertRaises(ValueError):
            self.manager.set_step_lists(completed=["a"], pending=["a"])
        self.assertEqual(self.manager.revision, 0)

    def test_evidence_ids_validate(self):
        with self.assertRaises(ValueError):
            self.manager.set_evidence_ids([" "])

    def test_completed_requires_verified_reflection(self):
        for state in [CycleStatus.UNDERSTANDING, CycleStatus.REASONING,
                      CycleStatus.PLANNING, CycleStatus.EXECUTING,
                      CycleStatus.VERIFYING, CycleStatus.REFLECTING]:
            self.manager.transition(state)
        with self.assertRaises(ValueError):
            self.manager.transition(CycleStatus.COMPLETED)
        self.manager.transition(CycleStatus.COMPLETED,
                               success_criteria_met=True, verification_passed=True)


if __name__ == "__main__":
    unittest.main()
