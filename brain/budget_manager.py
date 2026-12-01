"""Bounded resource accounting primitives for ACA cycles.

This is a local, dependency-free guard. It accounts for caller-reported usage;
future executors must enforce it at every expensive/action boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


class BudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class BudgetLimits:
    max_steps: int = 32
    max_retries: int = 3
    max_calls: int = 24
    max_tokens: int = 12000

    def __post_init__(self):
        for name, value in (("max_steps", self.max_steps), ("max_retries", self.max_retries),
                            ("max_calls", self.max_calls), ("max_tokens", self.max_tokens)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


@dataclass
class BudgetUsage:
    steps: int = 0
    retries: int = 0
    calls: int = 0
    tokens: int = 0


class BudgetManager:
    """Budget counter; check before consuming, never silently overrun."""

    def __init__(self, limits: BudgetLimits = BudgetLimits()):
        self.limits = limits
        self.usage = BudgetUsage()

    def remaining(self) -> dict:
        return {
            "steps": self.limits.max_steps - self.usage.steps,
            "retries": self.limits.max_retries - self.usage.retries,
            "calls": self.limits.max_calls - self.usage.calls,
            "tokens": self.limits.max_tokens - self.usage.tokens,
        }

    def check(self, *, steps: int = 0, retries: int = 0, calls: int = 0, tokens: int = 0) -> None:
        """Validate a projected consumption without mutating counters.

        Callers use this before other expensive guards so a budget-exhausted
        operation is reported deterministically even when a slot is also full.
        """
        amounts = {"steps": steps, "retries": retries, "calls": calls, "tokens": tokens}
        for name, amount in amounts.items():
            if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
                raise ValueError(f"{name} consumption must be a non-negative integer")
        maximums = {"steps": self.limits.max_steps, "retries": self.limits.max_retries,
                    "calls": self.limits.max_calls, "tokens": self.limits.max_tokens}
        exceeded = [name for name, amount in amounts.items()
                    if getattr(self.usage, name) + amount > maximums[name]]
        if exceeded:
            raise BudgetExceeded("budget exhausted: " + ", ".join(exceeded))

    def consume(self, *, steps: int = 0, retries: int = 0, calls: int = 0, tokens: int = 0) -> BudgetUsage:
        amounts = {"steps": steps, "retries": retries, "calls": calls, "tokens": tokens}
        self.check(**amounts)
        projected = {name: getattr(self.usage, name) + amount for name, amount in amounts.items()}
        self.usage = BudgetUsage(**projected)
        return self.usage

    def refund(self, *, steps: int = 0, retries: int = 0, calls: int = 0, tokens: int = 0) -> BudgetUsage:
        """Return consumption for a mutation that was compensated.

        Used only when a reservation was provably undone; callers must not use
        this to mask work that actually happened.
        """
        amounts = {"steps": steps, "retries": retries, "calls": calls, "tokens": tokens}
        for name, amount in amounts.items():
            if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
                raise ValueError(f"{name} refund must be a non-negative integer")
            if amount > getattr(self.usage, name):
                raise ValueError(f"cannot refund more {name} than consumed")
        self.usage = BudgetUsage(**{name: getattr(self.usage, name) - amount
                                   for name, amount in amounts.items()})
        return self.usage

    def snapshot(self) -> dict:
        return {"limits": {
            "max_steps": self.limits.max_steps, "max_retries": self.limits.max_retries,
            "max_calls": self.limits.max_calls, "max_tokens": self.limits.max_tokens,
        }, "usage": {"steps": self.usage.steps, "retries": self.usage.retries,
                    "calls": self.usage.calls, "tokens": self.usage.tokens}}

    @classmethod
    def from_snapshot(cls, data: dict) -> "BudgetManager":
        if not isinstance(data, dict) or set(data) != {"limits", "usage"}:
            raise ValueError("invalid budget snapshot")
        manager = cls(BudgetLimits(**data["limits"]))
        usage = data["usage"]
        if not isinstance(usage, dict):
            raise ValueError("usage must be a dict")
        manager.consume(**usage)
        return manager
