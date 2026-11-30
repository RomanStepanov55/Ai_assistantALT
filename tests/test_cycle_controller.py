import unittest
from brain.contracts import CycleStatus
from brain.cycle_controller import CycleController, InvalidTransition


class TestCycleController(unittest.TestCase):
    def test_normal_path_requires_verification_for_completion(self):
        controller = CycleController()
        path = [CycleStatus.UNDERSTANDING, CycleStatus.RETRIEVING,
                CycleStatus.REASONING, CycleStatus.PLANNING,
                CycleStatus.DELEGATING, CycleStatus.EXECUTING,
                CycleStatus.VERIFYING, CycleStatus.REFLECTING]
        for state in path:
            controller.transition(state)
        with self.assertRaises(InvalidTransition):
            controller.transition(CycleStatus.COMPLETED)
        controller.transition(CycleStatus.COMPLETED,
                             success_criteria_met=True, verification_passed=True)
        self.assertEqual(controller.status, CycleStatus.COMPLETED)

    def test_rejects_skipped_stage(self):
        controller = CycleController()
        with self.assertRaises(InvalidTransition):
            controller.transition(CycleStatus.REASONING)

    def test_wait_and_recovery(self):
        controller = CycleController()
        controller.transition(CycleStatus.UNDERSTANDING)
        controller.transition(CycleStatus.WAITING)
        controller.transition(CycleStatus.RECOVERING)
        controller.transition(CycleStatus.RETRIEVING)
        self.assertEqual(controller.status, CycleStatus.RETRIEVING)

    def test_failed_can_recover(self):
        controller = CycleController()
        controller.transition(CycleStatus.FAILED)
        controller.transition(CycleStatus.RECOVERING)
        controller.transition(CycleStatus.UNDERSTANDING)

    def test_terminal_state_is_immutable(self):
        controller = CycleController(CycleStatus.CANCELLED)
        with self.assertRaises(InvalidTransition):
            controller.transition(CycleStatus.RECOVERING)

    def test_pause_resume_via_recovery(self):
        controller = CycleController()
        controller.transition(CycleStatus.UNDERSTANDING)
        controller.transition(CycleStatus.PAUSED)
        controller.transition(CycleStatus.RECOVERING)
        controller.transition(CycleStatus.REASONING)
        self.assertEqual(controller.status, CycleStatus.REASONING)


if __name__ == "__main__":
    unittest.main()
