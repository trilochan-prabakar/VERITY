# VERITY V3 — Temporal Consistency Audit

**Version line:** 3.0.0  
**Status:** Initial V3 implementation  
**Scope:** Evidence-backed temporal constraint auditing over explicitly supplied event records

## 1. Purpose

VERITY V3 adds a temporal consistency audit on top of the V2 timestamp normalization model. It does not attempt to become a disk-image parser, log collector, general-purpose super-timeline platform, or collaborative investigation UI.

V2 remains available and its normalization and comparison semantics are unchanged. V3 introduces a separate JSON case format and an explainable audit report.

## 2. What V3 does

V3 accepts events containing the V2 timestamp fields (event_id, format, raw_value, and optional decoder metadata), plus optional source_id, clock_domain, and sequence fields. It also accepts explicitly declared ordering constraints between events.

The audit performs five tasks:

1. Normalize each event with the existing V2 decoder and closed-interval model.
2. Convert adjacent, unique sequence values from the same declared source into ordering constraints.
3. Assess each declared or sequence-derived constraint against the two normalized timestamp intervals.
4. Compare timestamp intervals only when both events explicitly declare the same non-empty clock_domain.
5. Detect cycles in the combined constraint graph and produce topological layers when the graph is acyclic.

Each analyst-declared constraint must include a non-empty evidence_ref. That value is supplied by the analyst and should identify the supporting source material as precisely as the case permits (for example, a filename and line or record range). VERITY validates that the field is present; it does not verify that the referenced artifact exists or that the reference substantiates the constraint.

For sequence-derived constraints, VERITY generates an evidence_ref from the declared source_id and the adjacent sequence values (for example, source_id=host-a; sequence=10,11). This is a traceable description of the input metadata from which the edge was derived, not an external artifact path or independently verified evidence citation. The generated constraint is marked with origin=derived_from_declared_sequence.

## 3. Conservative semantics

For a declared or sequence-derived constraint A before B:

- **timestamp_supported:** A's interval ends at or before B's interval starts.
- **timestamp_contradicted:** B's interval ends at or before A's interval starts.
- **intervals_overlap:** the intervals overlap; timestamps neither prove nor disprove the declared relation.
- **timestamp_unresolved:** at least one event timestamp could not be normalized.
- **clock_domain_unaligned:** both timestamps are normalized, but one or both events lack a clock_domain, or the declared clock_domain values differ. The wall-clock intervals are not compared.

Assessment precedence follows the implementation: if either timestamp is unresolved, the result is timestamp_unresolved. Otherwise, missing or different clock domains produce clock_domain_unaligned. Only events with valid intervals and the same non-empty clock_domain can receive timestamp_supported, timestamp_contradicted, or intervals_overlap.

An overlap is not a conflict. A sequence or causal constraint does not rewrite timestamp values. V3 does not infer event order from file position, event IDs, lexical sorting, or wall-clock assumptions.

A graph cycle means the supplied ordering constraints are mutually inconsistent. A timestamp contradiction means a supplied ordering constraint conflicts with the normalized timestamp intervals. Neither result proves deliberate tampering; both require analyst interpretation.

## 4. Input schema

V3 accepts JSON with schema_version 3.0:

~~~json
{
  "schema_version": "3.0",
  "events": [
    {"event_id": "login", "format": "unix_ms", "raw_value": "1704067200000",
     "source_id": "host-a", "clock_domain": "host-a-clock", "sequence": 10},
    {"event_id": "file-write", "format": "rfc3339",
     "raw_value": "2024-01-01T00:00:03Z",
     "source_id": "host-a", "clock_domain": "host-a-clock", "sequence": 11}
  ],
  "constraints": [
    {"constraint_id": "login-before-write", "before": "login",
     "after": "file-write", "basis": "causal",
     "evidence_ref": "case-notes.txt:12-15"}
  ]
}
~~~

