# VERITY format reference

## Shared record schema

Required fields:

- `event_id`: unique, non-empty identifier within one batch.
- `format`: explicit format identifier.
- `raw_value`: source timestamp representation.

Optional metadata:

- `actual_resolution_ns`: positive integer used instead of modeled storage granularity when explicitly supplied.
- Format-specific metadata described below.
- Arbitrary source metadata is retained in the normalized record.

Do not use `actual_resolution_ns` for clock accuracy, drift, or uncertainty. These are distinct quantities.

## Format contracts

| Format IDs | Raw value | Decoding rule | Modeled granularity |
| --- | --- | --- | ---: |
| `apfs` | Signed decimal 64-bit integer | Nanoseconds since Unix epoch | 1 ns |
| `filetime`, `ntfsfiletime`, `ntfs` | Unsigned decimal 64-bit integer | 100 ns units since 1601-01-01 UTC | 100 ns |
| `exfat` | `date_word:time_word` | FAT packed calendar fields plus explicit UTC offset | 10 ms / 2 s |
| `snowflake`, `discordsnowflake`, `discord` | Unsigned decimal 64-bit ID | Bits 63–22 plus Discord epoch | 1 ms |
| `unix_s`, `unix_ms`, `unix_us`, `unix_ns` | Signed decimal integer | Explicit Unix epoch unit | Declared unit |
| `iso8601`, `rfc3339`, `datetime` | Offset-aware date-time | Explicit UTC offset; no local-time inference | Fractional precision or 1 s |

### FILETIME sentinel policy

FILETIME is a numeric encoding. A value of zero maps to the FILETIME epoch unless the input explicitly marks the particular source field as unset using `zero_is_unset=true`. This option must only be used when the producer/field specification supports that interpretation. The special `0xffffffff` access-time preserve-previous sentinel is rejected for access timestamp kinds.

### exFAT metadata

Required: `timestamp_kind` and `utc_offset_byte`.

- `timestamp_kind`: `creation`, `modification`, or `access`.
- Creation/modification additionally require `increment` in [0, 199].
- Access timestamps do not have an increment.
- The UTC-offset byte validity bit determines whether its signed 15-minute offset is usable.
- If invalid, provide explicit `utc_offset_minutes`; no local timezone is inferred.

### RFC 3339

The decoder requires seconds and an explicit `Z` or `±HH:MM` offset. Fractional seconds may contain one through nine digits. Naive local times and the RFC 3339 unknown-offset marker `-00:00` are rejected. Leap seconds are not supported under the POSIX timeline model.

## Normalization contract

For point `p` and positive resolution `r`, VERITY returns the closed interval `[p, p+r-1]`. The result must fit entirely within the signed 64-bit nanosecond target domain. No endpoint is clamped.

For intervals `A=[a,b]` and `B=[c,d]`:

- `A` weakly precedes `B` iff `b <= c`.
- `B` weakly precedes `A` iff `d <= a`.
- Otherwise their order is undetermined.

The relation is not a total order. Consumers must not sort overlapping intervals as if their order were established.


## Explicit column mapping

When source headers differ from VERITY's canonical field names, supply one or more CLI options:

```bash
verity source.csv \
  --column-map event_id=RecordID \
  --column-map format=TimestampType \
  --column-map raw_value=RawTimestamp
```

Mappings are `CANONICAL_FIELD=SOURCE_COLUMN`. Supported canonical fields are `event_id`, `format`, `raw_value`, `actual_resolution_ns`, `timestamp_kind`, `increment`, `utc_offset_byte`, `utc_offset_minutes`, and `zero_is_unset`. Original source fields are retained; mapped canonical fields are added for processing. Mappings are never inferred.

## Comparison filters

- Repeat `--event-id ID` to restrict pairwise comparisons to a selected set of event IDs.
- `--from-ns` and `--to-ns` define an inclusive POSIX nanosecond range. An interval is selected if it intersects that range.
- These filters affect pair generation only. All input records still appear in normalized output.
- If both range bounds are supplied, the lower bound must not exceed the upper bound.
