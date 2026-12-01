"""CSV command-line interface for VERITY."""

import argparse
import csv
from itertools import combinations
from pathlib import Path
import sys

from verity.normalization import compare_with_explanation, format_utc_ns
from verity.validation import validate_row
from verity.pipeline import run_file

NORMALIZED_COLUMNS = [
    "normalized_start_utc",
    "normalized_end_utc",
    "normalized_storage_granularity_ns",
    "normalized_actual_resolution_ns",
    "normalization_resolution_ns",
    "normalized_validation_status",
    "normalized_explanation",
]
COMPARISON_COLUMNS = [
    "event_id_a",
    "event_id_b",
    "a_precedes_b",
    "b_precedes_a",
    "explanation",
]


def run_csv(input_path: str | Path, normalized_path: str | Path, comparisons_path: str | Path) -> int:
    """Read a batch, write normalized results and every resolvable pair."""
    with Path(input_path).open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or not {"event_id", "format", "raw_value"}.issubset(reader.fieldnames):
            raise ValueError("input CSV must have event_id, format, and raw_value columns")
        input_columns = list(reader.fieldnames)
        if len(input_columns) != len(set(input_columns)):
            raise ValueError("input CSV column names must be unique")
        rows = []
        for row_number, row in enumerate(reader, start=2):
            if row.get(None):
                raise ValueError(f"CSV row {row_number} has unexpected extra field(s)")
            rows.append(row)
    derived_columns = {}
    occupied_columns = set(input_columns)
    for column in NORMALIZED_COLUMNS:
        output_column = column
        while output_column in occupied_columns:
            output_column = f"verity_{output_column}"
        derived_columns[column] = output_column
        occupied_columns.add(output_column)
    identifiers = [row.get("event_id") or "" for row in rows]
    for row_number, event_id in enumerate(identifiers, start=2):
        if not event_id.strip():
            raise ValueError(f"CSV row {row_number} must have a non-empty event_id")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("event_id values must be unique")

    results = [validate_row(row) for row in rows]
    normalized_output = []
    for row, result in zip(rows, results):
        entry = dict(row)
        derived_values = {
            "normalized_start_utc": format_utc_ns(result.interval.start_ns) if result.interval else "",
            "normalized_end_utc": format_utc_ns(result.interval.end_ns) if result.interval else "",
            "normalized_storage_granularity_ns": str(result.decoded.storage_granularity_ns) if result.decoded else "",
            "normalized_actual_resolution_ns": (
                str(result.decoded.actual_resolution_ns)
                if result.decoded and result.decoded.actual_resolution_ns is not None else "unknown"
            ),
            "normalization_resolution_ns": (
                str(result.decoded.actual_resolution_ns or result.decoded.storage_granularity_ns)
                if result.decoded else ""
            ),
            "normalized_validation_status": result.status,
            "normalized_explanation": result.explanation,
        }
        entry.update({derived_columns[column]: value for column, value in derived_values.items()})
        normalized_output.append(entry)

    with Path(normalized_path).open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=input_columns + list(derived_columns.values()))
        writer.writeheader()
        writer.writerows(normalized_output)

    comparable = [(row["event_id"], result.interval) for row, result in zip(rows, results) if result.interval]
    with Path(comparisons_path).open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=COMPARISON_COLUMNS)
        writer.writeheader()
        for (first_id, first_interval), (second_id, second_interval) in combinations(comparable, 2):
            comparison = compare_with_explanation(first_interval,second_interval,first_event_id=first_id,second_event_id=second_id,)
            writer.writerow({
                "event_id_a": first_id,
                "event_id_b": second_id,
                "a_precedes_b": str(comparison.first_precedes_second).lower(),
                "b_precedes_a": str(comparison.second_precedes_first).lower(),
                "explanation": comparison.explanation,
            })
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Normalize forensic timestamps conservatively; overlapping intervals remain unordered.")
    parser.add_argument("input", help="CSV, JSON, or JSONL input file")
    parser.add_argument("-o", "--output", default="normalized.csv", help="normalized output path")
    parser.add_argument("-c", "--comparisons", default="comparisons.csv", help="pairwise comparison output path")
    parser.add_argument("--input-format", choices=("csv", "json", "jsonl"), help="override input format inferred from extension")
    parser.add_argument("--output-format", choices=("csv", "json", "jsonl"), help="override output format inferred from output extension")
    parser.add_argument("--column-map", action="append", default=[], metavar="FIELD=SOURCE", help="map a source column to a canonical field; repeat as needed")
    parser.add_argument("--event-id", action="append", help="include only selected event IDs in pairwise comparisons; repeat as needed")
    parser.add_argument("--from-ns", type=int, help="include intervals intersecting this inclusive lower bound")
    parser.add_argument("--to-ns", type=int, help="include intervals intersecting this inclusive upper bound")
    parser.add_argument("--version", action="version", version="verity 2.0.0")
    arguments = parser.parse_args(argv)
    try:
        column_map = {}
        for specification in arguments.column_map:
            if "=" not in specification:
                raise ValueError("--column-map must use FIELD=SOURCE")
            field, source = specification.split("=", 1)
            if not field or not source or field in column_map:
                raise ValueError("--column-map entries must have unique non-empty FIELD and SOURCE values")
            column_map[field] = source
        if arguments.from_ns is not None and arguments.to_ns is not None and arguments.from_ns > arguments.to_ns:
            raise ValueError("--from-ns must not exceed --to-ns")
        normalized_count, comparison_count = run_file(
            arguments.input, arguments.output, arguments.comparisons,
            input_format=arguments.input_format, output_format=arguments.output_format,
            column_map=column_map, event_ids=set(arguments.event_id) if arguments.event_id else None,
            start_ns=arguments.from_ns, end_ns=arguments.to_ns,
        )
        print(f"Normalized {normalized_count} records; wrote {comparison_count} pairwise comparisons.")
        return 0
    except (OSError, csv.Error, ImportError, ValueError, TypeError) as error:
        print(f"verity: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
