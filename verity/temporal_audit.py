"""Evidence-backed temporal constraint auditing for VERITY V3.

V3 keeps timestamp normalization separate from assertions about event order.
Only explicit, evidence-referenced constraints and declared per-source sequence
numbers create graph edges. Timestamp intervals can support, contradict, or
leave those edges unresolved; overlap never creates an ordering edge.
"""
from collections import defaultdict
from typing import Any

from verity.normalization import format_utc_ns
from verity.validation import validate_row

SCHEMA_VERSION = "3.0"
ALLOWED_BASES = {"explicit", "causal", "log_position"}


def _non_empty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def _validate_event(event: Any, number: int) -> tuple[dict[str, str], str | None, str | None, int | None]:
    if not isinstance(event, dict):
        raise ValueError(f"event {number} must be a JSON object")
    row = {}
    for key, value in event.items():
        row[str(key)] = "" if value is None else str(value)
    if not isinstance(event.get("event_id"), str):
        raise ValueError(f"event {number} event_id must be a string")
    event_id = _non_empty_string(event.get("event_id"), f"event {number} event_id")
    row["event_id"] = event_id
    raw_source_id = event.get("source_id")
    if raw_source_id is not None and not isinstance(raw_source_id, str):
        raise ValueError(f"event '{event_id}' source_id must be a string")
    source_id = (raw_source_id or "").strip() or None
    raw_clock_domain = event.get("clock_domain")
    if raw_clock_domain is not None and not isinstance(raw_clock_domain, str):
        raise ValueError(f"event '{event_id}' clock_domain must be a string")
    clock_domain = (raw_clock_domain or "").strip() or None
    raw_sequence = row.get("sequence", "").strip()
    sequence = None
    if raw_sequence:
        if source_id is None:
            raise ValueError(f"event '{event_id}' has sequence but no source_id")
        try:
            sequence = int(raw_sequence, 10)
        except ValueError:
            raise ValueError(f"event '{event_id}' sequence must be a non-negative integer") from None
        if sequence < 0 or isinstance(event.get("sequence"), bool):
            raise ValueError(f"event '{event_id}' sequence must be a non-negative integer")
    return row, source_id, clock_domain, sequence


def _validate_constraints(items: Any, event_ids: set[str]) -> list[dict[str, str]]:
    if items is None:
        items = []
    if not isinstance(items, list):
        raise ValueError("constraints must be an array")
    output = []
    seen = set()
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"constraint {number} must be a JSON object")
        constraint_id = _non_empty_string(item.get("constraint_id"), f"constraint {number} constraint_id")
        if constraint_id in seen:
            raise ValueError(f"duplicate constraint_id: {constraint_id}")
        seen.add(constraint_id)
        before = _non_empty_string(item.get("before"), f"constraint '{constraint_id}' before")
        after = _non_empty_string(item.get("after"), f"constraint '{constraint_id}' after")
        if before not in event_ids or after not in event_ids:
            raise ValueError(f"constraint '{constraint_id}' references an unknown event")
        if before == after:
            raise ValueError(f"constraint '{constraint_id}' cannot order an event before itself")
        basis = item.get("basis", "explicit")
        if not isinstance(basis, str) or basis not in ALLOWED_BASES:
            raise ValueError(
                f"constraint '{constraint_id}' basis must be one of: "
                + ", ".join(sorted(ALLOWED_BASES))
            )
        evidence_ref = _non_empty_string(
            item.get("evidence_ref"), f"constraint '{constraint_id}' evidence_ref"
        )
        output.append({
            "constraint_id": constraint_id,
            "before": before,
            "after": after,
            "basis": basis,
            "evidence_ref": evidence_ref,
            "origin": "declared",
        })
    return output


