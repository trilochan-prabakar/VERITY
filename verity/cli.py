"""Command-line interface for VERITY."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys
import tempfile

from verity.pipeline import run_file
from verity.temporal_audit import audit_timeline


def run_csv(input_path: str | Path, normalized_path: str | Path, comparisons_path: str | Path) -> int:
    """Backward-compatible CSV helper backed by the V2 pipeline."""
    run_file(
        input_path,
        normalized_path,
        comparisons_path,
        input_format="csv",
        output_format="csv",
        comparisons_format="csv",
    )
    return 0


def _audit_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="verity audit",
        description="Audit evidence-backed ordering constraints against conservative timestamp intervals.",
    )
    parser.add_argument("input", help="VERITY V3 JSON case file")
    parser.add_argument("-o", "--output", default="temporal-audit.json", help="JSON audit report path")
    arguments = parser.parse_args(argv)
    source = Path(arguments.input)
    destination = Path(arguments.output)
    temporary = None
    try:
        if source.resolve() == destination.resolve():
            raise ValueError("input and output paths must be different")
        with source.open("r", encoding="utf-8") as stream:
            payload = json.load(stream)
        report = audit_timeline(payload)
        destination.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
        )
        temporary = Path(temporary_name)
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, destination)
        temporary = None
        summary = report["summary"]
        print(
            f"Audited {summary['event_count']} events and {summary['constraint_count']} constraints; "
            f"{summary['timestamp_conflict_count']} timestamp conflicts; "
            f"constraint cycle: {'yes' if summary['constraint_cycle_detected'] else 'no'}."
        )
        print(f"Report written to {destination}")
        return 0
    except (OSError, csv.Error, ValueError, TypeError) as error:
        print(f"verity audit: {error}", file=sys.stderr)
        return 2
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    arguments_list = list(sys.argv[1:] if argv is None else argv)
    if arguments_list and arguments_list[0] == "audit":
        return _audit_main(arguments_list[1:])

    parser = argparse.ArgumentParser(
        description="Normalize forensic timestamps conservatively; overlapping intervals remain unordered. "
                    "Use 'verity audit' for V3 temporal consistency auditing."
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
    parser.add_argument("--version", action="version", version="verity 3.0.0")
    arguments = parser.parse_args(arguments_list)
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
