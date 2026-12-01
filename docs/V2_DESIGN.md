# VERITY V2 — Repository Audit, Scope and Implementation Specification

**Status:** V2 implementation baseline; implementation and verification tracked on this branch  
**Baseline:** V1.0.0 on `main`  
**Development branch:** `v2-development`  
**Policy:** V1 remains frozen. V2 implementation is isolated to this branch; no release or merge to main is implied.

## 1. Executive assessment

VERITY V1 is a deliberately small Python library and CLI that decodes four timestamp encodings, represents each decoded timestamp as a closed interval on a signed 64-bit UTC nanosecond axis, and compares intervals using weak precedence. Its strongest design decision is that overlapping intervals remain unordered rather than being forced into a chronological sequence.

V1 already has a useful foundation: immutable result dataclasses, integer arithmetic for epoch conversion, explicit range checks, exFAT offset handling, source metadata retention, unresolved-row explanations, CSV provenance preservation, collision-safe derived column names, a public Python API, and a Python 3.10–3.13 CI matrix.

V2 should deepen the engine rather than turn VERITY into a general forensic suite. The most important work is not adding dozens of encodings. It is making source semantics explicit, tightening type and domain invariants, improving batch I/O and query capabilities, and providing a stable, documented API and output contract.

## 2. Repository baseline inspected

Repository: https://github.com/trilochan-prabakar/VERITY

Default branch: `main`. The supplied V1 baseline commit exists:
`a9564063b848a1eabe66d9c6c042be76eb3256df`.

The live files inspected include:

- `README.md`, `pyproject.toml`, `.gitignore`, `THIRD_PARTY_NOTICES.md`
- `verity/__init__.py`, `verity/models.py`, `verity/formats.py`
- `verity/normalization.py`, `verity/validation.py`, `verity/cli.py`
- `tests/test_formats.py`, `tests/test_normalization.py`, `tests/test_cli.py`
- `examples/input.csv`, `examples/exfat.csv`
- `.github/workflows/tests.yml`

The package is a flat `verity/` package. The public exports are `DecodedTimestamp`, `TimestampInterval`, `ComparisonResult`, `decode_timestamp`, `normalize_timestamp`, and `compare_intervals`. The CLI is currently implemented in `verity/cli.py`; format decoding is centralized in `verity/formats.py`; row validation is in `verity/validation.py`.

The packaging metadata declares Python >=3.10, setuptools, `dfdatetime>=20221126`, optional pytest/pytest-cov dependencies, and the `verity` console script. The workflow runs pytest with coverage for Python 3.10, 3.11, 3.12 and 3.13 and uploads per-version coverage artifacts.

The V1 README reports 55 passing tests and the project history reports 88% local coverage. These are recorded project claims; this audit did not execute the test suite or obtain a current successful hosted Actions run. The connector returned no combined status entries for the supplied commit, so no current green CI status is asserted here.

## 3. Existing behaviour verified from source

### Timestamp decoders

- **APFS:** signed 64-bit nanoseconds since the Unix epoch; 1 ns modeled storage granularity.
- **NTFS FILETIME:** unsigned 64-bit count of 100 ns units since 1601-01-01 UTC; the current decoder rejects zero and rejects the access-time preserve-previous sentinel in the specified context.
- **exFAT:** packed date/time words, creation/modification increment, timestamp kind, and UTC offset metadata. It rejects missing or invalid offset information rather than guessing a timezone.
- **Discord Snowflake:** unsigned 64-bit ID; timestamp extracted from the high bits using Discord's 2015 epoch and millisecond unit.

All current conversions use integer arithmetic. APFS and FILETIME additionally instantiate dfDateTime objects; FILETIME conversion itself is performed with integer arithmetic. Format aliases are accepted. The decoded model retains the original raw value and additional source metadata.

### Normalization and comparison

- A timestamp is normalized to `[point_ns, point_ns + resolution_ns - 1]`.
- The target is a signed 64-bit nanosecond domain. Values outside it are unresolved; endpoints are not clamped.
- Intervals are closed.
- Weak precedence is `first.end_ns <= second.start_ns`; the reverse direction is tested independently.
- Overlap means neither direction is established.
- UTC formatting emits nine fractional digits. The README explicitly excludes leap seconds under its POSIX-timescale convention.

### CSV pipeline and CLI

