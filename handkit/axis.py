"""Pure continuous steering axis from hand x.

The input is the mirrored normalized landmark x from `handkit.gestures`:
moving the right hand increases x, which steers right (positive output).
"""

import math


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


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
