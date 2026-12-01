import csv
import json

from verity.cli import main
from verity.serialization import read_records


def test_csv_column_mapping_preserves_original_fields(tmp_path):
    source = tmp_path / "custom.csv"
    source.write_text("id,kind,epoch,note\nalpha,unix_s,0,retained\n", encoding="utf-8")
    rows = read_records(source, column_map={
        "event_id": "id", "format": "kind", "raw_value": "epoch",
    })
    assert rows[0]["id"] == "alpha"
    assert rows[0]["event_id"] == "alpha"
    assert rows[0]["format"] == "unix_s"
    assert rows[0]["raw_value"] == "0"
    assert rows[0]["note"] == "retained"


def test_cli_event_id_filter_limits_only_pairwise_comparisons(tmp_path):
    source = tmp_path / "events.json"
    source.write_text(json.dumps([
        {"event_id": "a", "format": "unix_s", "raw_value": 0},
        {"event_id": "b", "format": "unix_s", "raw_value": 1},
        {"event_id": "c", "format": "unix_s", "raw_value": 2},
    ]), encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.json", tmp_path / "pairs.json"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons),
                 "--event-id", "a", "--event-id", "c"]) == 0
    result = json.loads(comparisons.read_text(encoding="utf-8"))["records"]
    assert len(result) == 1
    assert {result[0]["event_id_a"], result[0]["event_id_b"]} == {"a", "c"}


def test_cli_custom_column_mapping(tmp_path):
    source = tmp_path / "custom.csv"
    source.write_text("id,kind,epoch\nalpha,unix_s,0\n", encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.csv", tmp_path / "pairs.csv"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons),
                 "--column-map", "event_id=id", "--column-map", "format=kind",
                 "--column-map", "raw_value=epoch"]) == 0
    with normalized.open(encoding="utf-8", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["event_id"] == "alpha"
    assert row["id"] == "alpha"
    assert row["normalized_validation_status"] == "valid"


def test_json_nested_source_metadata_is_preserved(tmp_path):
    source = tmp_path / "events.json"
    source.write_text(json.dumps([{
        "event_id": "e", "format": "unix_s", "raw_value": 0,
        "artifact": {"path": "/evidence/a", "tags": ["one", "two"]},
    }]), encoding="utf-8")
    normalized, comparisons = tmp_path / "normalized.json", tmp_path / "pairs.json"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons)]) == 0
    row = json.loads(normalized.read_text(encoding="utf-8"))["records"][0]
    assert row["artifact"] == {"path": "/evidence/a", "tags": ["one", "two"]}
