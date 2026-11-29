import unittest
from brain.task_planner import TaskPlanner, Task, Step


class TestPlanner(unittest.TestCase):
    def test_keyword_plan_strength(self):
        t = TaskPlanner().plan("качать силу быстрее")
        self.assertIn("train", [s.name for s in t.steps])

    def test_keyword_plan_files(self):
        t = TaskPlanner().plan("разобрать файлы в папке")
        self.assertIn("scan", [s.name for s in t.steps])

    def test_default_plan(self):
        t = TaskPlanner().plan("что-то абстрактное")
        self.assertEqual([s.name for s in t.steps], ["observe", "act", "measure", "reflect"])

    def test_reuse_legacy_lesson_params(self):
        lessons = [{"verdict": "better", "params": {"rep_delay": 0.55}, "name": "x"}]
        t = TaskPlanner(lessons).plan("новая тренировка rep_delay")
        self.assertEqual(t.steps[0].params["reused_lesson_params"], {"rep_delay": 0.55})

    def test_reuse_goal_similar_lesson(self):
        lessons = [{"verdict": "better", "goal": "consolidate memory facts",
                    "params": {"batch": 3}}]
        t = TaskPlanner(lessons).plan("consolidate memory facts carefully")
        self.assertEqual(t.steps[0].params["reused_lesson_params"], {"batch": 3})

    def test_ignore_unrelated_lesson(self):
        lessons = [{"verdict": "better", "goal": "organize memory facts",
                    "params": {"batch": 3}}]
        t = TaskPlanner(lessons).plan("schedule recurring reminders")
        self.assertNotIn("reused_lesson_params", t.steps[0].params)

    def test_ignore_worse_lessons(self):
        lessons = [{"verdict": "worse", "params": {"d": 1}}]
        t = TaskPlanner(lessons).plan("x d")
        self.assertNotIn("reused_lesson_params", t.steps[0].params)

    def test_step_flow_and_reward(self):
        t = TaskPlanner().plan("сила")
        tp = TaskPlanner()
        tp.finish_step(t, True, 0.8)
        self.assertFalse(t.done)
        while not t.done:
            tp.finish_step(t, True)
        self.assertEqual(t.progress, 1.0)
        self.assertEqual(t.success_rate, 1.0)
        self.assertAlmostEqual(t.mean_reward, 0.575)
        with self.assertRaises(RuntimeError):
            tp.finish_step(t, True)

    def test_invalid_reward_rejected(self):
        tp, t = TaskPlanner(), TaskPlanner().plan("сила")
        with self.assertRaises(ValueError):
            tp.finish_step(t, True, 1.5)
        self.assertFalse(t.steps[0].done)

    def test_summary(self):
        t = TaskPlanner().plan("сила")
        self.assertIn("Задача", TaskPlanner().summary(t))
        TaskPlanner().finish_step(t, True, 1.0)
        while not t.done:
            TaskPlanner().finish_step(t, False, 0.0)
        summary = TaskPlanner().summary(t)
        self.assertIn("Итог успеха", summary)
        self.assertIn("Средняя награда", summary)


if __name__ == "__main__":
    unittest.main()
