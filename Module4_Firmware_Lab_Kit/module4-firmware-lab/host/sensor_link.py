"""Host-side link to the TMPX-1 board (real or simulated).

This is the code the Lab 4.3 tests check. It opens the board with pyserial,
sends READ, and checks the reply before trusting it.

Try it by hand (with sim/sim_device.py running in another terminal):
    python -m host.sensor_link --url socket://localhost:5555
    python -m host.sensor_link --url socket://localhost:5555 --mode hot
"""
import argparse

import serial

MIN_C = -40.0
MAX_C = 125.0


class SensorError(Exception):
    """Base class for every problem reading the sensor."""


class SensorTimeout(SensorError):
    """The board did not answer in time."""


class ChecksumError(SensorError):
    """The reply was damaged: its checksum does not match."""


class OutOfRangeError(SensorError):
    """The reading is outside the sensor's -40.0 to +125.0 degrees C range."""


class ProtocolError(SensorError):
    """The reply did not have the expected shape."""


def _checksum(payload: str) -> str:
    value = 0
    for ch in payload:
        value ^= ord(ch)
    return f"{value:02X}"


class SensorLink:
    """Talks to one board. Use as a context manager so the port is closed."""

    def __init__(self, url: str, timeout: float = 0.5) -> None:
        self.port = serial.serial_for_url(url, timeout=timeout)

    def close(self) -> None:
        self.port.close()

    def __enter__(self) -> "SensorLink":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _command(self, text: str) -> str:
        self.port.write((text + "\n").encode("ascii"))
        line = self.port.readline()
        if not line.endswith(b"\n"):
            raise SensorTimeout(f"no reply to {text!r}")
        return line.decode("ascii", errors="replace").strip()

    def set_mode(self, mode: str) -> None:
        """Simulator only: choose normal, hot, silent or corrupt."""
        reply = self._command(f"MODE {mode}")
        if reply != "OK":
            raise ProtocolError(reply)

    def read_celsius(self) -> float:
        """Return the temperature in degrees C, or raise a SensorError."""
        reply = self._command("READ")
        if "*" not in reply or not reply.startswith("T,"):
            raise ProtocolError(f"unexpected reply {reply!r}")
        payload, received = reply.rsplit("*", 1)
        if _checksum(payload) != received.upper():
            raise ChecksumError(f"checksum mismatch in {reply!r}")
        try:
            centi = int(payload[2:])
        except ValueError as err:
            raise ProtocolError(f"bad number in {reply!r}") from err
        celsius = centi / 100
        if not MIN_C <= celsius <= MAX_C:
            raise OutOfRangeError(f"{celsius:.2f} C is outside {MIN_C} to {MAX_C}")
        return celsius


def main() -> None:
    parser = argparse.ArgumentParser(description="Read the TMPX-1 once")
    parser.add_argument("--url", default="socket://localhost:5555")
    parser.add_argument("--mode", choices=["normal", "hot", "silent", "corrupt"])
    args = parser.parse_args()
    with SensorLink(args.url) as link:
        if args.mode:
            link.set_mode(args.mode)
        try:
            print(f"{link.read_celsius():.2f} C")
        except SensorError as err:
            print(f"{type(err).__name__}: {err}")


if __name__ == "__main__":
    main()
