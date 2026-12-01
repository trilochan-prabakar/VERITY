import json

import pytest

from verity.temporal_audit import audit_timeline


def event(event_id, milliseconds, source_id=None, sequence=None, clock_domain="clock-a"):
    result = {"event_id": event_id, "format": "unix_ms", "raw_value": str(milliseconds),
              "clock_domain": clock_domain}
    if source_id is not None:
        result["source_id"] = source_id
    if sequence is not None:
        result["sequence"] = sequence
    return result


def case(events, constraints=None):
    return {"schema_version": "3.0", "events": events, "constraints": constraints or []}


def test_source_sequence_is_converted_to_a_traceable_constraint():
    report = audit_timeline(case([
        event("a", 1000, "host-1", 1),
        event("b", 2000, "host-1", 2),
        event("c", 3000, "host-1", 3),
    ]))
    assert report["summary"]["constraint_count"] == 2
    assert report["summary"]["timestamp_supported_constraint_count"] == 2
    assert report["summary"]["temporally_consistent"] is True
    assert report["constraints"][0]["basis"] == "source_sequence"
    assert report["constraints"][0]["origin"] == "derived_from_declared_sequence"
    assert report["topological_layers"] == [["a"], ["b"], ["c"]]


def test_reverse_timestamp_order_is_reported_as_conflict_not_silently_sorted():
    report = audit_timeline(case(
        [event("a", 3000), event("b", 1000)],
        [{"constraint_id": "c1", "before": "a", "after": "b",
          "basis": "causal", "evidence_ref": "log.txt:10-11"}],
    ))
    assert report["summary"]["timestamp_conflict_count"] == 1
    assert report["summary"]["temporally_consistent"] is False
    assert report["timestamp_conflicts"] == ["c1"]
    assert report["constraints"][0]["timestamp_assessment"] == "timestamp_contradicted"


def test_overlapping_intervals_do_not_create_a_false_conflict():
    report = audit_timeline(case(
        [
            {"event_id": "a", "format": "unix_s", "raw_value": "10", "actual_resolution_ns": "3000000000", "clock_domain": "clock-a"},
            {"event_id": "b", "format": "unix_s", "raw_value": "11", "actual_resolution_ns": "3000000000", "clock_domain": "clock-a"},
        ],
        [{"constraint_id": "c1", "before": "a", "after": "b",
          "basis": "explicit", "evidence_ref": "database sequence"}],
    ))
    assert report["constraints"][0]["timestamp_assessment"] == "intervals_overlap"
    assert report["summary"]["temporally_consistent"] is None
    assert report["summary"]["consistency_status"] == "indeterminate"


def test_cycle_in_declared_constraints_is_detected():
    report = audit_timeline(case(
        [event("a", 1000), event("b", 2000), event("c", 3000)],
        [
            {"constraint_id": "ab", "before": "a", "after": "b", "evidence_ref": "x:1"},
            {"constraint_id": "bc", "before": "b", "after": "c", "evidence_ref": "x:2"},
            {"constraint_id": "ca", "before": "c", "after": "a", "evidence_ref": "x:3"},
        ],
    ))
    assert report["summary"]["constraint_cycle_detected"] is True
    assert report["summary"]["temporally_consistent"] is False
    assert report["constraint_cycle"][0] == report["constraint_cycle"][-1]
    assert report["topological_layers"] is None


def test_unresolved_timestamp_does_not_erase_explicit_constraint():
    report = audit_timeline(case(
        [
            {"event_id": "a", "format": "unknown", "raw_value": "bad", "clock_domain": "clock-a"},
            event("b", 2000),
        ],
        [{"constraint_id": "ab", "before": "a", "after": "b", "evidence_ref": "source:3"}],
    ))
    assert report["constraints"][0]["timestamp_assessment"] == "timestamp_unresolved"
    assert report["summary"]["unresolved_timestamp_count"] == 1
    assert report["summary"]["temporally_consistent"] is None
    assert report["summary"]["consistency_status"] == "indeterminate"


@pytest.mark.parametrize("payload, message", [
    ({"schema_version": "2.0", "events": []}, "schema_version"),
    ({"schema_version": "3.0", "events": "not-an-array"}, "events must be an array"),
    (case([event("a", 1), event("a", 2)]), "duplicate event_id"),
    (case([event("a", 1, "host", 1), event("b", 2, "host", 1)]), "duplicate sequence"),
    (case([event("a", 1, None, 1)]), "sequence but no source_id"),
    (case([event("a", 1)], [{"constraint_id": "x", "before": "a", "after": "missing", "evidence_ref": "x"}]), "unknown event"),
    (case([event("a", 1)], [{"constraint_id": "x", "before": "a", "after": "a", "evidence_ref": "x"}]), "itself"),
])
def test_invalid_cases_are_rejected(payload, message):
    with pytest.raises(ValueError, match=message):
        audit_timeline(payload)


