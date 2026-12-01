import csv
import json

from verity.cli import main


def test_cli_processes_json_input_to_json_outputs(tmp_path, capsys):
    source = tmp_path / "events.json"
    source.write_text(json.dumps([
        {"event_id": "one", "format": "unix_s", "raw_value": 0},
        {"event_id": "two", "format": "unix_s", "raw_value": 1},
    ]), encoding="utf-8")
    normalized = tmp_path / "normalized.json"
    comparisons = tmp_path / "comparisons.json"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons)]) == 0
    assert "Normalized 2 records" in capsys.readouterr().out
    assert len(json.loads(comparisons.read_text(encoding="utf-8"))["records"]) == 1


def test_cli_returns_stable_error_code_for_invalid_input(tmp_path, capsys):
    source = tmp_path / "events.json"
    source.write_text("not-json", encoding="utf-8")
    assert main([str(source), "-o", str(tmp_path / "out.json"),
                 "-c", str(tmp_path / "pairs.json")]) == 2
    assert "verity:" in capsys.readouterr().err


def test_empty_comparison_csv_keeps_comparison_header(tmp_path):
    source = tmp_path / "events.json"
    source.write_text(json.dumps([
        {"event_id": "one", "format": "unix_s", "raw_value": "not-a-number"}
    ]), encoding="utf-8")
    normalized = tmp_path / "normalized.csv"
    comparisons = tmp_path / "comparisons.csv"
    assert main([str(source), "-o", str(normalized), "-c", str(comparisons)]) == 0
    with comparisons.open(encoding="utf-8", newline="") as stream:
        assert next(csv.reader(stream)) == [
            "event_id_a", "event_id_b", "a_precedes_b", "b_precedes_a", "explanation"
        ]
