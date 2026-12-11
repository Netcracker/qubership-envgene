"""Retry with backoff: RetryPolicy, retry_call, Duration and the Git retry policy."""

import re
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Callable, Iterable, Type, TypeVar


class Duration:
    _RE = re.compile(r"(\d+)\s*(h|m|s)", re.IGNORECASE)

    def __init__(self, value: timedelta):
        if not isinstance(value, timedelta):
            raise TypeError("Duration expects datetime.timedelta")
        self._value = value

    @classmethod
    def from_string(cls, value: str) -> "Duration":
        total_seconds = 0

        for amount, unit in cls._RE.findall(value):
            amount = int(amount)
            unit = unit.lower()

            if unit == "h":
                total_seconds += amount * 3600
            elif unit == "m":
                total_seconds += amount * 60
            elif unit == "s":
                total_seconds += amount

        if total_seconds == 0:
            raise ValueError(f"Invalid duration: {value}")

        return cls(timedelta(seconds=total_seconds))

    @classmethod
    def from_seconds(cls, seconds: int | float) -> "Duration":
        return cls(timedelta(seconds=seconds))

    def to_timedelta(self) -> timedelta:
        return self._value

    def total_seconds(self) -> float:
        return self._value.total_seconds()

    def __str__(self) -> str:
        seconds = int(self._value.total_seconds())

        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)

        parts = []
        if h:
            parts.append(f"{h}h")
        if m:
            parts.append(f"{m}m")
        if s or not parts:
            parts.append(f"{s}s")

        return " ".join(parts)

    def __mul__(self, factor: int | float) -> "Duration":
        return Duration.from_seconds(self.total_seconds() * factor)

    def __rmul__(self, factor: int | float) -> "Duration":
        return self.__mul__(factor)

    def __lt__(self, other: "Duration") -> bool:
        return self._value < other._value

    def __le__(self, other: "Duration") -> bool:
        return self._value <= other._value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return False
        return self._value == other._value

    def __repr__(self) -> str:
        return f"Duration('{self}')"


T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    limit: int
    backoff_duration: timedelta
    backoff_factor: int
    backoff_max_duration: timedelta


def parse_duration(value: str) -> Duration:
    return Duration.from_string(value)


def retry_call(
    policy,
    fn: Callable[..., T],
    *args,
    retry_on: Iterable[Type[Exception]] = (Exception,),
    no_retry_on: Iterable[Type[Exception]] = (),
    **kwargs,
) -> T:
    if policy is None:
        return fn(*args, **kwargs)

    retry_on_t = tuple(retry_on)
    no_retry_on_t = tuple(no_retry_on)
    delay = policy.backoff_duration

    for attempt in range(1, policy.limit + 1):
        try:
            return fn(*args, **kwargs)
        except no_retry_on_t:
            raise
        except retry_on_t:
            if attempt >= policy.limit:
                raise

            time.sleep(delay.total_seconds())

            delay = min(
                delay * policy.backoff_factor,
                policy.backoff_max_duration,
            )


GIT_RETRY_POLICY = RetryPolicy(
    limit=10,
    backoff_duration=parse_duration("0.3s"),
    backoff_factor=2,
    backoff_max_duration=parse_duration("5s"),
)
