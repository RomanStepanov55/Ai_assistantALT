#!/usr/bin/env python3
"""Task planner with explicit per-step outcomes and cautious lesson reuse."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Step:
    name: str
    params: Dict = field(default_factory=dict)
    done: bool = False
    success: Optional[bool] = None
    reward: Optional[float] = None


@dataclass
class Task:
    goal: str
    steps: List[Step]
    created_at: float = field(default_factory=time.time)

    @property
    def done(self) -> bool:
        return all(s.done for s in self.steps)

    @property
    def progress(self) -> float:
        return sum(1 for s in self.steps if s.done) / max(len(self.steps), 1)

    @property
    def success_rate(self) -> Optional[float]:
        completed = [s for s in self.steps if s.done]
        if not completed:
            return None
        return sum(bool(s.success) for s in completed) / len(completed)

    @property
    def mean_reward(self) -> Optional[float]:
        rewards = [s.reward for s in self.steps if s.done and s.reward is not None]
        return sum(rewards) / len(rewards) if rewards else None


class TaskPlanner:
    KEYWORDS = {
        ("памят", "факт", "знан"): ["collect", "consolidate", "verify", "prune"],
        ("напомин", "автомат", "рутин"): ["observe", "propose", "measure", "adopt"],
        ("навык", "skill", "инструмент"): ["measure", "synthesize", "test", "register"],
        ("ответ", " чат", "качеств", "одобрен"): ["collect", "review", "revise", "measure"],
        ("саморазвит", "эксперимент", "улучш"): ["measure", "propose", "test", "adopt"],
        ("учеб", "learn", "обучен", "датасет"): ["warmup", "train", "test", "reflect"],
        ("файл", "file", "папк", "документ"): ["scan", "plan_changes", "apply", "verify"],
        ("сил", "strength", "кач"): ["observe", "train", "measure", "reflect"],
        ("тренир", "практ"): ["warmup", "train", "test", "reflect"],
    }
    DEFAULT_STEPS = ["observe", "act", "measure", "reflect"]

    def __init__(self, lesson_registry: Optional[List[Dict]] = None):
        self.lessons = lesson_registry or []

    def _match_steps(self, goal: str) -> List[str]:
        g = goal.lower()
        for keys, steps in self.KEYWORDS.items():
            if any(k in g for k in keys):
                return list(steps)
        return list(self.DEFAULT_STEPS)

    @staticmethod
    def _tokens(text: str) -> set:
        return set(re.findall(r"[a-zа-яё]{3,}", text.lower()))

    def _reuse_params(self, goal: str) -> Dict:
        """Reuse only 'better' lessons with relevant goal/name/domain overlap.

        Legacy registries without a goal retain a narrow parameter-key fallback.
        """
        goal_tokens = self._tokens(goal)
        best_params, best_score = {}, 0.0
        for lesson in self.lessons:
            if lesson.get("verdict") != "better":
                continue
            params = lesson.get("params") or {}
            if not params:
                continue
            source_text = " ".join(str(lesson.get(k) or "")
                                  for k in ("goal", "name", "domain", "task"))
            lesson_tokens = self._tokens(source_text)
            if lesson_tokens:
                overlap = len(goal_tokens & lesson_tokens)
                score = overlap / max(len(goal_tokens | lesson_tokens), 1)
                if score == 0.0 and any(str(k).lower() in goal.lower() for k in params):
                    # The goal names the tuned parameter even when the lesson
                    # has a generic name; retain the narrow legacy fallback.
                    score = 0.05
            else:
                # Compatibility with older records: require an explicit
                # parameter name to occur in the request, rather than blindly
                # transferring an unrelated lesson.
                score = 0.05 if any(str(k).lower() in goal.lower()
                                    for k in params) else 0.0
            if score > best_score:
                best_params, best_score = params, score
        return dict(best_params) if best_score >= 0.05 else {}

    def plan(self, goal: str) -> Task:
        steps = [Step(name=s) for s in self._match_steps(goal)]
        reused = self._reuse_params(goal)
        if reused:
            steps[0].params["reused_lesson_params"] = reused
        return Task(goal=goal, steps=steps)

    def next_step(self, task: Task) -> Optional[Step]:
        return next((s for s in task.steps if not s.done), None)

    def finish_step(self, task: Task, success: bool, reward: float = 0.5) -> Step:
        step = self.next_step(task)
        if step is None:
            raise RuntimeError("Task is already done")
        if not isinstance(success, bool):
            raise TypeError("success must be bool")
        if not isinstance(reward, (int, float)) or not 0.0 <= reward <= 1.0:
            raise ValueError("reward must be between 0 and 1")
        step.done = True
        step.success = success
        step.reward = float(reward)
        return step

    def summary(self, task: Task) -> str:
        mark = lambda s: "✔" if s.done and s.success else ("✖" if s.done else "…")
        lines = [f" {mark(s)} {s.name}" for s in task.steps]
        if task.done:
            lines.append(f"Итог успеха: {task.success_rate:.0%}")
            if task.mean_reward is not None:
                lines.append(f"Средняя награда: {task.mean_reward:.2f}")
        return f"Задача: {task.goal} ({task.progress:.0%})\n" + "\n".join(lines)
