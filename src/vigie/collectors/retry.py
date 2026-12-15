"""Retry policy: only temporary errors, capped exponential backoff, Retry-After respected."""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from vigie.models.config import RetryConfig
from vigie.models.enums import ErrorKind

_TEMPORARY_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})
_TEMPORARY_ERRORS = frozenset(
    {ErrorKind.CONNECTION, ErrorKind.TIMEOUT, ErrorKind.DNS, ErrorKind.PROTOCOL}
)


def is_temporary(error: ErrorKind, http_status: int | None) -> bool:
    if error is ErrorKind.HTTP_STATUS:
        return http_status in _TEMPORARY_STATUSES
    return error in _TEMPORARY_ERRORS


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Seconds to wait according to a Retry-After header (delay or HTTP date)."""
    if not value:
        return None
    text = value.strip()
    if text.isascii() and text.isdigit():
        return float(min(int(text[:12]), 10**9))
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return max(0.0, (moment - now).total_seconds())


def next_delay(
    policy: RetryConfig,
    attempt: int,
    retry_after: float | None,
    draw: Callable[[], float] = random.random,
) -> float | None:
    """Delay before the attempt following ``attempt``, or None when retrying must stop.

    A Retry-After longer than the accepted maximum stops the retries: the source is then
    left alone until the requested date instead of being called earlier than it asked.
    """
    if attempt >= policy.max_attempts:
        return None
    if retry_after is not None:
        return retry_after if retry_after <= policy.max_retry_after_seconds else None
    delay = min(policy.base_delay_seconds * 2 ** (attempt - 1), policy.max_delay_seconds)
    # Equal jitter: between half of the delay and the full delay.
    return delay * (0.5 + draw() / 2) if policy.jitter else delay
