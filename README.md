# VERITY

**Forensically conservative timestamp normalization and temporal consistency auditing**

VERITY decodes explicitly declared timestamp formats, maps source timestamps to closed intervals on a UTC nanosecond timeline, and compares those intervals without inventing an event order. V3 adds an evidence-backed temporal consistency audit for declared event-order constraints.

> VERITY normalizes timestamp representations and checks supplied temporal constraints. It does not establish that evidence is authentic, complete, accurate, or admissible.

## See a V3 contradiction

This small case declares that event `login` happened before event `file-write`,
but gives both events the same clock domain and timestamps that place
`file-write` one second earlier. The timestamp intervals therefore contradict
the declared constraint.

```bash
verity audit examples/v3_contradiction_case.json -o /tmp/verity-contradiction.json
```

Expected assessment for constraint `login-before-write`:
`timestamp_contradicted`. This is an inconsistency indicator for analyst
review, not proof of tampering. The example is a deliberately constructed
demonstration input, not evidence from a real incident.

<p align="center">
  <img src="docs/images/verity-temporal-model.svg" alt="VERITY preserves timestamp precision as closed intervals, compares only aligned clock domains, and assesses supplied ordering constraints without forcing ambiguous order" width="100%">
</p>

## Versions

- **V1:** Core timestamp decoding, closed-interval normalization, and conservative temporal comparison.
- **V2:** Strict models, explicit Unix epoch units, offset-aware RFC 3339 input, CSV/JSON/JSONL interchange, batch normalization, filters, and safer output handling. V2 semantics remain unchanged.
- **V3:** Temporal consistency auditing across structured event records, evidence-referenced ordering constraints, declared per-source sequence numbers, timestamp contradiction checks, cycle detection, and topological layers.

## Core timestamp model

For a source point p and effective resolution r, VERITY constructs the closed interval:

[p, p + r - 1]

For intervals A=[a1,a2] and B=[b1,b2], A precedes B only when a2 <= b1. If neither interval precedes the other, their order is undetermined. VERITY never forces overlapping intervals into a total order.

The default target domain is signed 64-bit POSIX UTC nanoseconds. Out-of-domain intervals are unresolved; endpoints are never clamped. Leap seconds are outside the POSIX timescale used here.

## Installation

- Python 3.10 or newer
- dfDateTime for APFS and FILETIME decoder validation

~~~bash
python -m pip install .
python -m pip install '.[test]'
python -m pytest
python -m pytest --cov=verity --cov-report=term-missing
~~~

## V2 timestamp formats

V2 supports APFS, NTFS FILETIME, exFAT, Discord Snowflake, explicitly declared Unix epoch seconds/milliseconds/microseconds/nanoseconds, and offset-aware RFC 3339 / ISO 8601.

Format names and units are explicit. VERITY does not guess a unit from numeric magnitude, a timezone from the host machine, clock accuracy, or drift. See [docs/FORMAT_REFERENCE.md](docs/FORMAT_REFERENCE.md) for decoder contracts and required source metadata.

## V2 normalization CLI

The original V2 command remains available:

~~~bash
verity examples/input.csv -o normalized.csv -c comparisons.csv
verity examples/input.json -o normalized.json -c comparisons.json
verity examples/input.jsonl -o normalized.jsonl -c comparisons.jsonl
~~~

CSV, JSON, and JSONL input/output are supported. Output formats are inferred independently from each destination extension. See [docs/V2_DESIGN.md](docs/V2_DESIGN.md) for the frozen V2 design and boundaries.

## V3 temporal consistency audit

V3 consumes a structured JSON case containing timestamped events and evidence-referenced ordering constraints. It does not parse raw disk images, event logs, or application databases.

~~~bash
verity audit examples/v3_case.json -o audit-report.json
~~~

An event contains the V2 timestamp fields and may include source_id, clock_domain, and sequence. Unique, non-negative sequence values from the same declared source create constraints between adjacent sequence values. Timestamp intervals are compared only when both events declare the same clock_domain; UTC normalization alone does not establish that separate clocks are synchronized. Analyst-supplied constraints require a unique constraint_id, before and after event IDs, a basis, and a non-empty evidence_ref.

