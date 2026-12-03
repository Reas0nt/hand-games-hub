"""Tests for the pure concentration signal helpers."""

from eegkit.signal import POOR_SIGNAL_LIMIT, ConcentrationFilter, calibrate


def test_poor_signal_limit_is_50():
    assert POOR_SIGNAL_LIMIT == 50


def test_calibrate_uses_interpolated_20th_and_80th_percentiles():
    assert calibrate([0, 25, 50, 75, 100]) == (20.0, 80.0)
    assert calibrate(list(range(1, 101))) == (20.8, 80.2)


def test_calibrate_empty_list_uses_default_range():
    assert calibrate([]) == (20.0, 80.0)


def test_calibrate_widens_a_narrow_span_symmetrically():
    assert calibrate([48, 52]) == (40.0, 60.0)


def test_calibrate_narrow_span_clamps_at_bounds_keeping_the_span():
    assert calibrate([0, 1]) == (0.0, 20.0)
    assert calibrate([99, 100]) == (80.0, 100.0)


def test_filter_starts_neutral_with_no_signal():
    concentration = ConcentrationFilter()

    assert concentration.value == 0.5
    assert concentration.signal_ok is False


def test_filter_applies_ema_and_clamps_output():
    concentration = ConcentrationFilter(low=0.0, high=100.0, alpha=0.5)

    assert concentration.update(100, 0) == 0.75
    assert concentration.update(0, 0) == 0.375
    assert concentration.value == 0.375

    full = ConcentrationFilter(low=20.0, high=80.0, alpha=1.0)

    assert full.update(0, 0) == 0.0
    assert full.update(100, 0) == 1.0


def test_filter_holds_value_on_poor_signal():
    concentration = ConcentrationFilter(low=0.0, high=100.0, alpha=0.5)
    concentration.update(90, 0)
    held = concentration.value

    assert concentration.update(0, POOR_SIGNAL_LIMIT) == held
    assert concentration.value == held
    assert concentration.signal_ok is False


def test_filter_holds_value_when_attention_is_none():
    concentration = ConcentrationFilter(low=0.0, high=100.0, alpha=0.5)
    concentration.update(80, 0)
    held = concentration.value

    assert concentration.update(None, 0) == held
    assert concentration.value == held


def test_filter_signal_ok_tracks_the_last_good_update():
    concentration = ConcentrationFilter()

    concentration.update(60, 0)
    assert concentration.signal_ok is True
    concentration.update(None, 0)
    assert concentration.signal_ok is False
    concentration.update(50, 0)
    assert concentration.signal_ok is True


def test_filter_set_range_changes_normalization():
    concentration = ConcentrationFilter(low=20.0, high=80.0, alpha=1.0)
    concentration.set_range(40.0, 60.0)

    assert concentration.update(60, 0) == 1.0
    assert concentration.update(40, 0) == 0.0