- Requires unique headers and `event_id`, `format`, `raw_value`.
- Requires non-empty unique event IDs.
- Preserves original input columns and appends normalized fields.
- Retains invalid/short records as unresolved with explanations; extra CSV fields are rejected.
- Avoids derived-column name collisions by prefixing `verity_`.
- Emits every unordered pair of successfully normalized records.
- Pairwise comparison is quadratic in the number of valid rows and all input/results are currently held in memory.
- The library API is small and easy to understand, but the main decoder accepts CSV-shaped dictionaries rather than a strongly typed input contract.

## 4. Technical findings and V2 priorities

### P0 — Correctness and contract hardening

1. **Integer invariants are not enforced at every public boundary.** `TimestampInterval` checks only start <= end. `normalize_timestamp` does not explicitly reject bools/floats or non-integer points/resolutions. A caller can therefore create values that violate the documented integer-nanosecond model.
2. **FILETIME zero is over-generalized as a sentinel.** The FILETIME representation itself is a 64-bit count of 100 ns intervals since 1601-01-01 UTC; zero mathematically denotes the epoch. Whether a zero-valued field means “not set” is a field/producer semantic, not a universal property of the encoding. V2 must separate encoding validity from field-specific sentinel policy and preserve the raw value.
3. **Resolution terminology needs a precise contract.** Storage granularity, modeled source-domain resolution, supplied/effective resolution, and clock accuracy are different concepts. V2 must not silently treat clock accuracy as timestamp resolution or infer any missing value.
4. **Metadata is only shallowly immutable.** Frozen dataclasses contain a mutable mapping for source metadata. V2 should provide immutable, validated metadata or clearly document defensive-copy semantics.
5. **The target time domain is implicit in the API.** Keep the current signed 64-bit UTC-nanosecond target as the V2 default for compatibility, but make the domain and overflow/unresolved policy explicit and testable.

### P1 — Robustness and usability

1. Add explicit input models and schema validation rather than relying only on untyped dictionaries.
2. Add JSON and JSONL alongside CSV, with a versioned output envelope and deterministic field names.
3. Add configurable source-column mappings without silently guessing columns.
4. Add safe batch processing: stream records where possible, validate output destinations, prevent input/output path collisions, and write outputs atomically so a failed run does not leave a misleading partial result.
5. Provide structured comparison results and filtering by event ID, source, and time range. Preserve the existing pairwise semantics. Document that producing all pairs necessarily has quadratic output size; do not promise sub-quadratic all-pairs output.
6. Define stable exit codes, error categories, and machine-readable diagnostics.

### P2 — Engineering quality

- Strengthen public API typing and docstrings.
- Add property-based tests for interval invariants and comparison relations (Hypothesis as a development-only dependency if justified).
- Add independent decoder test vectors derived from primary specifications, including boundaries and sentinels.
- Add reproducible performance benchmarks for realistic batch sizes; use them to justify optimization.
- Add clean-install, wheel/sdist, CLI smoke, and supported-Python CI checks.
- Improve documentation with format contracts, uncertainty examples, and explicit limitations.

## 5. Comparable-project research

The projects below solve adjacent but materially different problems. VERITY should borrow sound engineering patterns, not their entire feature sets.

