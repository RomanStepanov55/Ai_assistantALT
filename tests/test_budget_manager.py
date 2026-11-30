import unittest
from brain.budget_manager import BudgetManager, BudgetLimits, BudgetExceeded


class TestBudgetManager(unittest.TestCase):
    def test_consumption_and_remaining(self):
        manager = BudgetManager(BudgetLimits(max_steps=4, max_retries=1, max_calls=2, max_tokens=50))
        manager.consume(steps=1, calls=1, tokens=20)
        self.assertEqual(manager.remaining()["steps"], 3)
        self.assertEqual(manager.remaining()["tokens"], 30)

    def test_atomic_overrun_rejected(self):
        manager = BudgetManager(BudgetLimits(max_calls=1))
        manager.consume(calls=1)
        with self.assertRaises(BudgetExceeded):
            manager.consume(tokens=10, calls=1)
        self.assertEqual(manager.usage.calls, 1)
        self.assertEqual(manager.usage.tokens, 0)

    def test_snapshot_round_trip(self):
        manager = BudgetManager(BudgetLimits(max_steps=3, max_retries=2, max_calls=4, max_tokens=99))
        manager.consume(steps=1, retries=1, calls=2, tokens=45)
        restored = BudgetManager.from_snapshot(manager.snapshot())
        self.assertEqual(restored.snapshot(), manager.snapshot())

    def test_invalid_negative_consumption(self):
        manager = BudgetManager()
        with self.assertRaises(ValueError):
            manager.consume(calls=-1)

    def test_invalid_limits(self):
        with self.assertRaises(ValueError):
            BudgetLimits(max_tokens=-1)

    def test_snapshot_rejects_overrun(self):
        data = {"limits":{"max_steps":1,"max_retries":0,"max_calls":1,"max_tokens":5},
                "usage":{"steps":2,"retries":0,"calls":0,"tokens":0}}
        with self.assertRaises(BudgetExceeded):
            BudgetManager.from_snapshot(data)


if __name__ == "__main__":
    unittest.main()
