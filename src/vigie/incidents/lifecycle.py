"""Pure decision logic of the incident lifecycle, independent from storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto


class Decision(Enum):
    NONE = auto()
    OPEN = auto()
    UPDATE = auto()
    RESOLVE = auto()


@dataclass(frozen=True, slots=True)
class Counters:
    """Consecutive results for one defect. Failures and successes reset each other."""

    failures: int = 0
    successes: int = 0
    first_failure_at: datetime | None = None


def decide(
    counters: Counters,
    *,
    failing: bool,
    active: bool,
    open_after: int,
    resolve_after: int,
    now: datetime,
) -> tuple[Counters, Decision]:
    """Advance the counters by one evaluation. ``active`` means an unresolved incident exists."""
    if failing:
        continuing = counters.failures > 0 or active
        updated = Counters(
            failures=counters.failures + 1,
            successes=0,
            first_failure_at=(counters.first_failure_at if continuing else None) or now,
        )
        if active:
            return updated, Decision.UPDATE
        if updated.failures >= open_after:
            return updated, Decision.OPEN
        return updated, Decision.NONE
    updated = Counters(
        failures=0, successes=counters.successes + 1, first_failure_at=counters.first_failure_at
    )
    if active and updated.successes >= resolve_after:
        return updated, Decision.RESOLVE
    return updated, Decision.NONE
