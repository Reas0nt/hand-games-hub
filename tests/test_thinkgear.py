"""Tests for the pure ThinkGear serial stream parser."""

from eegkit.thinkgear import Reading, ThinkGearParser, build_packet


def test_build_packet_adds_sync_length_and_checksum():
    payload = bytes([0x02, 0x37, 0x04, 0x50])
    packet = build_packet(payload)

    assert packet[:3] == bytes([0xAA, 0xAA, len(payload)])
    assert packet[3:-1] == payload
    assert packet[-1] == (~sum(payload)) & 0xFF


def test_known_single_byte_codes():
    payload = bytes([0x02, 200, 0x04, 77, 0x05, 42, 0x16, 9])

    assert ThinkGearParser().feed(build_packet(payload)) == [
        Reading(poor_signal=200, attention=77, meditation=42, blink_strength=9)
    ]


def test_raw_value_is_big_endian_signed():
    payload = bytes([0x80, 0x02, 0xFF, 0xFE])  # -2

    assert ThinkGearParser().feed(build_packet(payload)) == [Reading(raw=[-2])]


def test_asic_eeg_power_is_eight_three_byte_unsigned_values():
    values = [1, 2, 3, 4, 5, 6, 7, 0x010203]
    payload = bytes([0x83, 24]) + b"".join(v.to_bytes(3, "big") for v in values)

    assert ThinkGearParser().feed(build_packet(payload)) == [
        Reading(eeg_power=tuple(values))
    ]


def test_packet_split_at_every_byte_boundary():
    packet = build_packet(bytes([0x04, 0x55]))
    for split in range(len(packet) + 1):
        parser = ThinkGearParser()
        result = parser.feed(packet[:split]) + parser.feed(packet[split:])
        assert result == [Reading(attention=0x55)], split


def test_packet_fed_one_byte_at_a_time():
    packet = build_packet(bytes([0x02, 30, 0x04, 60]))
    parser = ThinkGearParser()
    result = []
    for byte in packet:
        result.extend(parser.feed(bytes([byte])))
    assert result == [Reading(poor_signal=30, attention=60)]


def test_bad_checksum_is_discarded_and_counted():
    packet = bytearray(build_packet(bytes([0x04, 10])))
    packet[-1] ^= 0xFF
    parser = ThinkGearParser()

    assert parser.feed(bytes(packet)) == []
    assert parser.bad_packets == 1
    assert parser.feed(build_packet(bytes([0x04, 11]))) == [Reading(attention=11)]
    assert parser.bad_packets == 1


def test_plength_above_170_discards_and_resyncs():
    parser = ThinkGearParser()
    stream = bytes([0xAA, 0xAA, 0xFF]) + build_packet(bytes([0x04, 88]))

    assert parser.feed(stream) == [Reading(attention=88)]


def test_plength_170_keeps_syncing():
    parser = ThinkGearParser()
    stream = bytes([0xAA, 0xAA, 0xAA]) + build_packet(bytes([0x05, 61]))

    assert parser.feed(stream) == [Reading(meditation=61)]


def test_leading_garbage_is_ignored():
    parser = ThinkGearParser()

    assert parser.feed(bytes([0x00, 0x12, 0xAA, 0x01])) == []
    assert parser.feed(build_packet(bytes([0x05, 61]))) == [Reading(meditation=61)]


def test_multiple_packets_in_one_feed():
    stream = build_packet(bytes([0x02, 5])) + build_packet(bytes([0x04, 6]))

    assert ThinkGearParser().feed(stream) == [
        Reading(poor_signal=5),
        Reading(attention=6),
    ]


def test_unknown_codes_are_skipped_using_their_length():
    payload = bytes(
        [0x07, 0x99, 0x81, 0x03, 0xAA, 0xBB, 0xCC, 0x04, 0x42, 0x05, 0x33]
    )

    assert ThinkGearParser().feed(build_packet(payload)) == [
        Reading(attention=0x42, meditation=0x33)
    ]


def test_excode_rows_are_skipped():
    payload = bytes([0x55, 0x04, 0x10, 0x55, 0x55, 0x02, 0x20, 0x04, 0x64])

    assert ThinkGearParser().feed(build_packet(payload)) == [Reading(attention=100)]


def test_empty_payload_still_yields_one_reading():
    assert ThinkGearParser().feed(build_packet(b"")) == [Reading()]
