"""Pure concentration processing for EEG attention readings."""

POOR_SIGNAL_LIMIT = 50


def _percentile(ordered: list[float], fraction: float) -> float:
    """Linear-interpolation percentile of an already sorted sample list."""
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + weight * (ordered[upper] - ordered[lower])


def calibrate(samples: list[float]) -> tuple[float, float]:
    """Return the usable attention range (20th to 80th percentile)."""
    if not samples:
        return (20.0, 80.0)
    ordered = sorted(float(sample) for sample in samples)
    low = _percentile(ordered, 0.2)
    high = _percentile(ordered, 0.8)
    if high - low < 20.0:
        midpoint = (low + high) / 2.0
        low = midpoint - 10.0
        high = midpoint + 10.0
        if low < 0.0:
            low, high = 0.0, 20.0
        elif high > 100.0:
            low, high = 80.0, 100.0
    return (low, high)


class ConcentrationFilter:
    """EMA smoothing of attention, holding through poor or missing samples."""

    def __init__(
        self, low: float = 20.0, high: float = 80.0, alpha: float = 0.3
    ) -> None:
        self.low = float(low)
        self.high = float(high)
        self.alpha = float(alpha)
        self._value = 0.5
        self._signal_ok = False

    @property
    def value(self) -> float:
        return self._value

    @property
    def signal_ok(self) -> bool:
        return self._signal_ok

    def set_range(self, low: float, high: float) -> None:
        self.low = float(low)
        self.high = float(high)

    def update(self, attention: float | None, poor_signal: int | None) -> float:
        if attention is None or (
            poor_signal is not None and poor_signal >= POOR_SIGNAL_LIMIT
        ):
            self._signal_ok = False
            return self._value
        self._signal_ok = True
        span = self.high - self.low
        if span <= 0:
            normalized = 1.0 if attention >= self.high else 0.0
        else:
            normalized = (float(attention) - self.low) / span
        normalized = min(1.0, max(0.0, normalized))
        self._value = min(
            1.0, max(0.0, self._value + self.alpha * (normalized - self._value))
        )
        return self._value
