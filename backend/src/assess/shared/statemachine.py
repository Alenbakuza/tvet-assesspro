"""Explicit state machines (section 4.6). Transitions not listed raise STATE_CONFLICT."""
from __future__ import annotations

from dataclasses import dataclass

from assess.shared import errors


@dataclass(frozen=True)
class StateMachine:
    name: str
    transitions: dict[tuple[str, str], str]  # (from, action) -> to

    def next(self, current: str, action: str) -> str:
        try:
            return self.transitions[(current, action)]
        except KeyError:
            raise errors.state_conflict(
                f"Cannot {action.replace('_', ' ')} a {self.name} that is {current.replace('_', ' ')}.",
                current=current, action=action,
            ) from None

    def allowed_actions(self, current: str) -> list[str]:
        return sorted({a for (s, a) in self.transitions if s == current})

