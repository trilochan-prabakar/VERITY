"""Deterministic JSON, JSONL and CSV interchange helpers."""
import csv
import json
from pathlib import Path
from typing import Iterable, Mapping

SCHEMA_VERSION = "2.0"
REQUIRED_FIELDS = {"event_id", "format", "raw_value"}
MAPPABLE_FIELDS = {
    "event_id", "format", "raw_value", "actual_resolution_ns",
    "timestamp_kind", "increment", "utc_offset_byte", "utc_offset_minutes",
    "zero_is_unset",
}


def _coerce_rows(items: list[object]) -> list[dict[str, str]]:
    output = []
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"record {number} must be a JSON object")
        row = {}
        for key, value in item.items():
            name = str(key)
            row[name] = ("" if value is None else str(value)) if name in (REQUIRED_FIELDS | MAPPABLE_FIELDS) else value
        output.append(row)
    return output


def _apply_column_map(rows: list[dict[str, str]], column_map: Mapping[str, str] | None) -> list[dict[str, str]]:
    mapping = dict(column_map or {})
    unknown = set(mapping) - MAPPABLE_FIELDS
    if unknown:
        raise ValueError(f"unsupported canonical column mapping(s): {', '.join(sorted(unknown))}")
    if len(set(mapping.values())) != len(mapping.values()):
        raise ValueError("each source column may be mapped only once")
    output = []
    for number, original in enumerate(rows, 1):
        row = dict(original)
        for target, source in mapping.items():
            if source not in row:
                raise ValueError(f"record {number} is missing mapped source column: {source}")
            if target in row and target != source:
                raise ValueError(f"column mapping for {target} conflicts with an existing field")
            row[target] = "" if row[source] is None else str(row[source])
        if not REQUIRED_FIELDS.issubset(row):
            raise ValueError(f"record {number} must contain event_id, format, and raw_value")
        output.append(row)
    return output


def read_records(path: str | Path, input_format: str | None = None,
                 column_map: Mapping[str, str] | None = None) -> list[dict[str, str]]:
    source = Path(path)
    kind = (input_format or source.suffix.lstrip(".") or "csv").lower()
    if kind == "csv":
        with source.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise ValueError("input must contain a header row")
            if len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError("input field names must be unique")
            rows = []
            for number, row in enumerate(reader, 2):
                if row.get(None):
                    raise ValueError(f"CSV row {number} has unexpected extra field(s)")
                rows.append({str(k): "" if v is None else str(v) for k, v in row.items()})
            return _apply_column_map(rows, column_map)
    if kind == "json":
        with source.open("r", encoding="utf-8") as stream:
            payload = json.load(stream)
        if isinstance(payload, dict):
            if payload.get("schema_version") not in (None, SCHEMA_VERSION):
                raise ValueError("unsupported JSON schema_version")
            rows = payload.get("records")
        else:
            rows = payload
        if not isinstance(rows, list):
            raise ValueError("JSON input must be an array or an object containing a records array")
        return _apply_column_map(_coerce_rows(rows), column_map)
    if kind == "jsonl":
        rows = []
        with source.open("r", encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(f"JSONL line {number}: {error.msg}") from None
                rows.extend(_coerce_rows([item]))
        return _apply_column_map(rows, column_map)
    raise ValueError("input format must be csv, json, or jsonl")


def write_records(path: str | Path, records: Iterable[Mapping[str, object]],
                  output_format: str, fieldnames: list[str] | None = None) -> None:
    target = Path(path)
    rows = list(records)
    if output_format == "csv":
        fields = fieldnames or list(dict.fromkeys(key for row in rows for key in row))
        if not fields:
            fields = ["event_id", "format", "raw_value"]
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    elif output_format == "json":
        with target.open("w", encoding="utf-8", newline="") as stream:
            json.dump({"schema_version": SCHEMA_VERSION, "records": rows}, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    elif output_format == "jsonl":
        with target.open("w", encoding="utf-8", newline="") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        raise ValueError("output format must be csv, json, or jsonl")
