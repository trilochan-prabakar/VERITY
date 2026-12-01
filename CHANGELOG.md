# Changelog

All notable changes to VERITY are documented here.

## [2.0.0] - Unreleased

### Added
- Strict integer validation for timestamp points, resolutions, and interval endpoints.
- Immutable defensive copies of decoded source metadata.
- Explicit time-domain model for the signed 64-bit POSIX UTC nanosecond target.
- Explicit Unix epoch seconds, milliseconds, microseconds, and nanoseconds decoders.
- Offset-aware RFC 3339/ISO 8601 decoding with up to nine fractional digits.
- JSON and JSONL input/output with a versioned JSON envelope.
- Batch normalization pipeline and structured interval filtering/comparison helpers.
- Staged output writes and input/output path collision protection.
- Expanded tests for V2 models, formats, and interchange.

### Changed
- FILETIME zero is valid at the encoding level; field-specific unset semantics require explicit `zero_is_unset` metadata.
- CLI supports CSV, JSON, and JSONL input and output.
- Package version is 2.0.0 on the V2 development branch.

### Preserved
- V1 public imports and the original CSV helper remain available.
- Closed interval normalization and weak-precedence semantics remain unchanged.
- V1 `main` branch and release tags are not modified.
