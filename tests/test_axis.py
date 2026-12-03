import pytest

from handkit.axis import SteeringAxis, WheelController, WheelHandInput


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


def test_wheel_controller_open_hands_do_not_lock_or_steer():
    wheel = WheelController()

    state = wheel.update([
        WheelHandInput(x=0.35, y=0.58, grip_ratio=1.8),
        WheelHandInput(x=0.65, y=0.58, grip_ratio=1.8),
    ])

    assert state.locked_hands == 0
    assert state.steer == 0.0
    assert state.horn is False
    assert state.left is not None and state.left.near_wheel is True
    assert state.right is not None and state.right.near_wheel is True


def test_wheel_controller_closing_far_from_wheel_does_not_magnetize():
    wheel = WheelController()

    state = wheel.update([WheelHandInput(x=0.95, y=0.10, grip_ratio=0.9)])

    assert state.locked_hands == 0
    assert state.steer == 0.0
    assert state.right is not None and state.right.locked is False


def test_wheel_controller_magnetizes_near_wheel_and_stays_locked_while_sweeping():
    wheel = WheelController()

    # Close near right side of the wheel -> magnetizes.
    s1 = wheel.update([WheelHandInput(x=0.68, y=0.58, grip_ratio=0.9)])
    assert s1.locked_hands == 1
    assert s1.right is not None and s1.right.locked is True

    # Sweep hand far right while still closed -> remains magnetized and steers right.
    for _ in range(15):
        s2 = wheel.update([WheelHandInput(x=0.92, y=0.58, grip_ratio=0.95)])
    assert s2.locked_hands == 1
    assert s2.steer > 0.3

    # Open hand -> releases immediately and decays toward neutral.
    s3 = wheel.update([WheelHandInput(x=0.92, y=0.58, grip_ratio=1.8)])
    assert s3.locked_hands == 0
    assert abs(s3.steer) < abs(s2.steer)


def test_wheel_controller_two_hands_turn_faster_than_one_hand_with_resistance():
    one_hand = WheelController()
    two_hands = WheelController()

    # One hand gripping and turning right (experiences resistance).
    one_hand.update([WheelHandInput(x=0.68, y=0.58, grip_ratio=0.9)])
    for _ in range(5):
        s_one = one_hand.update([WheelHandInput(x=0.85, y=0.58, grip_ratio=0.9)])

    # Two hands gripping and tilting right (left up, right down -> clockwise turn).
    two_hands.update([
        WheelHandInput(x=0.35, y=0.58, grip_ratio=0.9),
        WheelHandInput(x=0.65, y=0.58, grip_ratio=0.9),
    ])
    for _ in range(5):
        s_two = two_hands.update([
            WheelHandInput(x=0.35, y=0.44, grip_ratio=0.9),
            WheelHandInput(x=0.65, y=0.72, grip_ratio=0.9),
        ])

    assert s_one.locked_hands == 1
    assert s_two.locked_hands == 2
    assert s_two.steer > s_one.steer * 1.4

    # Even at steady state, 1-hand steering is capped by resistance below 2-hand max.
    for _ in range(40):
        s_one_max = one_hand.update([WheelHandInput(x=0.95, y=0.58, grip_ratio=0.9)])
        s_two_max = two_hands.update([
            WheelHandInput(x=0.35, y=0.40, grip_ratio=0.9),
            WheelHandInput(x=0.65, y=0.76, grip_ratio=0.9),
        ])
    assert s_one_max.steer < 0.70
    assert s_two_max.steer > 0.95


def test_wheel_controller_center_horn_activates_on_squeeze_at_center():
    wheel = WheelController()

    # Open hand over center hovers on horn without honking.
    s_open = wheel.update([WheelHandInput(x=0.50, y=0.58, grip_ratio=1.8)])
    assert s_open.horn is False
    assert s_open.right is not None and s_open.right.near_horn is True

    # Closing hand at center presses the horn without locking to the rim.
    s_honk = wheel.update([WheelHandInput(x=0.50, y=0.58, grip_ratio=0.9)])
    assert s_honk.horn is True
    assert s_honk.locked_hands == 0

    # Opening releases the horn.
    s_rel = wheel.update([WheelHandInput(x=0.50, y=0.58, grip_ratio=1.8)])
    assert s_rel.horn is False


def test_wheel_controller_can_honk_with_one_hand_while_other_grips_wheel():
    wheel = WheelController()

    # Left hand grips rim, right hand squeezes center horn.
    wheel.update([
        WheelHandInput(x=0.32, y=0.58, grip_ratio=0.9),
        WheelHandInput(x=0.50, y=0.58, grip_ratio=0.9),
    ])
    state = wheel.update([
        WheelHandInput(x=0.22, y=0.58, grip_ratio=0.9),
        WheelHandInput(x=0.50, y=0.58, grip_ratio=0.9),
    ])

    assert state.horn is True
    assert state.locked_hands == 1
    assert state.steer < 0.0
