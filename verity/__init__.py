"""VERITY: conservative forensic timestamp normalization and comparison."""
from verity.comparison import filter_intervals
from verity.domains import TimeDomain, UTC_NANOSECONDS
from verity.formats import decode_timestamp
from verity.models import ComparisonResult, DecodedTimestamp, TimestampInput, TimestampInterval
from verity.normalization import compare_intervals, compare_with_explanation, normalize_timestamp
from verity.pipeline import build_comparisons, normalize_records, run_file

__version__ = "2.0.0"

__all__ = [
    "ComparisonResult",
    "DecodedTimestamp",
    "TimeDomain",
    "TimestampInput",
    "TimestampInterval",
    "UTC_NANOSECONDS",
    "build_comparisons",
    "compare_intervals",
    "compare_with_explanation",
    "decode_timestamp",
    "filter_intervals",
    "normalize_records",
    "normalize_timestamp",
    "run_file",
]
