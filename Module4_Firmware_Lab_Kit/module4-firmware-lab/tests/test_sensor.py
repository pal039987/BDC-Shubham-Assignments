import pytest

from host.sensor_link import (
    ChecksumError,
    OutOfRangeError,
    SensorTimeout,
)


def test_valid_read_returns_temperature(link):
    assert link.read_celsius() == 23.5


def test_hot_mode_raises_out_of_range(link):
    link.set_mode("hot")
    with pytest.raises(OutOfRangeError):
        link.read_celsius()


def test_silent_mode_times_out(link):
    link.set_mode("silent")
    with pytest.raises(SensorTimeout):
        link.read_celsius()


def test_corrupt_mode_raises_checksum_error(link):
    link.set_mode("corrupt")
    with pytest.raises(ChecksumError):
        link.read_celsius()