def test_declared_constraint_requires_evidence_reference():
    with pytest.raises(ValueError, match="evidence_ref"):
        audit_timeline(case(
            [event("a", 1), event("b", 2)],
            [{"constraint_id": "ab", "before": "a", "after": "b"}],
        ))


def test_report_is_deterministic():
    payload = case([event("a", 1000, "host", 1), event("b", 2000, "host", 2)])
    first = json.dumps(audit_timeline(payload), sort_keys=True)
    second = json.dumps(audit_timeline(payload), sort_keys=True)
    assert first == second



def test_no_constraints_is_indeterminate_not_a_clean_bill_of_health():
    report = audit_timeline(case([event("a", 1000), event("b", 2000)]))
    assert report["summary"]["constraint_count"] == 0
    assert report["summary"]["consistency_status"] == "indeterminate"
    assert report["summary"]["temporally_consistent"] is None


def test_audit_cli_writes_report_atomically(tmp_path):
    from verity.cli import main

    source = tmp_path / "case.json"
    destination = tmp_path / "nested" / "report.json"
    source.write_text(json.dumps(case([
        event("a", 1000, "host", 1),
        event("b", 2000, "host", 2),
    ])), encoding="utf-8")

    assert main(["audit", str(source), "-o", str(destination)]) == 0
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["summary"]["consistency_status"] == "consistent"
    assert report["summary"]["temporally_consistent"] is True


def test_audit_cli_rejects_input_output_collision(tmp_path):
    from verity.cli import main

    source = tmp_path / "case.json"
    source.write_text(json.dumps(case([event("a", 1000)])), encoding="utf-8")
    assert main(["audit", str(source), "-o", str(source)]) == 2


def test_bundled_v3_example_is_a_consistent_case():
    from pathlib import Path

    example_path = Path(__file__).parents[1] / "examples" / "v3_case.json"
    payload = json.loads(example_path.read_text(encoding="utf-8"))
    report = audit_timeline(payload)
    assert report["summary"]["event_count"] == 3
    assert report["summary"]["constraint_count"] == 3
    assert report["summary"]["consistency_status"] == "consistent"
    assert report["summary"]["timestamp_conflict_count"] == 0


def test_report_preserves_original_source_record_fields():
    source = event("a", 1000, "host-a", 7)
    source["artifact"] = {"path": "evidence/auth.log", "line": 42}
    report = audit_timeline(case([source]))
    assert report["events"][0]["raw_value"] == "1000"
    assert report["events"][0]["source_record"]["artifact"] == {
        "path": "evidence/auth.log", "line": 42
    }


def test_different_or_missing_clock_domains_are_not_compared():
    report = audit_timeline(case(
        [event("a", 3000, clock_domain="host-a-clock"),
         event("b", 1000, clock_domain="host-b-clock")],
        [{"constraint_id": "ab", "before": "a", "after": "b", "evidence_ref": "case:1"}],
    ))
    assert report["constraints"][0]["timestamp_assessment"] == "clock_domain_unaligned"
    assert report["summary"]["clock_domain_unaligned_constraint_count"] == 1
    assert report["summary"]["consistency_status"] == "indeterminate"
    assert report["summary"]["timestamp_conflict_count"] == 0


def test_missing_clock_domain_does_not_silently_assume_utc_clocks_are_synchronized():
    report = audit_timeline(case(
        [{"event_id": "a", "format": "unix_ms", "raw_value": "3000"},
         {"event_id": "b", "format": "unix_ms", "raw_value": "1000"}],
        [{"constraint_id": "ab", "before": "a", "after": "b", "evidence_ref": "case:1"}],
    ))
    assert report["constraints"][0]["timestamp_assessment"] == "clock_domain_unaligned"
    assert report["summary"]["temporally_consistent"] is None


def test_topological_layers_preserve_partial_order_and_input_order():
    report = audit_timeline(case(
        [event("a", 1000), event("b", 2000), event("c", 3000), event("d", 4000)],
        [
            {"constraint_id": "ac", "before": "a", "after": "c", "evidence_ref": "x:1"},
            {"constraint_id": "bc", "before": "b", "after": "c", "evidence_ref": "x:2"},
            {"constraint_id": "cd", "before": "c", "after": "d", "evidence_ref": "x:3"},
        ],
    ))
    assert report["topological_layers"] == [["a", "b"], ["c"], ["d"]]


def test_duplicate_declared_edges_do_not_inflate_topological_indegree():
    report = audit_timeline(case(
        [event("a", 1000), event("b", 2000)],
        [
            {"constraint_id": "ab-1", "before": "a", "after": "b", "evidence_ref": "x:1"},
            {"constraint_id": "ab-2", "before": "a", "after": "b", "evidence_ref": "x:2"},
        ],
    ))
    assert report["topological_layers"] == [["a"], ["b"]]
    assert report["summary"]["constraint_count"] == 2