| Project | Verified focus | Useful lesson for VERITY | V2/V3 boundary |
| --- | --- | --- | --- |
| [Timesketch](https://github.com/google/timesketch) | Collaborative forensic timeline analysis with shared investigation, annotations, tags and search | Stable event interchange and downstream timeline integration matter | Full collaborative investigation platform is outside VERITY; possible V3 integration target |
| [Plaso](https://github.com/log2timeline/plaso) | Modular parsers, event containers, storage and output modules for super-timeline creation | Keep parser/source metadata separate from normalized event representation; retain timestamp descriptions and precision | A parser framework and broad artifact extraction belong outside V2; adapter interoperability is V3 |
| [Intrinsic Timeline Viewer](https://github.com/IntrinsicSecurity/forensic-timeline-viewer) | Artefact-specific Windows/Linux parsers emit structured CSV for a unified viewer with filtering, search and bookmarks | Explicit, documented event schemas and UTC conventions improve interoperability | Native GUI and artifact acquisition/parsing are not V2; CSV/JSON interchange can inform V3 |
| [FJTA](https://github.com/mnrkbys/fjta) | ext4/XFS filesystem journal parsing and timeline generation, with JSONL output and filtering | JSONL, explicit event schemas, diagnostics on stderr, and documented parser boundaries are useful | Filesystem journal parsing is a separate acquisition/parser domain, not V2 |
| [DEITA](https://github.com/fatyagum-lgtm/digital-evidence-integrity-timeline-analyzer) | Offline evidence snapshots, SHA-256 comparisons, filesystem metadata timelines, SQLite case storage and audit journal | Strong evidence caveats, explicit incompleteness, and conservative handling of missing observations | Integrity snapshots, case databases and audit journals are outside VERITY's focused timestamp-engine scope |

Additional primary references:

- Hornung et al., [A Formal Model for Forensically Sound Timestamp Normalization](https://doi.org/10.4230/OASIcs.TIME.2026.10), TIME 2026.
- [Microsoft FILETIME definition](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-dtyp/2c57429b-fdd4-488f-b5fc-9e4cf020fcdf).
- [Microsoft exFAT specification](https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification).
- [Discord Snowflake documentation](https://discord.com/developers/docs/reference#snowflakes).
- [Plaso developer internals](https://plaso.readthedocs.io/en/latest/sources/developer/Internals.html) and [output formats](https://plaso.readthedocs.io/en/latest/sources/user/Output-and-formatting.html).

The TIME 2026 model is the conceptual foundation: normalization maps a source-domain point to an interval in a target domain; the interval relation is weak precedence, and overlapping intervals can be incomparable. The paper explicitly warns that normalized timestamps are not necessarily comparable. V2 must preserve this property rather than sort ambiguous events into a false total order.

### Important specification distinction

The TIME 2026 paper describes Discord Snowflake with a 41-bit timestamp field, while Discord's published format uses the upper 42 bits (bits 63–22). V1 already documents that discrepancy and follows Discord's official encoding. V2 should retain that documented choice and test it against Discord's primary documentation.

Microsoft defines FILETIME as an unsigned 64-bit count of 100 ns units from 1601-01-01 UTC. A raw zero therefore represents the epoch at the encoding level. Sentinel interpretation must be field-specific and supported by the source format's own semantics; it must not be imposed on every generic FILETIME value.

## 6. Recommended V2 scope

**V2 name:** Comprehensive Forensic Timestamp Normalization Engine.

### Include in V2

1. Preserve and harden the four V1 decoders: APFS, FILETIME, exFAT and Discord Snowflake.
2. Add explicit Unix epoch seconds, milliseconds, microseconds and nanoseconds. Units must be supplied explicitly; never infer units from numeric magnitude.
3. Add RFC 3339/ISO 8601 input only when an explicit UTC designator or numeric offset is present. Reject naive local date-times; do not infer timezone or DST.
4. Formalize timestamp source metadata, storage granularity, modeled/effective resolution, and optional uncertainty as separate concepts. Unknown stays unknown.
5. Add validated typed input/result models and strict integer/domain invariants.
6. Add CSV, JSON and JSONL ingestion/output, explicit column mapping, batch processing, and provenance preservation.
7. Improve comparison/filter APIs and structured explanations while preserving weak precedence.
8. Add deterministic output, atomic file writes, safe path handling, clear CLI diagnostics and stable exit codes.
9. Preserve the V1 Python API and documented CSV behaviour where practical; document any intentional V2-only contract.

### Explicitly exclude from V2

- AI/ML, dashboards, GUI, databases and case management.
- Disk-image acquisition, filesystem/log parsing, endpoint monitoring or incident response.
- A Plaso/Timesketch replacement or a general parser plugin ecosystem.
- Automatic timestamp-format or unit guessing.
- Automatic timezone inference, local machine timezone assumptions or DST reconstruction.
- UUIDv1/UUIDv7 and a long tail of application-specific timestamp encodings until there is a concrete use case and independently verified specification.
- Research novelty claims.

## 7. Proposed V2 architecture

Keep a small, maintainable package. Do not create a deep plugin framework.

```text
verity/
  __init__.py          # stable public API
  models.py            # validated immutable input, decoded and interval models
  domains.py           # time-domain and resolution definitions
  formats/
    __init__.py
    apfs.py
    filetime.py
    exfat.py
    snowflake.py
    unix_epoch.py
    iso8601.py
  normalization.py     # integer interval construction and target-domain checks
  comparison.py        # weak precedence, filters and structured explanations
  validation.py        # record-level validation and unresolved reasons
  io/
    __init__.py
    csv.py
    json.py
    jsonl.py
    mapping.py
  pipeline.py          # batch orchestration and streaming boundaries
  cli.py               # argument parsing, exit codes and diagnostics
tests/
docs/
examples/
```

The format modules should be ordinary, explicit decoder functions registered through a small internal mapping, not third-party plugins. All decoders return the same typed decoded model. Normalization and comparison must not depend on input format. I/O adapters must not contain timestamp mathematics.

## 8. Backward compatibility

- Do not change `main`, the V1.0.0 tag, or V1 release assets.
- Start V2 work only on `v2-development`.
- Keep existing public imports and function signatures working where possible.
- Keep the existing CSV column meanings and weak-precedence boundary rule.
- Introduce new structured output as additive/versioned formats.
- If a V1 semantic defect must be corrected in V2 (notably generic FILETIME zero handling), document the corrected source semantics and provide an explicit compatibility/sentinel policy rather than silently changing behaviour.
- V2 must not write V1 output files or mutate evidence inputs.

## 9. Incremental implementation roadmap

### Phase 0 — Specification and acceptance criteria
- Approve this scope and the proposed API/output compatibility policy.
- Lock the format specifications and sentinel policies.
- No implementation changes until the maintainer approves this document.

### Phase 1 — Core invariants and models
- Add typed validated models and explicit time-domain/resolution definitions.
- Harden interval construction, normalization, overflow handling and immutable metadata.
- Add property-based and boundary tests.
- Acceptance: all interval endpoints are integers in the declared target domain; invalid types and non-positive resolutions are rejected; existing V1 behaviour remains covered.

### Phase 2 — Decoder correctness and explicit formats
- Refactor the four current decoders into focused modules without changing their intended valid outputs.
- Resolve FILETIME sentinel semantics by field/context.
- Add explicit Unix epoch units and offset-aware ISO 8601.
- Add independent specification-derived vectors and malformed/sentinel tests.
- Acceptance: no magnitude guessing, no timezone guessing, all raw values and source metadata preserved.

### Phase 3 — I/O and batch pipeline
- Add versioned JSON and JSONL input/output.
- Retain CSV and add explicit input-column mapping.
- Add streaming record processing where practical, atomic output writes, path-collision checks and deterministic serialization.
- Acceptance: malformed records have stable explanations; source fields are preserved; interrupted/failed runs do not leave a partial output presented as complete.

### Phase 4 — Comparison engine and CLI
- Add structured comparison models, time-range/source/event filters and stable CLI subcommands/options.
- Retain weak precedence and explicit incomparability.
- Stream pair output where possible and clearly document unavoidable all-pairs quadratic output.
- Acceptance: comparison results are deterministic and never claim an order for overlapping intervals.

### Phase 5 — Documentation, packaging and verification
- Update README, format reference, API guide, examples, changelog and third-party notices.
- Run full tests, coverage, property tests, lint/type checks if adopted, build/install smoke tests, CLI end-to-end tests and performance benchmarks.
- Run CI across supported Python versions.
- Acceptance: observed green CI, reproducible package installation, no V1 regression, and documented limitations.

### Phase 6 — Release preparation
- Prepare V2 release notes, tag and GitHub release draft.
- Do not publish or merge to `main` until the maintainer explicitly approves the release.

## 10. Release quality gates

A V2 release is not ready until:

- All decoder vectors and boundary/sentinel cases pass.
- Interval and comparison properties pass, including touching boundaries and overlapping intervals.
- CSV/JSON/JSONL round trips preserve source data and provenance.
- Invalid and unresolved records are distinguishable from I/O failures.
- Atomic output and path-collision tests pass.
- CLI help, exit codes and examples are verified on a clean install.
- Supported Python CI is green and coverage is measured (not guessed).
- Wheel and source distribution build and install successfully.
- README claims match observed behaviour.
- V1 branch/tag/release remain unchanged.

---

**Implementation note:** The V2 branch now contains the first implementation of the core invariants, explicit Unix/ISO decoders, JSON/JSONL serialization, batch pipeline, and regression tests. See the changelog and CI workflow for current verification status.