Supported declared constraint bases are explicit, causal, and log_position. Each declared constraint requires a unique constraint_id, known before and after event IDs, and a non-empty evidence_ref.

When both source_id and sequence are supplied, sequence values must be non-negative integers and unique within that source. V3 creates constraints between adjacent sequence values for each source. A sequence number without a source ID is rejected. A source ID without a sequence number is allowed and creates no ordering assertion. The optional clock_domain identifies a clock whose readings may be compared with other events carrying the same exact domain identifier. V3 never assumes that UTC normalization means two different source clocks are synchronized. Missing or different clock_domain values leave timestamp assessment indeterminate (unless a timestamp is unresolved, which is reported separately as timestamp_unresolved).

## 5. Output

The JSON report contains:

- original source records and raw timestamp values, alongside normalized intervals and per-event validation explanations;
- all declared and sequence-derived constraints with their evidence references;
- timestamp assessment and explanation for every constraint;
- a list of timestamp-conflicting constraint IDs;
- a cycle witness when the constraint graph is cyclic;
- topological layers when the graph is acyclic;
- summary counts and a conservative interpretation statement.

For analyst-declared constraints, the evidence reference is the analyst-supplied value. For sequence-derived constraints, it is the generated source-and-sequence metadata description described above; it must not be interpreted as a reference to an external evidence artifact.

A report with no detected conflict is not proof that the evidence is complete, the source clocks are accurate, the constraints are complete, or the evidence is authentic. When no constraints exist, or when a relevant interval overlaps or is unresolved, or when clock domains are unaligned, the overall consistency status is indeterminate rather than a clean bill of health.

## 6. CLI

~~~bash
verity audit examples/v3_case.json -o audit-report.json
~~~

The original V2 command remains unchanged:

~~~bash
verity examples/input.csv -o normalized.csv -c comparisons.csv
~~~

## 7. Boundaries and known limitations

- V3 consumes structured event records; it does not acquire or parse disk images, file systems, event logs, or application databases.
- Ordering constraints are supplied by the analyst or derived only from explicit per-source sequence numbers.
- Sequence values are assumed to be comparable within one declared source. V3 does not infer that sequence numbers from different sources are comparable.
- Timestamp intervals are compared only within the same explicitly declared clock_domain; this does not establish clock accuracy or eliminate clock changes.
- The current implementation is an in-memory case audit.
- Cycle detection identifies a cycle witness, not every independent cycle.
- Timestamp contradictions and graph cycles are indicators of inconsistency, not proof of timestamp manipulation or malicious activity.
- V3 does not estimate clock skew, clock drift, or clock accuracy.

## 8. Research context

The design is informed by existing work on implicit timing information and partial-order forensic timelines, time-anchor-based clock interpretation, formal timestamp normalization, and timestamp structures. These works establish that the general research areas are not new. VERITY V3 therefore makes no claim that partial-order timelines, time anchors, timestamp-structure analysis, or temporal consistency checking are themselves novel.

- Dreier et al., [Beyond timestamps: Integrating implicit timing information into digital forensic timelines](https://doi.org/10.1016/j.fsidi.2024.301755).
- Vanini et al., [Was the clock correct? Exploring timestamp interpretation through time anchors for digital forensic event reconstruction](https://doi.org/10.1016/j.fsidi.2024.301759).
- Hornung et al., [A Formal Model for Forensically Sound Timestamp Normalization](https://doi.org/10.4230/OASIcs.TIME.2026.10).
- [Connecting File Timestamps: A Formal Approach](https://doi.org/10.1145/3785318.3785319).
- [Plaso](https://github.com/log2timeline/plaso) and [Timesketch](https://github.com/google/timesketch) are established tools in the adjacent timeline ecosystem.

V3's engineering contribution is a small, deterministic, evidence-referenced audit workflow that preserves VERITY's interval semantics while checking analyst-supplied and source-sequence constraints. This is a project-scope description, not a claim of academic novelty.
