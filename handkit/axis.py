"""Pure continuous steering axis from hand x.

The input is the mirrored normalized landmark x from `handkit.gestures`:
moving the right hand increases x, which steers right (positive output).
"""

import math
from dataclasses import dataclass
from typing import Sequence

from handkit.gestures import GripDetector

WHEEL_CENTER_Y = 0.58
WHEEL_GRAB_RX = 0.36
WHEEL_GRAB_RY = 0.36
HORN_RX = 0.095
HORN_RY = 0.11

ONE_HAND_SCALE = 0.58
ONE_HAND_ALPHA = 0.14
TWO_HAND_SCALE = 1.0
TWO_HAND_ALPHA = 0.52
RELEASE_ALPHA = 0.24
TWO_HAND_MAX_TILT_RAD = 0.55


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _dead_zoned(raw: float, dead_zone: float) -> float:
    raw = _clamp(raw, -1.0, 1.0)
    magnitude = abs(raw)
    if magnitude <= dead_zone:
        return 0.0
    return math.copysign((magnitude - dead_zone) / (1.0 - dead_zone), raw)


class SteeringAxis:
    """Map hand x to a smoothed, dead-zoned steering value in [-1, 1]."""

    def __init__(
        self,
        center: float = 0.5,
        half_range: float = 0.25,
        dead_zone: float = 0.12,
        alpha: float = 0.35,
    ) -> None:
        self.center = center
        self.half_range = half_range
        self.dead_zone = dead_zone
        self.alpha = alpha
        self._value = 0.0

    @property
    def value(self) -> float:
        return self._value

    def calibrate(self, x: float) -> None:
        """Set the neutral x position to `x`."""
        self.center = x

    def update(self, x: float | None) -> float:
        """Update from hand x, or decay toward neutral when x is None."""
        if x is None:
            self._value *= 1.0 - self.alpha
            return self._value

        raw = _clamp((x - self.center) / self.half_range, -1.0, 1.0)
        magnitude = abs(raw)
        if magnitude <= self.dead_zone:
            target = 0.0
        else:
            target = math.copysign(
                (magnitude - self.dead_zone) / (1.0 - self.dead_zone),
                raw,
            )

        self._value += self.alpha * (target - self._value)
        return self._value


@dataclass(frozen=True)
class WheelHandInput:
    """Normalized camera position and grip ratio of one detected hand."""

    x: float
    y: float
    grip_ratio: float


@dataclass(frozen=True)
class HandSlotState:
    """Resolved state for the left or right hand around the steering wheel."""

    side: str
    x: float
    y: float
    closed: bool
    near_wheel: bool
    near_horn: bool
    locked: bool
    pressing_horn: bool


@dataclass(frozen=True)
class WheelState:
    """Snapshot produced by WheelController on every frame."""

    steer: float
    locked_hands: int
    horn: bool
    left: HandSlotState | None
    right: HandSlotState | None


class _SlotTracker:
    def __init__(self, side: str) -> None:
        self.side = side
        self.grip = GripDetector()
        self.locked = False
        self.pressing_horn = False

    def reset(self) -> None:
        self.grip.update(None)
        self.locked = False
        self.pressing_horn = False

    def update(
        self,
        hand: WheelHandInput | None,
        center_x: float,
        center_y: float,
    ) -> HandSlotState | None:
        if hand is None:
            self.reset()
            return None

        closed = self.grip.update(hand.grip_ratio)
        near_horn = math.hypot((hand.x - center_x) / HORN_RX, (hand.y - center_y) / HORN_RY) <= 1.0
        near_wheel = (
            math.hypot((hand.x - center_x) / WHEEL_GRAB_RX, (hand.y - center_y) / WHEEL_GRAB_RY)
            <= 1.0
        )

        if not closed:
            self.locked = False
            self.pressing_horn = False
        elif self.locked:
            # Stay magnetized to the wheel rim until the player opens their hand.
            self.pressing_horn = False
        elif self.pressing_horn:
            if not near_horn:
                self.pressing_horn = False
        elif near_horn:
            self.pressing_horn = True
        elif near_wheel:
            self.locked = True

        return HandSlotState(
            side=self.side,
            x=hand.x,
            y=hand.y,
            closed=closed,
            near_wheel=near_wheel,
            near_horn=near_horn,
            locked=self.locked,
            pressing_horn=self.pressing_horn,
        )


class WheelController:
    """Two-hand magnetic steering wheel with 1-hand resistance and center horn.

    - Hands move freely when open.
    - Closing a hand near the wheel rim magnetizes it onto the wheel.
    - Closing a hand at the center of the wheel presses the horn.
    - One locked hand steers with resistance; two locked hands steer fast with
      full authority via wheel tilt and/or horizontal shift.
    """

    def __init__(
        self,
        center_x: float = 0.5,
        center_y: float = WHEEL_CENTER_Y,
        half_range: float = 0.25,
        dead_zone: float = 0.12,
    ) -> None:
        self.center = center_x
        self.center_y = center_y
        self.half_range = half_range
        self.dead_zone = dead_zone
        self._left = _SlotTracker("left")
        self._right = _SlotTracker("right")
        self._steer = 0.0

    @property
    def value(self) -> float:
        return self._steer

    def calibrate(self, x: float) -> None:
        """Set the neutral horizontal wheel center to `x`."""
        self.center = x

    def reset(self) -> None:
        self._left.reset()
        self._right.reset()
        self._steer = 0.0

    def _assign_slots(
        self, hands: Sequence[WheelHandInput]
    ) -> tuple[WheelHandInput | None, WheelHandInput | None]:
        if not hands:
            return (None, None)
        if len(hands) == 1:
            hand = hands[0]
            if self._left.locked and not self._right.locked:
                return (hand, None)
            if self._right.locked and not self._left.locked:
                return (None, hand)
            if hand.x < self.center:
                return (hand, None)
            return (None, hand)
        ordered = sorted(hands[:2], key=lambda h: h.x)
        return (ordered[0], ordered[1])

    def update(self, hands: Sequence[WheelHandInput]) -> WheelState:
        left_in, right_in = self._assign_slots(hands)
        left = self._left.update(left_in, self.center, self.center_y)
        right = self._right.update(right_in, self.center, self.center_y)

        locked_slots = [slot for slot in (left, right) if slot is not None and slot.locked]
        locked_count = len(locked_slots)

        if locked_count == 2:
            assert left is not None and right is not None
            tilt = math.atan2(right.y - left.y, max(0.05, right.x - left.x))
            tilt_raw = tilt / TWO_HAND_MAX_TILT_RAD
            mid_x = (left.x + right.x) * 0.5
            shift_raw = (mid_x - self.center) / max(self.half_range, 1e-6)
            target = _dead_zoned(tilt_raw + shift_raw, self.dead_zone * 0.6) * TWO_HAND_SCALE
            alpha = TWO_HAND_ALPHA
        elif locked_count == 1:
            slot = locked_slots[0]
            raw = (slot.x - self.center) / max(self.half_range, 1e-6)
            target = _dead_zoned(raw, self.dead_zone) * ONE_HAND_SCALE
            alpha = ONE_HAND_ALPHA
        else:
            target = 0.0
            alpha = RELEASE_ALPHA

        self._steer = _clamp(self._steer + alpha * (target - self._steer), -1.0, 1.0)
        horn = any(slot is not None and slot.pressing_horn for slot in (left, right))
        return WheelState(
            steer=self._steer,
            locked_hands=locked_count,
            horn=horn,
            left=left,
            right=right,
        )
