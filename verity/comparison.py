"""Public structured helpers for conservative temporal comparisons."""
from collections.abc import Iterable
from verity.models import TimestampInterval
from verity.normalization import compare_intervals, compare_with_explanation


def filter_intervals(items: Iterable[tuple[str, TimestampInterval]], *,
                     event_ids: set[str] | None = None,
                     start_ns: int | None = None,
                     end_ns: int | None = None) -> list[tuple[str, TimestampInterval]]:
    """Filter intervals intersecting an inclusive target-domain range."""
    if start_ns is not None and end_ns is not None and start_ns > end_ns:
        raise ValueError("start_ns must not exceed end_ns")
    return [
        (event_id, interval) for event_id, interval in items
        if (event_ids is None or event_id in event_ids)
        and (start_ns is None or interval.end_ns >= start_ns)
        and (end_ns is None or interval.start_ns <= end_ns)
    ]

__all__ = ["compare_intervals", "compare_with_explanation", "filter_intervals"]
