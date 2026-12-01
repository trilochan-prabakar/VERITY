# VERITY

**Forensically conservative timestamp normalization and temporal comparison**

VERITY decodes explicitly declared timestamp formats, maps source timestamps to closed intervals on a UTC nanosecond timeline, and compares those intervals without inventing an event order. When intervals overlap, their order is **undetermined**.

V2 builds on the V1 engine with stricter integer invariants, immutable metadata, explicit Unix epoch units, offset-aware RFC 3339 input, JSON/JSONL interchange, batch normalization, filtering and safer output handling.

> VERITY normalizes timestamp representations. It does not establish that evidence is authentic, complete, accurate, or admissible.

## Core model

A decoded timestamp is represented as a source point and an effective resolution. VERITY constructs the closed interval:

`[point_ns, point_ns + resolution_ns - 1]`

The default target domain is signed 64-bit POSIX UTC nanoseconds. Out-of-domain intervals are unresolved; endpoints are never clamped. Leap seconds are outside the POSIX timescale used here.

For closed intervals `A=[a_1,a_2]` and `B=[b_1,b_2]`, weak precedence is:

- A precedes B exactly when `a_2 <= b_1`.
- B precedes A exactly when `b_2 <= a_1`.
- If neither condition holds, the intervals overlap and the order is undetermined.

Equality at a boundary counts as precedence. VERITY does not turn this partial order into a total sort order.

## Requirements and installation

- Python 3.10 or newer
- `dfDateTime` for APFS and FILETIME decoder validation

Install:

```bash
python -m pip install .
```

Install test dependencies and run the suite:

```bash
python -m pip install '.[test]'
python -m pytest
python -m pytest --cov=verity --cov-report=term-missing
```

## Supported formats

Format names are explicit. VERITY never guesses a unit from numeric magnitude or a timezone from the host machine.

| Format | `format` values | Input contract | Resolution |
|---|---|---|---|
| APFS | `apfs` | Signed 64-bit decimal nanoseconds since Unix epoch | 1 ns |
| NTFS FILETIME | `filetime`, `ntfsfiletime`, `ntfs` | Unsigned 64-bit decimal 100 ns units since 1601-01-01 UTC | 100 ns |
| exFAT | `exfat` | `date_word:time_word`, plus timestamp kind and UTC-offset metadata | 10 ms creation/modification; 2 s access |
| Discord Snowflake | `snowflake`, `discordsnowflake`, `discord` | Unsigned 64-bit decimal ID; timestamp is bits 63–22 using Discord's 2015 epoch | 1 ms |
| Unix epoch | `unix_s`, `unix_ms`, `unix_us`, `unix_ns` | Signed decimal integer in the declared unit | Declared unit |
| RFC 3339 / ISO 8601 | `iso8601`, `rfc3339`, `datetime` | Date-time with seconds and explicit `Z` or numeric offset | Fractional precision, or 1 second |

### Source metadata

- Optional `actual_resolution_ns` explicitly overrides the modeled storage resolution for interval construction. It must be a positive integer.
- This value describes timestamp resolution; it must not be used to represent clock accuracy or clock drift.
- For exFAT, `timestamp_kind` must be `creation`, `modification`, or `access`; creation/modification require `increment` from 0 through 199.
- exFAT requires `utc_offset_byte`. If the validity bit is clear, supply `utc_offset_minutes`; VERITY never guesses.
- FILETIME zero is valid at the encoding level (the 1601 epoch). Mark a field-specific zero sentinel explicitly with `zero_is_unset=true` only when the source field semantics justify it. The access-time `0xffffffff` preserve-previous sentinel remains rejected in the corresponding field context.
- ISO 8601 values with no offset are rejected. `-00:00` is also rejected because it denotes an unknown offset, not a known UTC offset.

## Input formats

Every record must include `event_id`, `format`, and `raw_value`. Event IDs must be non-empty and unique within a batch. Additional input fields are preserved as source metadata in normalized output. JSON metadata values retain their JSON types (including nested objects and arrays); canonical timestamp fields are converted to text for consistent decoding.

### CSV

```csv
event_id,format,raw_value,note
unix-1,unix_ms,1704067200000,explicit milliseconds
iso-1,rfc3339,2024-01-01T01:00:00.123456789+01:00,offset-aware
```

### JSON

Either a JSON array of records or a versioned object:

```json
{
  "schema_version": "2.0",
  "records": [
    {"event_id": "unix-1", "format": "unix_ms", "raw_value": 1704067200000},
    {"event_id": "iso-1", "format": "rfc3339", "raw_value": "2024-01-01T01:00:00.123456789+01:00"}
  ]
}
```

### JSONL

One JSON object per line, each containing the required fields. Blank lines are ignored. Malformed JSON reports its line number.

## CLI

Input format is inferred from the input extension (`.csv`, `.json`, `.jsonl`) unless explicitly overridden. Each output format is independently inferred from its own destination extension.