def _sequence_constraints(source_sequences: list[tuple[str, str, int]]) -> list[dict[str, str]]:
    grouped: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for event_id, source_id, sequence in source_sequences:
        grouped[source_id].append((sequence, event_id))
    generated = []
    for source_id in sorted(grouped):
        ordered = sorted(grouped[source_id])
        for (seq_a, event_a), (seq_b, event_b) in zip(ordered, ordered[1:]):
            generated.append({
                "constraint_id": f"source-sequence:{source_id}:{seq_a}->{seq_b}",
                "before": event_a,
                "after": event_b,
                "basis": "source_sequence",
                "evidence_ref": f"source_id={source_id}; sequence={seq_a},{seq_b}",
                "origin": "derived_from_declared_sequence",
            })
    return generated


def _find_cycle(nodes: list[str], adjacency: dict[str, list[str]]) -> list[str] | None:
    visited: set[str] = set()
    for start in nodes:
        if start in visited:
            continue
        path: list[str] = [start]
        path_index = {start: 0}
        stack = [(start, iter(adjacency[start]))]
        visited.add(start)
        while stack:
            node, neighbours = stack[-1]
            try:
                neighbour = next(neighbours)
            except StopIteration:
                stack.pop()
                path_index.pop(node, None)
                path.pop()
                continue
            if neighbour in path_index:
                return path[path_index[neighbour]:] + [neighbour]
            if neighbour not in visited:
                visited.add(neighbour)
                path_index[neighbour] = len(path)
                path.append(neighbour)
                stack.append((neighbour, iter(adjacency[neighbour])))
    return None


def _topological_layers(nodes: list[str], constraints: list[dict[str, str]]) -> list[list[str]] | None:
    adjacency: dict[str, set[str]] = {node: set() for node in nodes}
    indegree = {node: 0 for node in nodes}
    node_order = {node: index for index, node in enumerate(nodes)}
    for constraint in constraints:
        before, after = constraint["before"], constraint["after"]
        if after not in adjacency[before]:
            adjacency[before].add(after)
            indegree[after] += 1
    ready = [node for node in nodes if indegree[node] == 0]
    layers = []
    processed = 0
    while ready:
        layer = ready
        layers.append(layer)
        next_ready = []
        for node in layer:
            processed += 1
            for neighbour in adjacency[node]:
                indegree[neighbour] -= 1
                if indegree[neighbour] == 0:
                    next_ready.append(neighbour)
        ready = sorted(next_ready, key=node_order.__getitem__)
    return layers if processed == len(nodes) else None


