# VERITY V2 — As-Built Design and Freeze Record

**Release line:** 2.0.0  
**Implementation branch:** `main`  
**Maintenance branch used for final corrections:** `v2-freeze-maintenance`  
**Status:** Frozen after the maintenance corrections described below

## 1. Purpose and boundary

VERITY is a focused forensic timestamp normalization and temporal comparison library with a command-line interface. It decodes explicitly declared timestamp representations, maps them to closed intervals on a signed 64-bit POSIX UTC nanosecond timeline, and compares intervals using weak precedence.

VERITY does not acquire evidence, parse disk images or application logs, establish source-clock accuracy, prove evidence authenticity, or determine admissibility. It is not intended to replace Plaso, Timesketch, or a complete forensic investigation platform.

## 2. Core temporal model

For a source point (p) and positive effective resolution (r), VERITY constructs the closed interval:

`[p, p + r - 1]`

The effective resolution is the explicitly supplied `actual_resolution_ns` when present; otherwise the decoder's modeled storage granularity is used. Clock accuracy and drift are not treated as timestamp resolution.

For intervals `A=[a_1,a_2]` and `B=[b_1,b_2]`:

- A weakly precedes B iff `a_2 <= b_1`.
- B weakly precedes A iff `b_2 <= a_1`.
- Otherwise, the intervals overlap and their relative order is undetermined.

The relation is a partial order, not a total chronological sort. Values that cannot be represented entirely in the target domain are unresolved; endpoints are never clamped.

## 3. Implemented timestamp formats

| Format family | Accepted identifiers | Contract |
|---|---|---|
| APFS | `apfs`, `apfstime` | Signed 64-bit nanoseconds since Unix epoch |
| NTFS FILETIME | `filetime`, `ntfsfiletime`, `ntfs` | Unsigned 64-bit count of 100 ns units since 1601-01-01 UTC |
| exFAT | `exfat` | Packed date/time words with explicit timestamp kind and UTC-offset metadata |
| Discord Snowflake | `snowflake`, `discordsnowflake`, `discord` | Unsigned 64-bit ID; timestamp extracted from bits 63–22 using Discord's epoch |
| Unix epoch | `unix_s`, `unix_ms`, `unix_us`, `unix_ns` | Signed integer with unit explicitly named |
| Offset-aware date-time | `iso8601`, `rfc3339`, `datetime` | Seconds plus explicit Z or numeric offset; up to nine fractional digits |

No unit is inferred from numeric magnitude. No local timezone or daylight-saving rule is inferred. Naive date-times and RFC 3339's unknown-offset marker `-00:00` are rejected.

FILETIME zero represents the encoding epoch unless the input explicitly sets `zero_is_unset=true` for a source field whose producer semantics justify that sentinel. The access-time preserve-previous sentinel is rejected in its supported context.

## 4. Implemented architecture

The V2 package deliberately remains a small, flat Python package:

- `models.py`: immutable timestamp and comparison models with integer/domain validation.
- `domains.py`: explicit POSIX UTC nanosecond target-domain definition.
- `formats.py`: narrow format decoders and source metadata handling.
- `normalization.py`: interval construction, UTC formatting and weak-precedence comparison.
- `validation.py`: per-record decoding, normalization and unresolved explanations.
- `serialization.py`: CSV, JSON and JSONL reading/writing, schema envelope and explicit column mapping.
- `comparison.py`: public interval filtering helpers.
- `pipeline.py`: batch normalization, pair generation, path checks and staged output writes.
- `cli.py`: command-line interface and backward-compatible `run_csv` helper.

There is no external decoder plugin framework, database, GUI, dashboard, AI/ML component, or evidence acquisition layer.

## 5. Input, output and CLI contract

Every record requires unique, non-empty `event_id`, explicit `format`, and `raw_value`. CSV, JSON and JSONL are supported. JSON output uses a `schema_version: "2.0"` envelope; JSONL emits one object per line. Additional source metadata is retained, including nested JSON values.

Non-standard source columns must be mapped explicitly with repeatable `--column-map CANONICAL_FIELD=SOURCE_COLUMN` options. Supported canonical fields are documented in [FORMAT_REFERENCE.md](FORMAT_REFERENCE.md).

The normalized output format and comparison output format are selected independently from their respective filename extensions. They can also be overridden with `--output-format` and `--comparisons-format`. If the comparison path has no extension and no explicit override, it falls back to the normalized output format.

Comparison filters (`--event-id`, `--from-ns`, `--to-ns`) restrict pair generation only; they do not remove records from normalized output.

Output files are staged in their destination directories and replaced atomically one file at a time. The two replacements are sequential, not a multi-file transaction. Input/output and output/output path collisions are rejected.

## 6. Complexity and operational limits

For (n) valid, selected records, all-pairs output contains:

`n(n-1)/2`

comparisons. Pair generation therefore has quadratic time and output growth. The current batch pipeline materializes input records, normalized records, and comparison results in memory. It is appropriate for bounded batches, not unbounded super-timelines.

A small reproducible benchmark is provided at `benchmarks/benchmark_comparisons.py`. Run it from the repository root with:

```bash
python benchmarks/benchmark_comparisons.py
```

It reports elapsed time and traced peak Python memory for 100, 250 and 500 input events. Measurements are environment-dependent and are not performance guarantees. Large evidence sets should be partitioned before processing. V2 does not claim streaming or large-scale timeline capability.

## 7. Verification

At the V2 freeze, hosted verification recorded 80 passing tests and 88% coverage per Python version, with successful package builds and CLI smoke checks. The final maintenance changes added regression coverage for independently selected output formats and the backward-compatible `run_csv` helper. The maintenance branch passed the repository's CI checks and was merged into `main` before V2 was declared frozen.

The current repository workflow runs the test suite with coverage, builds a wheel and source distribution, and performs CLI smoke checks across Python 3.10, 3.11, 3.12 and 3.13. The current workflow also exercises the V3 audit command; that V3 check is part of the later V3-era workflow and is not a V2 feature or a condition of the V2 freeze.

## 8. Final maintenance corrections and freeze policy

The final maintenance pass is intentionally limited to correctness and documentation:

1. Select normalized and comparison output formats independently, based on each destination extension or its own explicit override.
2. Route the legacy `run_csv(input, normalized, comparisons)` helper through the V2 pipeline so it inherits path-collision checks and staged writes while preserving its three-argument signature.
3. Replace the original proposal/roadmap text with this as-built implementation record.
4. Add focused regression tests and a small reproducible all-pairs benchmark.
5. Clarify practical in-memory and quadratic limits in the README and benchmark documentation.

These corrections were merged and the V2 release line was frozen. No additional formats, features, refactors, architectural changes, or scope expansion should be added to V2. Any future work must be considered as a separately scoped version, after its own research and design review.

## 9. Research context and references

VERITY's interval-based model is aligned with the principle that timestamp normalization must preserve uncertainty and must not force incomparable events into a total order. The references below inform the engineering approach; they do not establish novelty for VERITY.

- Hornung et al., [A Formal Model for Forensically Sound Timestamp Normalization](https://doi.org/10.4230/OASIcs.TIME.2026.10), TIME 2026.
- [Microsoft FILETIME definition](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-dtyp/2c57429b-fdd4-488f-b5fc-9e4cf020fcdf).
- [Microsoft exFAT specification](https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification).
- [Discord Snowflakes](https://discord.com/developers/docs/reference#snowflakes).
- [Plaso output formats](https://plaso.readthedocs.io/en/latest/sources/user/Output-and-formatting.html).
- [Timesketch](https://github.com/google/timesketch).
- [Plaso](https://github.com/log2timeline/plaso).
