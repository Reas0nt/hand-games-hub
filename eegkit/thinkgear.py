"""Pure parser for the NeuroSky ThinkGear serial stream.

Packet layout: [SYNC 0xAA][SYNC 0xAA][PLENGTH][PAYLOAD...][CHKSUM].
"""

from dataclasses import dataclass, field

SYNC = 0xAA
MAX_PAYLOAD = 169


@dataclass
class Reading:
    poor_signal: int | None = None
    attention: int | None = None
    meditation: int | None = None
    blink_strength: int | None = None
    raw: list[int] = field(default_factory=list)
    eeg_power: tuple[int, ...] | None = None


def build_packet(payload: bytes) -> bytes:
    """Build one stream packet from its data-row payload."""
    data = bytes(payload)
    return bytes([SYNC, SYNC, len(data)]) + data + bytes([(~sum(data)) & 0xFF])


class ThinkGearParser:
    """Incremental packet parser; bytes may arrive split at any boundary."""

    _NO_SYNC = 0
    _ONE_SYNC = 1
    _LENGTH = 2
    _PAYLOAD = 3
    _CHECKSUM = 4

    def __init__(self) -> None:
        self.bad_packets = 0
        self._state = self._NO_SYNC
        self._length = 0
        self._payload = bytearray()

    def feed(self, data: bytes) -> list[Reading]:
        readings: list[Reading] = []
        for byte in bytes(data):
            state = self._state
            if state == self._NO_SYNC:
                if byte == SYNC:
                    self._state = self._ONE_SYNC
            elif state == self._ONE_SYNC:
                if byte == SYNC:
                    self._state = self._LENGTH
                else:
                    self._state = self._NO_SYNC
            elif state == self._LENGTH:
                if byte == SYNC:
                    # PLENGTH 170 (0xAA) means the sync bytes continue.
                    continue
                if byte > MAX_PAYLOAD:
                    self.bad_packets += 1
                    self._state = self._NO_SYNC
                    continue
                self._length = byte
                self._payload = bytearray()
                self._state = self._PAYLOAD if byte else self._CHECKSUM
            elif state == self._PAYLOAD:
                self._payload.append(byte)
                if len(self._payload) == self._length:
                    self._state = self._CHECKSUM
            else:
                expected = (~sum(self._payload)) & 0xFF
                self._state = self._NO_SYNC
                if byte != expected:
                    self.bad_packets += 1
                    continue
                readings.append(self._decode(self._payload))
        return readings

    @staticmethod
    def _decode(payload: bytes) -> Reading:
        reading = Reading()
        index = 0
        size = len(payload)
        while index < size:
            excode = 0
            while index < size and payload[index] == 0x55:
                excode += 1
                index += 1
            if index >= size:
                break
            code = payload[index]
            index += 1
            if code >= 0x80:
                if index >= size:
                    break
                vlength = payload[index]
                index += 1
            else:
                vlength = 1
            if index + vlength > size:
                break
            values = payload[index : index + vlength]
            index += vlength
            if excode:
                continue
            if code == 0x02 and vlength == 1:
                reading.poor_signal = values[0]
            elif code == 0x04 and vlength == 1:
                reading.attention = values[0]
            elif code == 0x05 and vlength == 1:
                reading.meditation = values[0]
            elif code == 0x16 and vlength == 1:
                reading.blink_strength = values[0]
            elif code == 0x80 and vlength == 2:
                reading.raw.append(int.from_bytes(values, "big", signed=True))
            elif code == 0x83 and vlength == 24:
                reading.eeg_power = tuple(
                    int.from_bytes(values[i : i + 3], "big")
                    for i in range(0, 24, 3)
                )
        return reading