def audit_timeline(payload: Any) -> dict[str, Any]:
    """Audit a V3 JSON case and return a deterministic, explainable report."""
    if not isinstance(payload, dict):
        raise ValueError("case document must be a JSON object")
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be '{SCHEMA_VERSION}'")
    raw_events = payload.get("events")
    if not isinstance(raw_events, list):
        raise ValueError("events must be an array")

    events: list[dict[str, Any]] = []
    intervals = {}
    clock_domains = {}
    source_sequences = []
    seen_event_ids = set()
    for number, raw_event in enumerate(raw_events, 1):
        row, source_id, clock_domain, sequence = _validate_event(raw_event, number)
        event_id = row["event_id"]
        if event_id in seen_event_ids:
            raise ValueError(f"duplicate event_id: {event_id}")
        seen_event_ids.add(event_id)
        result = validate_row(row)
        interval = result.interval
        events.append({
            "event_id": event_id,
            "format": row.get("format"),
            "raw_value": row.get("raw_value"),
            "source_id": source_id,
            "clock_domain": clock_domain,
            "sequence": sequence,
            "source_record": dict(raw_event),
            "timestamp_status": result.status,
            "normalized_start_utc": format_utc_ns(interval.start_ns) if interval else None,
            "normalized_end_utc": format_utc_ns(interval.end_ns) if interval else None,
            "timestamp_explanation": result.explanation,
        })
        intervals[event_id] = interval
        clock_domains[event_id] = clock_domain
        if source_id is not None and sequence is not None:
            source_sequences.append((event_id, source_id, sequence))

    by_source: dict[str, set[int]] = defaultdict(set)
    for event_id, source_id, sequence in source_sequences:
        if sequence in by_source[source_id]:
            raise ValueError(f"duplicate sequence {sequence} for source_id '{source_id}'")
        by_source[source_id].add(sequence)

    declared = _validate_constraints(payload.get("constraints", []), seen_event_ids)
    generated = _sequence_constraints(source_sequences)
    all_ids = {item["constraint_id"] for item in declared}
    for item in generated:
        if item["constraint_id"] in all_ids:
            raise ValueError(f"generated constraint_id collision: {item['constraint_id']}")
        all_ids.add(item["constraint_id"])
    constraints = declared + generated

    nodes = [event["event_id"] for event in events]
    adjacency: dict[str, list[str]] = {node: [] for node in nodes}
    assessments = []
    for constraint in constraints:
        before, after = constraint["before"], constraint["after"]
        adjacency[before].append(after)
        first, second = intervals[before], intervals[after]
        first_domain = clock_domains[before]
        second_domain = clock_domains[after]
        if first is None or second is None:
            assessment = "timestamp_unresolved"
            explanation = "At least one timestamp could not be normalized; the declared order cannot be assessed from timestamps."
        elif not first_domain or not second_domain or first_domain != second_domain:
            assessment = "clock_domain_unaligned"
            explanation = "The events do not declare the same clock_domain; normalized wall-clock values are not compared across unaligned clocks."
        elif first.end_ns <= second.start_ns:
            assessment = "timestamp_supported"
            explanation = "The first event's interval ends at or before the second event's interval starts."
        elif second.end_ns <= first.start_ns:
            assessment = "timestamp_contradicted"
            explanation = "The second event's interval ends at or before the first event's interval starts; this conflicts with the declared order."
        else:
            assessment = "intervals_overlap"
            explanation = "The intervals overlap; timestamps neither establish nor contradict the declared order."
        assessments.append({**constraint, "timestamp_assessment": assessment, "explanation": explanation})

    for values in adjacency.values():
        values.sort()
    cycle = _find_cycle(nodes, adjacency)
    layers = _topological_layers(nodes, constraints)
    conflicts = [item for item in assessments if item["timestamp_assessment"] == "timestamp_contradicted"]
    unresolved = [event["event_id"] for event in events if event["timestamp_status"] != "valid"]
    overlapping_count = sum(x["timestamp_assessment"] == "intervals_overlap" for x in assessments)
    unresolved_constraint_count = sum(x["timestamp_assessment"] == "timestamp_unresolved" for x in assessments)
    unaligned_constraint_count = sum(x["timestamp_assessment"] == "clock_domain_unaligned" for x in assessments)
    if conflicts or cycle is not None:
        consistency_status = "inconsistent"
    elif overlapping_count or unresolved_constraint_count or unaligned_constraint_count or unresolved or not constraints:
        consistency_status = "indeterminate"
    else:
        consistency_status = "consistent"
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "VERITY",
        "report_type": "temporal_consistency_audit",
        "summary": {
            "event_count": len(events),
            "valid_timestamp_count": len(events) - len(unresolved),
            "unresolved_timestamp_count": len(unresolved),
            "constraint_count": len(constraints),
            "timestamp_supported_constraint_count": sum(x["timestamp_assessment"] == "timestamp_supported" for x in assessments),
            "overlapping_constraint_count": overlapping_count,
            "timestamp_unresolved_constraint_count": unresolved_constraint_count,
            "clock_domain_unaligned_constraint_count": unaligned_constraint_count,
            "timestamp_conflict_count": len(conflicts),
            "constraint_cycle_detected": cycle is not None,
            "consistency_status": consistency_status,
            "temporally_consistent": True if consistency_status == "consistent" else False if consistency_status == "inconsistent" else None,
        },
        "events": events,
        "constraints": assessments,
        "timestamp_conflicts": [item["constraint_id"] for item in conflicts],
        "constraint_cycle": cycle,
        "topological_layers": layers,
        "interpretation": (
            "A consistent result means no contradiction was found among the supplied constraints and normalized intervals. "
            "It does not prove that the constraints are complete, that source clocks are accurate, or that evidence is authentic."
        ),
    }


__all__ = ["SCHEMA_VERSION", "audit_timeline"]
