"""Validated immutable records used by VERITY.

All normalized instants are integer nanoseconds on the POSIX UTC timeline.
"""
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1


def _require_int(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")


@dataclass(frozen=True)
class TimestampInput:
    """A source timestamp and its explicit source metadata."""

    event_id: str
    format: str
    raw_value: str
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.event_id or not self.event_id.strip():
            raise ValueError("event_id must contain a non-whitespace character")
        if not self.format or not self.format.strip():
            raise ValueError("format must not be empty")
        if not isinstance(self.raw_value, str) or not self.raw_value.strip():
            raise ValueError("raw_value must be a non-empty string")
        copied = dict(self.metadata)
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in copied.items()):
            raise TypeError("metadata keys and values must be strings")
        object.__setattr__(self, "metadata", MappingProxyType(copied))


@dataclass(frozen=True)
class DecodedTimestamp:
    event_id: str
    format: str
    raw_value: str
    point_ns: int
    storage_granularity_ns: int
    actual_resolution_ns: int | None
    source_metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_int(self.point_ns, "point_ns")
        _require_int(self.storage_granularity_ns, "storage_granularity_ns")
        if self.storage_granularity_ns <= 0:
            raise ValueError("storage_granularity_ns must be positive")
        if self.actual_resolution_ns is not None:
            _require_int(self.actual_resolution_ns, "actual_resolution_ns")
            if self.actual_resolution_ns <= 0:
                raise ValueError("actual_resolution_ns must be positive")
        copied = dict(self.source_metadata)
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in copied.items()):
            raise TypeError("source metadata keys and values must be strings")
        object.__setattr__(self, "source_metadata", MappingProxyType(copied))


@dataclass(frozen=True)
class TimestampInterval:
    start_ns: int
    end_ns: int

    def __post_init__(self) -> None:
        _require_int(self.start_ns, "start_ns")
        _require_int(self.end_ns, "end_ns")
        if not INT64_MIN <= self.start_ns <= INT64_MAX:
            raise ValueError("start_ns is outside the signed 64-bit target domain")
        if not INT64_MIN <= self.end_ns <= INT64_MAX:
            raise ValueError("end_ns is outside the signed 64-bit target domain")
        if self.start_ns > self.end_ns:
            raise ValueError("timestamp interval must not be empty")


@dataclass(frozen=True)
class ComparisonResult:
    first_precedes_second: bool
    second_precedes_first: bool
    explanation: str = ""
