import csv
import json

import pytest

from verity.cli import main, run_csv
from verity.pipeline import build_comparisons, normalize_records, run_file
from verity.serialization import read_records


def test_normalization_preserves_colliding_source_fields():
    rows, _ = normalize_records([{
        "event_id": "e", "format": "unix_ns", "raw_value": "0",
        "normalized_start_utc": "source-value",
    }])
    assert rows[0]["normalized_start_utc"] == "source-value"
    assert rows[0]["verity_normalized_start_utc"] == "1970-01-01T00:00:00.000000000Z"


def test_json_and_jsonl_round_trip(tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps({"schema_version": "2.0", "records": [
        {"event_id": "a", "format": "unix_s", "raw_value": 0},
        {"event_id": "b", "format": "unix_s", "raw_value": 1},
    ]}), encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.json", tmp_path / "comparisons.json"
    assert run_file(source, normalized, comparisons) == (2, 1)
    payload = json.loads(normalized.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "2.0"
    assert payload["records"][0]["normalized_validation_status"] == "valid"
    assert len(json.loads(comparisons.read_text(encoding="utf-8"))["records"]) == 1

    jsonl = tmp_path / "input.jsonl"
    jsonl.write_text('{"event_id":"x","format":"unix_ms","raw_value":1}\n', encoding="utf-8")
    assert read_records(jsonl) == [{"event_id": "x", "format": "unix_ms", "raw_value": "1"}]


def test_each_output_format_is_inferred_from_its_own_path(tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps([
        {"event_id": "a", "format": "unix_s", "raw_value": 0},
        {"event_id": "b", "format": "unix_s", "raw_value": 1},
    ]), encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.json", tmp_path / "comparisons.csv"
    assert run_file(source, normalized, comparisons) == (2, 1)
    assert json.loads(normalized.read_text(encoding="utf-8"))["schema_version"] == "2.0"
    with comparisons.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1
    assert rows[0]["event_id_a"] == "a"


def test_cli_can_override_comparison_format_independently(tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps([
        {"event_id": "a", "format": "unix_s", "raw_value": 0},
        {"event_id": "b", "format": "unix_s", "raw_value": 1},
    ]), encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.json", tmp_path / "pairs.jsonl"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons),
                 "--comparisons-format", "jsonl"]) == 0
    lines = comparisons.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["event_id_a"] == "a"


def test_input_and_output_path_collision_is_rejected(tmp_path):
    source = tmp_path / "input.json"
    source.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="different"):
        run_file(source, source, tmp_path / "comparisons.json", output_format="json")


def test_duplicate_event_ids_are_rejected(tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps([
        {"event_id": "same", "format": "unix_s", "raw_value": "0"},
        {"event_id": "same", "format": "unix_s", "raw_value": "1"},
    ]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        run_file(source, tmp_path / "out.json", tmp_path / "pairs.json", output_format="json")


def test_unsupported_output_format_is_rejected_before_writing(tmp_path):
    source = tmp_path / "input.json"
    source.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="comparison output format"):
        run_file(source, tmp_path / "out.json", tmp_path / "pairs.csv",
                 comparisons_format="xml")


def test_legacy_csv_helper_uses_collision_protection(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text("event_id,format,raw_value\na,unix_s,0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="different"):
        run_csv(source, source, tmp_path / "pairs.csv")


def test_filtering_keeps_intersecting_intervals_and_weak_precedence():
    from verity.models import TimestampInterval
    items = [("a", TimestampInterval(0, 9)), ("b", TimestampInterval(10, 19)), ("c", TimestampInterval(5, 14))]
    pairs = build_comparisons(items, start_ns=8, end_ns=11)
    assert len(pairs) == 3
    assert pairs[0]["a_precedes_b"] == "true"
    assert pairs[1]["a_precedes_b"] == "false"
