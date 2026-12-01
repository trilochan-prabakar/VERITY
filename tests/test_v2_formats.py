import pytest

from verity.formats import decode_timestamp


@pytest.mark.parametrize(
    ("fmt", "raw", "expected"),
    [
        ("unix_s", "1", 1_000_000_000),
        ("unix_ms", "1", 1_000_000),
        ("unix_us", "1", 1_000),
        ("unix_ns", "1", 1),
    ],
)
def test_unix_epoch_units_are_explicit(fmt, raw, expected):
    decoded = decode_timestamp({"event_id": "e", "format": fmt, "raw_value": raw})
    assert decoded.point_ns == expected
    assert decoded.storage_granularity_ns == expected


def test_unix_unit_is_not_inferred_from_magnitude():
    seconds = decode_timestamp({"event_id": "s", "format": "unix_s", "raw_value": "1700000000"})
    milliseconds = decode_timestamp({"event_id": "m", "format": "unix_ms", "raw_value": "1700000000"})
    assert seconds.point_ns == milliseconds.point_ns * 1000


def test_iso8601_offset_is_converted_to_utc_without_losing_nanos():
    decoded = decode_timestamp({
        "event_id": "e", "format": "rfc3339",
        "raw_value": "2024-01-01T01:00:00.123456789+01:00",
    })
    assert decoded.point_ns == 1_704_067_200_123_456_789
    assert decoded.storage_granularity_ns == 1


def test_iso8601_rejects_naive_local_time():
    with pytest.raises(ValueError, match="explicit"):
        decode_timestamp({"event_id": "e", "format": "iso8601", "raw_value": "2024-01-01T00:00:00"})


def test_iso8601_rejects_unknown_offset_marker():
    with pytest.raises(ValueError, match="unknown offset"):
        decode_timestamp({"event_id": "e", "format": "iso8601", "raw_value": "2024-01-01T00:00:00-00:00"})


def test_iso8601_rejects_more_than_nine_fractional_digits():
    with pytest.raises(ValueError, match="explicit"):
        decode_timestamp({"event_id": "e", "format": "iso8601", "raw_value": "2024-01-01T00:00:00.1234567891Z"})
