"""Batch normalization, comparison and safe file orchestration."""
import os
import tempfile
from itertools import combinations
from pathlib import Path
from typing import Iterable

from verity.models import TimestampInterval
from verity.normalization import compare_with_explanation, format_utc_ns
from verity.serialization import read_records, write_records
from verity.validation import validate_row

NORMALIZED_FIELDS = (
    "normalized_start_utc", "normalized_end_utc", "normalized_storage_granularity_ns",
    "normalized_actual_resolution_ns", "normalization_resolution_ns",
    "normalized_validation_status", "normalized_explanation",
)
COMPARISON_FIELDS = (
    "event_id_a", "event_id_b", "a_precedes_b", "b_precedes_a", "explanation",
)
SUPPORTED_OUTPUT_FORMATS = {"csv", "json", "jsonl"}


def normalize_records(rows: Iterable[dict[str, str]]) -> tuple[list[dict[str, str]], list[tuple[str, TimestampInterval]]]:
    output, comparable, seen = [], [], set()
    for number, row in enumerate(rows, 1):
        event_id = row.get("event_id", "")
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError(f"record {number} must have a non-empty event_id")
        if event_id in seen:
            raise ValueError(f"duplicate event_id: {event_id}")
        seen.add(event_id)
        result = validate_row(row)
        item = dict(row)
        interval = result.interval
        decoded = result.decoded
        derived = {
            "normalized_start_utc": format_utc_ns(interval.start_ns) if interval else "",
            "normalized_end_utc": format_utc_ns(interval.end_ns) if interval else "",
            "normalized_storage_granularity_ns": str(decoded.storage_granularity_ns) if decoded else "",
            "normalized_actual_resolution_ns": str(decoded.actual_resolution_ns) if decoded and decoded.actual_resolution_ns is not None else "unknown",
            "normalization_resolution_ns": str(decoded.actual_resolution_ns if decoded and decoded.actual_resolution_ns is not None else decoded.storage_granularity_ns) if decoded else "",
            "normalized_validation_status": result.status,
            "normalized_explanation": result.explanation,
        }
        targets = {}
        occupied = set(row)
        for field, value in derived.items():
            target = field
            while target in occupied:
                target = "verity_" + target
            occupied.add(target)
            targets[target] = value
        item.update(targets)
        output.append(item)
        if interval is not None:
            comparable.append((event_id, interval))
    return output, comparable


def build_comparisons(comparable: list[tuple[str, TimestampInterval]], *, event_ids: set[str] | None = None,
                      start_ns: int | None = None, end_ns: int | None = None) -> list[dict[str, str]]:
    if start_ns is not None and end_ns is not None and start_ns > end_ns:
        raise ValueError("start_ns must not exceed end_ns")
    selected = [(event_id, interval) for event_id, interval in comparable
                if (event_ids is None or event_id in event_ids)
                and (start_ns is None or interval.end_ns >= start_ns)
                and (end_ns is None or interval.start_ns <= end_ns)]
    pairs = []
    for (first_id, first), (second_id, second) in combinations(selected, 2):
        result = compare_with_explanation(first, second, first_event_id=first_id, second_event_id=second_id)
        pairs.append({
            "event_id_a": first_id, "event_id_b": second_id,
            "a_precedes_b": str(result.first_precedes_second).lower(),
            "b_precedes_a": str(result.second_precedes_first).lower(),
            "explanation": result.explanation,
        })
    return pairs


def _atomic_pair_write(input_path: Path, normalized_path: Path, comparisons_path: Path,
                       rows: list[dict[str, str]], pairs: list[dict[str, str]],
                       normalized_format: str, comparisons_format: str) -> None:
    paths = [input_path.resolve(), normalized_path.resolve(), comparisons_path.resolve()]
    if paths[0] == paths[1] or paths[0] == paths[2]:
        raise ValueError("input and output paths must be different")
    if paths[1] == paths[2]:
        raise ValueError("normalized and comparison output paths must be different")
    staged: list[tuple[Path, Path]] = []
    try:
        for destination, records, kind in (
            (normalized_path, rows, normalized_format),
            (comparisons_path, pairs, comparisons_format),
        ):
            destination.parent.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(
                prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
            )
            os.close(handle)
            temp_path = Path(temp_name)
            staged.append((destination, temp_path))
            empty_fields = (
                ["event_id", "format", "raw_value"] + list(NORMALIZED_FIELDS)
                if destination == normalized_path else list(COMPARISON_FIELDS)
            )
            write_records(temp_path, records, kind, fieldnames=(None if records else empty_fields))
        # Each replacement is atomic; the pair of replacements is not a
        # multi-file transaction if the second replacement fails.
        for destination, temp_path in staged:
            os.replace(temp_path, destination)
    finally:
        for _, temp_path in staged:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def run_file(input_path: str | Path, normalized_path: str | Path,
             comparisons_path: str | Path, *, input_format: str | None = None,
             output_format: str | None = None, comparisons_format: str | None = None,
             column_map: dict[str, str] | None = None, event_ids: set[str] | None = None,
             start_ns: int | None = None, end_ns: int | None = None) -> tuple[int, int]:
    """Normalize one input file and write independently selected output formats.

    Each output format is inferred from its own destination extension. The
    normalized output can be overridden with output_format and the comparison
    output with comparisons_format. If the comparison path has no extension,
    it falls back to the normalized output format.
    """
    source = Path(input_path)
    input_kind = (input_format or source.suffix.lstrip(".") or "csv").lower()
    normalized_kind = (output_format or Path(normalized_path).suffix.lstrip(".") or "csv").lower()
    comparisons_kind = (
        comparisons_format or Path(comparisons_path).suffix.lstrip(".") or normalized_kind
    ).lower()
    if normalized_kind not in SUPPORTED_OUTPUT_FORMATS:
        raise ValueError("normalized output format must be csv, json, or jsonl")
    if comparisons_kind not in SUPPORTED_OUTPUT_FORMATS:
        raise ValueError("comparison output format must be csv, json, or jsonl")
    rows = read_records(source, input_format, column_map)
    # Preserve the original CSV helper's human-friendly, header-aware row
    # diagnostic while sharing all normalization and writing code.
    if input_kind == "csv":
        for row_number, row in enumerate(rows, start=2):
            event_id = row.get("event_id", "")
            if not isinstance(event_id, str) or not event_id.strip():
                raise ValueError(f"CSV row {row_number} must have a non-empty event_id")
    normalized, comparable = normalize_records(rows)
    pairs = build_comparisons(comparable, event_ids=event_ids, start_ns=start_ns, end_ns=end_ns)
    _atomic_pair_write(
        source, Path(normalized_path), Path(comparisons_path),
        normalized, pairs, normalized_kind, comparisons_kind,
    )
    return len(normalized), len(pairs)
