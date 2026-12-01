# Changelog

All notable changes to VERITY are documented here.

## [3.0.0] - 2026-12-01

### Added
- Evidence-backed temporal consistency auditing for structured JSON cases.
- Per-source sequence constraints derived only from explicitly supplied, unique sequence numbers.
- Timestamp assessments for declared ordering constraints: supported, contradicted, overlapping, unresolved, or unaligned across clock domains.
- Explicit clock-domain matching before comparing normalized timestamps, avoiding assumptions that separately normalized clocks are synchronized.
- Preservation of original event records and raw timestamp values in audit reports.
- Directed constraint graph cycle detection with a concrete cycle witness.
- Deterministic topological layers for acyclic constraint graphs.
- JSON audit reports with evidence references, explanations, summary counts, and conservative interpretation.
- New CLI command: verity audit.

### Preserved
- V1 public imports and the legacy three-argument CSV helper.
- V2 timestamp decoders, interval normalization, weak-precedence semantics, CSV/JSON/JSONL batch pipeline, and existing CLI invocation.
- Overlapping timestamp intervals remain unordered; V3 does not force a total event order.

### Boundaries
- V3 consumes structured event records; it does not acquire or parse disk images, file systems, event logs, or application databases.
- It does not estimate clock skew or drift, and a detected inconsistency is not proof of timestamp tampering.
- V3 makes no claim of academic novelty for partial-order timelines, time anchors, or temporal consistency analysis.

## [2.0.0] - 2026-12-01

### Added
- Strict integer validation for timestamp points, resolutions, and interval endpoints.
- Immutable defensive copies of decoded source metadata.
- Explicit time-domain model for the signed 64-bit POSIX UTC nanosecond target.
- Explicit Unix epoch seconds, milliseconds, microseconds, and nanoseconds decoders.
- Offset-aware RFC 3339/ISO 8601 decoding with up to nine fractional digits.
- JSON and JSONL input/output with a versioned JSON envelope.
- Batch normalization pipeline, explicit source-column mappings, and event/time-range comparison filters.
- Structured JSON metadata preservation in normalized JSON output.
- Staged output writes and input/output path collision protection.
- Expanded tests for V2 models, formats, and interchange.

### Changed
- FILETIME zero is valid at the encoding level; field-specific unset semantics require explicit zero_is_unset metadata.
- CLI supports CSV, JSON, and JSONL input and output.
- Package version is 2.0.0.

### Preserved
- V1 public imports and the original three-argument CSV helper remain available.
- Closed interval normalization and weak-precedence semantics remain unchanged.

### V2 final maintenance
- Normalized and comparison output formats are inferred independently from their destination paths and can be overridden independently.
- The legacy CSV helper delegates to the V2 pipeline and inherits its path-collision protection and staged writes.
- The V2 design document records the implemented architecture and freeze policy.
- Added focused regression tests and a dependency-free pairwise comparison benchmark.
- Documented the in-memory batch model and quadratic all-pairs growth.

**Freeze policy:** V2 is feature-frozen. No additional feature or scope expansion is planned for the 2.0.x line.
