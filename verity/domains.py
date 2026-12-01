"""Explicit timestamp-domain definitions."""
from dataclasses import dataclass
from verity.models import INT64_MAX, INT64_MIN

@dataclass(frozen=True)
class TimeDomain:
    """A discrete integer time domain mapped to POSIX UTC nanoseconds."""
    name: str
    minimum_ns: int = INT64_MIN
    maximum_ns: int = INT64_MAX

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("time-domain name must not be empty")
        for field_name, value in (("minimum_ns", self.minimum_ns), ("maximum_ns", self.maximum_ns)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{field_name} must be an integer")
        if self.minimum_ns > self.maximum_ns:
            raise ValueError("time-domain minimum must not exceed maximum")

    def contains(self, value_ns: int) -> bool:
        return self.minimum_ns <= value_ns <= self.maximum_ns

UTC_NANOSECONDS = TimeDomain("POSIX UTC nanoseconds")
