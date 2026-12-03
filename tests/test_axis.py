import pytest

from handkit.axis import SteeringAxis


def test_new_axis_starts_neutral():
    axis = SteeringAxis()

    assert axis.value == 0.0


def test_center_maps_to_zero():
    axis = SteeringAxis(dead_zone=0.0)

    assert axis.update(0.5) == 0.0


def test_right_hand_moves_positive_and_left_hand_negative():
    right = SteeringAxis(dead_zone=0.0, alpha=1.0)
    left = SteeringAxis(dead_zone=0.0, alpha=1.0)

    assert right.update(0.75) > 0.0
    assert left.update(0.25) < 0.0


def test_input_is_clamped_to_half_range():
    axis = SteeringAxis(dead_zone=0.0, alpha=1.0)

    assert axis.update(2.0) == 1.0
    assert axis.update(-2.0) == -1.0


def test_dead_zone_suppresses_small_offsets_and_keeps_sign():
    axis = SteeringAxis(center=0.0, half_range=1.0, dead_zone=0.1, alpha=1.0)

    assert axis.update(0.1) == 0.0
    assert axis.update(-0.1) == 0.0
    assert axis.update(0.12) > 0.0
    assert axis.update(-0.12) < 0.0


def test_none_decays_previous_value():
    axis = SteeringAxis(dead_zone=0.0, alpha=0.5)
    axis.update(1.0)

    assert axis.value == pytest.approx(0.5)
    assert axis.update(None) == pytest.approx(0.25)
    assert axis.value == pytest.approx(0.25)


def test_calibrate_shifts_center():
    axis = SteeringAxis(dead_zone=0.0, alpha=1.0)
    assert axis.update(0.8) == 1.0

    axis.calibrate(0.8)

    assert axis.update(0.8) == 0.0
    assert axis.update(0.55) < 0.0


def test_smoothing_uses_alpha_toward_target():
    axis = SteeringAxis(dead_zone=0.0, alpha=0.5)

    assert axis.update(0.75) == pytest.approx(0.5)
    assert axis.update(0.75) == pytest.approx(0.75)
    assert axis.update(0.25) == pytest.approx(-0.125)


def test_value_stays_inside_minus_one_to_one():
    axis = SteeringAxis(dead_zone=0.0)

    for x in (0.0, 1.0, 2.0, -1.0, 0.5, None):
        value = axis.update(x)
        assert -1.0 <= value <= 1.0
        assert -1.0 <= axis.value <= 1.0
