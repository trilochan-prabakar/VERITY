import pytest

from verity.models import DecodedTimestamp, TimestampInput, TimestampInterval


def test_timestamp_interval_rejects_non_integer_and_bool_values():
    with pytest.raises(TypeError):
        TimestampInterval(1.0, 2)
    with pytest.raises(TypeError):
        TimestampInterval(True, 2)


def test_timestamp_interval_enforces_target_domain():
    with pytest.raises(ValueError, match="target domain"):
        TimestampInterval(-(1 << 63) - 1, 0)


def test_decoded_metadata_is_defensively_copied_and_immutable():
    source = {"clock": "source"}
    decoded = DecodedTimestamp("e", "apfs", "0", 0, 1, None, source)
    source["clock"] = "changed"
    assert decoded.source_metadata["clock"] == "source"
    with pytest.raises(TypeError):
        decoded.source_metadata["clock"] = "changed"


def test_timestamp_input_validates_identity_and_metadata():
    value = TimestampInput("event", "unix_s", "1", {"host": "lab"})
    assert value.metadata["host"] == "lab"
    with pytest.raises(ValueError):
        TimestampInput("  ", "unix_s", "1")
