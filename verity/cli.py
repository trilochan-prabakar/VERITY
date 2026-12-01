"""Command-line interface for VERITY."""
import argparse
import csv
from pathlib import Path
import sys

from verity.pipeline import run_file


def run_csv(input_path: str | Path, normalized_path: str | Path, comparisons_path: str | Path) -> int:
    """Backward-compatible CSV helper backed by the V2 pipeline.

    Retains the original three-path signature while inheriting V2 validation,
    collision protection, staged writes and pairwise comparison behaviour.
    """
    run_file(
        input_path,
        normalized_path,
        comparisons_path,
        input_format="csv",
        output_format="csv",
        comparisons_format="csv",
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize forensic timestamps conservatively; overlapping intervals remain unordered."
    )
    parser.add_argument("input", help="CSV, JSON, or JSONL input file")
    parser.add_argument("-o", "--output", default="normalized.csv", help="normalized output path")
    parser.add_argument("-c", "--comparisons", default="comparisons.csv", help="pairwise comparison output path")
    parser.add_argument("--input-format", choices=("csv", "json", "jsonl"), help="override input format inferred from extension")
    parser.add_argument("--output-format", choices=("csv", "json", "jsonl"), help="override normalized output format inferred from its extension")
    parser.add_argument("--comparisons-format", choices=("csv", "json", "jsonl"), help="override comparison output format inferred from its extension")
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
            arguments.input,
            arguments.output,
            arguments.comparisons,
            input_format=arguments.input_format,
            output_format=arguments.output_format,
            comparisons_format=arguments.comparisons_format,
            column_map=column_map,
            event_ids=set(arguments.event_id) if arguments.event_id else None,
            start_ns=arguments.from_ns,
            end_ns=arguments.to_ns,
        )
        print(f"Normalized {normalized_count} records; wrote {comparison_count} pairwise comparisons.")
        return 0
    except (OSError, csv.Error, ImportError, ValueError, TypeError) as error:
        print(f"verity: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
