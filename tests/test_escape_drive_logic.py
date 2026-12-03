"""Tests for the pure Escape Drive game model."""

import random
import sys
from dataclasses import replace
from pathlib import Path

import pytest

GAME_DIR = Path(__file__).resolve().parents[1] / "games" / "escape-drive"
if str(GAME_DIR) not in sys.path:
    sys.path.insert(0, str(GAME_DIR))

from drive_logic import OBSTACLE_KINDS, DriveConfig, DriveWorld, Obstacle, SpeedController


def _accelerate(controller: SpeedController) -> SpeedController:
    for _ in range(4):
        controller.update(1.0, 1.0)
    return controller


def _interval_near(times: list[float], target: float) -> float:
    index = min(range(len(times) - 1), key=lambda i: abs(times[i] - target))
    return times[index + 1] - times[index]


def test_accelerating_above_high_focus_uses_max_speed():
    controller = SpeedController(DriveConfig())

    assert controller.update(1.0, 1.0) == pytest.approx(18.0)
    assert controller.state == "accelerating"
    for _ in range(3):
        controller.update(1.0, 1.0)
    assert controller.speed == pytest.approx(60.0)


def test_high_focus_interpolates_toward_the_max_speed():
    controller = _accelerate(SpeedController(DriveConfig()))

    for _ in range(5):
        controller.update(0.85, 1.0)

    # high_focus=0.70, so 0.85 requests the midpoint between cruise and max.
    assert controller.speed == pytest.approx(45.0)
    assert controller.state == "accelerating"


def test_cruising_band_moves_toward_cruise_speed():
    controller = SpeedController(DriveConfig())

    assert controller.update(0.5, 1.0) == pytest.approx(18.0)
    assert controller.state == "cruising"
    assert controller.update(0.5, 1.0) == pytest.approx(30.0)
    assert controller.update(0.5, 1.0) == pytest.approx(30.0)

    fast = _accelerate(SpeedController(DriveConfig()))
    assert fast.update(0.5, 1.0) == pytest.approx(42.0)
    assert fast.state == "cruising"


def test_coasting_below_low_focus_decelerates_to_zero():
    controller = _accelerate(SpeedController(DriveConfig()))

    # 0.25 is above brake_focus, so this is plain coasting.
    assert controller.update(0.25, 1.0) == pytest.approx(52.0)
    assert controller.state == "coasting"
    assert controller.braking is False

    for _ in range(10):
        controller.update(0.25, 1.0)
    assert controller.speed == 0.0


def test_brake_hold_then_release():
    controller = _accelerate(SpeedController(DriveConfig()))

    assert controller.update(0.1, 1.0) == pytest.approx(52.0)
    assert controller.braking is False
    assert controller.update(0.1, 1.0) == pytest.approx(17.0)
    assert controller.braking is True
    assert controller.state == "braking"

    assert controller.update(0.25, 1.0) == 0.0
    assert controller.braking is True
    assert controller.update(0.35, 1.0) == pytest.approx(18.0)
    assert controller.braking is False
    assert controller.state == "cruising"


def test_brake_timer_resets_when_focus_recovers():
    controller = _accelerate(SpeedController(DriveConfig()))

    controller.update(0.1, 1.0)
    controller.update(0.25, 1.0)
    controller.update(0.1, 1.0)

    assert controller.braking is False


def test_steering_is_clamped_and_score_tracks_distance():
    world = DriveWorld(DriveConfig(), random.Random(1))

    world.step(2.0, 1.0, 1.0)
    assert world.player_x == pytest.approx(1.0)

    world.step(2.0, -1.0, 1.0)
    assert world.player_x == pytest.approx(-1.0)
    assert world.score == int(world.distance)