For each constraint, V3 reports one of five timestamp assessments:

- timestamp_supported: the first interval ends at or before the second interval starts.
- timestamp_contradicted: the second interval ends at or before the first interval starts.
- intervals_overlap: timestamps neither prove nor disprove the declared order.
- timestamp_unresolved: at least one event timestamp could not be normalized.
- clock_domain_unaligned: both timestamps may be normalized, but the events do not declare the same non-empty clock_domain, so their wall-clock intervals are not compared.

If a timestamp is unresolved, V3 reports timestamp_unresolved. Otherwise, absent or different clock_domain values produce clock_domain_unaligned. Neither case is treated as timestamp support or contradiction.

Analyst-supplied constraints must include an evidence_ref chosen by the analyst. For constraints derived from per-source sequence values, VERITY generates an evidence_ref from the declared source_id and adjacent sequence numbers (for example, source_id=host-a; sequence=10,11). This generated reference documents the metadata used to derive the ordering; it is not a path, locator, or proof of an external evidence artifact.

V3 also detects cycles in the supplied constraint graph and emits topological layers when the graph is acyclic. Reports retain each original source record and raw timestamp value. Overlap is not a conflict; where evidence is incomplete or ambiguous, the overall result is indeterminate. A contradiction or cycle is an inconsistency indicator, not proof of tampering.

See [docs/V3_DESIGN.md](docs/V3_DESIGN.md) and [examples/v3_case.json](examples/v3_case.json) for the V3 schema and semantics.

## Python API

~~~python
from verity import audit_timeline, decode_timestamp, normalize_timestamp

decoded = decode_timestamp({
    "event_id": "event-1",
    "format": "unix_ms",
    "raw_value": "1704067200000",
})
interval = normalize_timestamp(
    decoded.point_ns,
    decoded.storage_granularity_ns,
    actual_resolution_ns=decoded.actual_resolution_ns,
)

# V3 accepts a decoded JSON case object.
report = audit_timeline({
    "schema_version": "3.0",
    "events": [
        {"event_id": "a", "format": "unix_ms", "raw_value": "1704067200000", "clock_domain": "host-clock"},
        {"event_id": "b", "format": "unix_ms", "raw_value": "1704067201000", "clock_domain": "host-clock"}
    ],
    "constraints": [
        {"constraint_id": "a-before-b", "before": "a", "after": "b",
         "basis": "explicit", "evidence_ref": "case-notes.txt:4"}
    ]
})
~~~

V1 public imports and the legacy three-argument CSV helper remain available.

## Boundaries

- VERITY does not acquire or parse disk images, filesystem journals, event logs, or application databases.
- It does not infer timestamp units, source formats, timezone offsets, DST rules, clock accuracy, clock skew, or drift.
- A normalized interval is not proof that the source clock was correct.
- V3 checks only the constraints supplied by the analyst or derived from explicit per-source sequence values.
- V3 does not prove evidence authenticity, completeness, or admissibility.
- V2 all-pairs comparison output is quadratic and held in memory; V3 case auditing is also currently in-memory.


## Dependency boundary and project contribution

VERITY declares `dfDateTime` as a runtime dependency and documents it for
APFS and FILETIME timestamp handling. The dependency is not presented as
original VERITY code. VERITY's project-level work is the surrounding
forensic contract: explicit format and unit selection, source metadata
validation, conversion into closed UTC nanosecond intervals, conservative
interval comparison, CSV/JSON/JSONL workflows, and the V3 evidence-referenced
constraint audit with clock-domain gating, contradiction assessment, cycle
witnesses and topological layers. These are the behaviors implemented and
tested by this repository; the README does not claim authorship of the
dependency's underlying timestamp decoders.

## Research context

VERITY is informed by research on forensically sound timestamp normalization, implicit timing information, time anchors, and timestamp structures. These areas have prior published work; VERITY does not claim that partial-order timelines or temporal consistency checking are novel.

See [docs/V3_DESIGN.md](docs/V3_DESIGN.md) for the research references and the explicit scope boundaries.

## License

MIT. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