```bash
# CSV input and CSV outputs
verity examples/input.csv -o normalized.csv -c comparisons.csv

# JSON input and JSON outputs
verity examples/input.json -o normalized.json -c comparisons.json

# JSONL input and JSONL outputs
verity examples/input.jsonl -o normalized.jsonl -c comparisons.jsonl

# Mixed output formats are supported
verity examples/input.json -o normalized.json -c comparisons.csv

# Explicit format overrides for each output
verity evidence.data -o normalized.json -c comparisons.jsonl \
  --input-format jsonl --output-format json --comparisons-format jsonl

# Map non-standard source column names to VERITY's canonical fields
verity custom.csv --column-map event_id=RecordID --column-map format=ClockType --column-map raw_value=Timestamp

# Restrict pairwise comparisons to selected records or an inclusive time range
verity examples/input.json -o normalized.json -c comparisons.json --event-id event-1 --event-id event-2
verity examples/input.json -o normalized.json -c comparisons.json --from-ns 1704067200000000000 --to-ns 1704153600000000000
```

Column mappings use `CANONICAL_FIELD=SOURCE_COLUMN` and are explicit; VERITY does not guess. Accepted canonical fields are `event_id`, `format`, `raw_value`, `actual_resolution_ns`, `timestamp_kind`, `increment`, `utc_offset_byte`, `utc_offset_minutes`, and `zero_is_unset`. Original source columns remain in normalized output. Comparison filters do not remove normalized records; they restrict which valid records participate in pair generation.

The normalized output preserves source columns and appends:

- `normalized_start_utc`, `normalized_end_utc`: closed UTC interval endpoints, or empty when unresolved.
- `normalized_storage_granularity_ns`: format granularity when decoding succeeded.
- `normalized_actual_resolution_ns`: supplied actual resolution, or `unknown`.
- `normalization_resolution_ns`: resolution used to construct the interval.
- `normalized_validation_status`: `valid` or `unresolved`.
- `normalized_explanation`: a human-readable explanation or unresolved reason.

If an input column collides with a derived output name, VERITY prefixes the derived name with `verity_` (repeating the prefix if needed). JSON outputs use a `schema_version: "2.0"` envelope containing a `records` array. JSONL emits one normalized object per line.

The comparison output contains one row per unordered pair of valid records, with `event_id_a`, `event_id_b`, `a_precedes_b`, `b_precedes_a`, and `explanation`. All-pairs output is inherently quadratic in the number of valid records.

Outputs are staged in temporary files in their destination directories and then replaced atomically per file. Input/output path collisions are rejected. The two destination replacements are sequential, not a multi-file filesystem transaction.

CLI errors are written to stderr and return exit code 2. Successful runs return 0. Use `verity --version` and `verity --help` for version and usage.

## Python API

```python
from verity import (
    compare_intervals,
    decode_timestamp,
    normalize_timestamp,
)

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
print(interval)
```

The V1 public imports remain available. Additional V2 exports include `TimestampInput`, `TimeDomain`, `UTC_NANOSECONDS`, `compare_with_explanation`, `filter_intervals`, `normalize_records`, `build_comparisons`, and `run_file`. The legacy three-argument `run_csv` helper remains available and now delegates to the V2 pipeline.

## Performance and practical limits

The current batch pipeline materializes input records, normalized records and pairwise comparison results in memory. For `n` selected valid records, all-pairs output contains `n(n-1)/2` comparisons. Runtime, output size and memory therefore grow quadratically. The tool is intended for bounded batches; partition very large evidence sets before processing. VERITY V2 does not claim streaming or unbounded super-timeline capability.

A dependency-free benchmark is included:

```bash
python benchmarks/benchmark_comparisons.py
```

It reports elapsed time and traced peak Python memory for 100, 250 and 500 events. Measurements depend on the machine and Python runtime; they are not performance guarantees.

## Limitations

- VERITY does not acquire or parse disk images, filesystem journals, event logs, or application databases.
- It does not infer timestamp units, source formats, timezone offsets, DST rules, or clock accuracy.
- A normalized interval is not proof that the source clock was correct.
- Unknown precision remains unknown; no accuracy estimate is invented.
- FILETIME field sentinels require source context.
- Pairwise comparison output grows quadratically and is held in memory.
- The signed 64-bit nanosecond target domain is narrower than the full representable range of some source formats; such source values remain unresolved rather than being clamped.
- This is a timestamp normalization library, not a complete forensic suite or a determination of evidentiary admissibility.

## References

- Hornung et al., [A Formal Model for Forensically Sound Timestamp Normalization](https://doi.org/10.4230/OASIcs.TIME.2026.10), TIME 2026.
- [Microsoft FILETIME definition](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-dtyp/2c57429b-fdd4-488f-b5fc-9e4cf020fcdf).
- [Microsoft exFAT specification](https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification).
- [Discord Snowflakes](https://discord.com/developers/docs/reference#snowflakes).
- [Plaso output formats](https://plaso.readthedocs.io/en/latest/sources/user/Output-and-formatting.html).

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for dependency attribution and [docs/V2_DESIGN.md](docs/V2_DESIGN.md) for the as-built V2 design and freeze record.
