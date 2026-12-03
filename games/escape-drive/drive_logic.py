"""Pure game model for Escape Drive.

No pygame, camera, serial or clock access: the caller supplies time steps,
steering, focus and an injected random generator.
"""

import random
from dataclasses import dataclass

SPAWN_RAMP_S = 120.0
ROAD_LIMIT = 1.0
SPAWN_X_LIMIT = 0.85
# Visual variants only: every kind shares the same hit box.
OBSTACLE_KINDS = ("cones", "barrier", "barrels", "rock", "car")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _approach(current: float, target: float, step: float) -> float:
    if current < target:
        return min(target, current + step)
    return max(target, current - step)


@dataclass
class DriveConfig:
    max_speed: float = 60.0
    cruise_speed: float = 30.0
    accel: float = 18.0
    coast_decel: float = 8.0
    brake_decel: float = 35.0
    low_focus: float = 0.35
    high_focus: float = 0.70
    brake_focus: float = 0.20
    brake_release: float = 0.30
    brake_hold_s: float = 2.0
    steer_speed: float = 1.6
    lives: int = 3
    chaser_start_gap: float = 120.0
    chaser_base_speed: float = 24.0
    chaser_ramp: float = 0.25
    spawn_interval_s: float = 1.6
    min_spawn_interval_s: float = 0.55
    obstacle_half_width: float = 0.18
    player_half_width: float = 0.12
    draw_distance: float = 200.0
    hit_slowdown: float = 0.4
    invulnerable_s: float = 1.0


class SpeedController:
    """Turn a concentration value into road speed and a drive state."""

    def __init__(self, config: DriveConfig) -> None:
        self.config = config
        self._speed = 0.0
        self._braking = False
        self._low_focus_s = 0.0
        self._last_focus = 0.5

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def braking(self) -> bool:
        return self._braking

    @property
    def state(self) -> str:
        if self._braking:
            return "braking"
        if self._last_focus < self.config.low_focus:
            return "coasting"
        if self._last_focus > self.config.high_focus:
            return "accelerating"
        return "cruising"

    def slow(self, factor: float) -> None:
        """Apply the speed penalty from an obstacle hit."""
        self._speed = max(0.0, self._speed * factor)

    def update(self, focus: float, dt: float) -> float:
        config = self.config

        if self._braking:
            if focus > config.brake_release:
                self._braking = False
                self._low_focus_s = 0.0
            else:
                self._speed = max(0.0, self._speed - config.brake_decel * dt)
                self._last_focus = focus
                return self._speed

        if focus < config.brake_focus:
            self._low_focus_s += dt
            if self._low_focus_s >= config.brake_hold_s:
                self._braking = True
                self._speed = max(0.0, self._speed - config.brake_decel * dt)
                self._last_focus = focus
                return self._speed
        else:
            self._low_focus_s = 0.0

        self._last_focus = focus
        if focus < config.low_focus:
            self._speed = max(0.0, self._speed - config.coast_decel * dt)
        elif focus > config.high_focus:
            span = 1.0 - config.high_focus
            if span <= 0.0:
                target = config.max_speed
            else:
                ratio = _clamp((focus - config.high_focus) / span, 0.0, 1.0)
                target = config.cruise_speed + (config.max_speed - config.cruise_speed) * ratio
            self._speed = _approach(self._speed, target, config.accel * dt)
        else:
            self._speed = _approach(self._speed, config.cruise_speed, config.accel * dt)
        return self._speed


@dataclass
class Obstacle:
    x: float
    z: float
    kind: str = OBSTACLE_KINDS[0]


class DriveWorld:
    """Advance the car, obstacles and chaser by one time step."""

    def __init__(self, config: DriveConfig, rng: random.Random) -> None:
        self.config = config
        self.rng = rng
        self.speed_controller = SpeedController(config)
        self.player_x = 0.0
        self.distance = 0.0
        self.time_s = 0.0
        self.lives = config.lives
        self.chaser_gap = config.chaser_start_gap
        self.obstacles: list[Obstacle] = []
        self.over = False
        self.reason: str | None = None
        self.hits = 0
        self._spawn_timer = 0.0
        self._invulnerable_s = 0.0

    @property
    def speed(self) -> float:
        return self.speed_controller.speed

    @property
    def score(self) -> int:
        return int(self.distance)

    @property
    def invulnerable_s(self) -> float:
        """Seconds of hit protection left; renderers blink the car meanwhile."""
        return self._invulnerable_s

    def _spawn_interval(self) -> float:
        progress = _clamp(self.time_s / SPAWN_RAMP_S, 0.0, 1.0)
        config = self.config
        return config.spawn_interval_s + (
            config.min_spawn_interval_s - config.spawn_interval_s
        ) * progress

    def _move_obstacles(self, speed: float, dt: float) -> None:
        config = self.config
        hit_range = config.obstacle_half_width + config.player_half_width
        remaining: list[Obstacle] = []
        for obstacle in self.obstacles:
            z = obstacle.z - speed * dt
            if z <= 0.0:
                if (
                    self._invulnerable_s <= 0.0
                    and abs(obstacle.x - self.player_x) < hit_range
                ):
                    self.lives -= 1
                    self.hits += 1
                    self.speed_controller.slow(config.hit_slowdown)
                    self._invulnerable_s = config.invulnerable_s
                continue
            remaining.append(Obstacle(obstacle.x, z, obstacle.kind))
        self.obstacles = remaining

    def _spawn_obstacles(self, dt: float) -> None:
        self._spawn_timer += dt
        while self._spawn_timer >= self._spawn_interval():
            self._spawn_timer -= self._spawn_interval()
            x = self.rng.uniform(-SPAWN_X_LIMIT, SPAWN_X_LIMIT)
            kind = self.rng.choice(OBSTACLE_KINDS)
            self.obstacles.append(Obstacle(x, self.config.draw_distance, kind))

    def step(self, dt: float, steer: float, focus: float) -> None:
        if self.over:
            return

        config = self.config
        self.time_s += dt
        self.player_x = _clamp(
            self.player_x + steer * config.steer_speed * dt, -ROAD_LIMIT, ROAD_LIMIT
        )
        if self._invulnerable_s > 0.0:
            self._invulnerable_s = max(0.0, self._invulnerable_s - dt)

        speed = self.speed_controller.update(focus, dt)
        self.distance += speed * dt
        self._move_obstacles(speed, dt)
        self._spawn_obstacles(dt)

        chaser_speed = config.chaser_base_speed + config.chaser_ramp * self.time_s
        self.chaser_gap += (self.speed - chaser_speed) * dt
        self.chaser_gap = min(self.chaser_gap, config.chaser_start_gap * 1.5)

        if self.lives <= 0:
            self.over = True
            self.reason = "crashed"
        elif self.chaser_gap <= 0.0:
            self.over = True
            self.reason = "caught"