def test_spawn_timing_uses_draw_distance_and_shrinking_interval():
    config = replace(
        DriveConfig(),
        chaser_start_gap=10000.0,
        chaser_base_speed=0.0,
        chaser_ramp=0.0,
        lives=100,
    )
    rng = random.Random(7)
    expected_x = random.Random(7).uniform(-0.85, 0.85)
    world = DriveWorld(config, rng)

    world.step(1.5, 0.0, 0.0)
    assert world.obstacles == []

    world.step(0.1, 0.0, 0.0)
    assert len(world.obstacles) == 1
    assert world.obstacles[0].x == pytest.approx(expected_x)
    assert world.obstacles[0].z == pytest.approx(config.draw_distance)

    times = [world.time_s]
    while world.time_s < 121.0:
        before = len(world.obstacles)
        world.step(0.1, 0.0, 0.0)
        if len(world.obstacles) > before:
            times.append(world.time_s)

    assert _interval_near(times, 60.0) == pytest.approx(1.075, abs=0.15)
    assert _interval_near(times, 120.0) == pytest.approx(0.55, abs=0.1)


def test_collision_costs_a_life_hits_slows_and_grants_invulnerability():
    config = DriveConfig()
    world = DriveWorld(config, random.Random(3))

    world.step(1.0, 0.0, 1.0)
    speed_before = world.speed
    world.obstacles = [Obstacle(world.player_x, 0.1)]
    world.step(0.1, 0.0, 1.0)

    assert world.lives == 2
    assert world.hits == 1
    assert world.speed == pytest.approx(
        (speed_before + config.accel * 0.1) * config.hit_slowdown
    )

    world.obstacles = [Obstacle(world.player_x, 0.1)]
    world.step(0.1, 0.0, 1.0)
    assert world.hits == 1
    assert world.lives == 2

    for _ in range(11):
        world.step(0.1, 0.0, 1.0)
    world.obstacles = [Obstacle(world.player_x, 0.1)]
    world.step(0.1, 0.0, 1.0)

    assert world.hits == 2
    assert world.lives == 1


def test_spawned_obstacles_get_a_known_kind_and_keep_it_while_moving():
    config = replace(DriveConfig(), chaser_start_gap=10000.0, lives=100)
    world = DriveWorld(config, random.Random(11))

    seen = set()
    for _ in range(400):
        world.step(0.1, 0.0, 0.5)
        for obstacle in world.obstacles:
            assert obstacle.kind in OBSTACLE_KINDS
            seen.add(obstacle.kind)
    assert len(seen) > 1

    world.obstacles = [Obstacle(0.5, 50.0, "barrels")]
    world.step(0.1, 0.0, 0.5)
    assert world.obstacles[0].kind == "barrels"


def test_obstacle_kind_defaults_to_the_first_kind():
    assert Obstacle(0.0, 10.0).kind == OBSTACLE_KINDS[0]


def test_invulnerability_is_exposed_after_a_hit():
    config = DriveConfig()
    world = DriveWorld(config, random.Random(3))
    assert world.invulnerable_s == 0.0

    world.obstacles = [Obstacle(world.player_x, 0.1)]
    world.step(0.1, 0.0, 1.0)

    assert world.invulnerable_s == pytest.approx(config.invulnerable_s)


def test_chaser_gap_catch_ends_the_game():
    world = DriveWorld(replace(DriveConfig(), chaser_start_gap=5.0), random.Random(4))

    world.step(1.0, 0.0, 0.0)

    assert world.chaser_gap <= 0
    assert world.over is True
    assert world.reason == "caught"


def test_zero_lives_ends_the_game_as_crashed():
    world = DriveWorld(replace(DriveConfig(), lives=1), random.Random(5))

    world.step(1.0, 0.0, 1.0)
    world.obstacles = [Obstacle(world.player_x, 0.1)]
    world.step(0.1, 0.0, 1.0)

    assert world.lives == 0
    assert world.over is True
    assert world.reason == "crashed"


def test_no_updates_after_game_over():
    world = DriveWorld(replace(DriveConfig(), chaser_start_gap=1.0), random.Random(6))

    world.step(1.0, 0.5, 0.0)
    assert world.over is True

    before = (
        world.distance,
        world.time_s,
        world.player_x,
        world.lives,
        world.hits,
        world.speed,
        world.chaser_gap,
        tuple((obstacle.x, obstacle.z) for obstacle in world.obstacles),
    )
    world.step(5.0, -1.0, 1.0)
    after = (
        world.distance,
        world.time_s,
        world.player_x,
        world.lives,
        world.hits,
        world.speed,
        world.chaser_gap,
        tuple((obstacle.x, obstacle.z) for obstacle in world.obstacles),
    )

    assert after == before
