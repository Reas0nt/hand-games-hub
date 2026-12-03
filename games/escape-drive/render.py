"""Pygame-ce drawing for Escape Drive.

This module only paints the state passed in through ``View``; it contains no
game rules, input handling or device access.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

import pygame

BLACK = (10, 12, 20)
WHITE = (240, 242, 250)
YELLOW = (255, 210, 90)
CYAN = (90, 220, 255)
GREEN = (110, 230, 140)
RED = (255, 100, 110)
SKY_TOP = (26, 18, 58)
SKY_BOTTOM = (238, 112, 88)
HILL_FAR = (62, 46, 92)
HILL_NEAR = (34, 30, 62)
LANE = (230, 214, 140)


@dataclass
class View:
    distance: float
    draw_distance: float
    player_x: float
    speed: float
    focus: float
    steer: float
    state: str
    eeg_status: str
    chaser_gap: float
    chaser_max_gap: float
    lives: int
    score: int
    time_s: float
    obstacles: Iterable[Any]
    rgb: Any = None
    hand: tuple[float, float] | None = None
    camera_available: bool = False
    message: str = ""


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def format_time(seconds: float) -> str:
    total = int(max(0.0, seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def eeg_status(state: Any, poor_limit: int) -> str:
    if state.simulated:
        return "SIM"
    if not state.connected:
        return "DISCONNECTED"
    if state.attention is None or state.poor_signal is None:
        return "NO SIGNAL"
    if state.poor_signal >= poor_limit:
        return "NO SIGNAL"
    return "CONNECTED"


def _road_t(z: float, draw_distance: float) -> float:
    return 1.0 - _clamp(z / max(draw_distance, 1e-6), 0.0, 1.0)


def _road_y(t: float, horizon: int, bottom: int) -> int:
    return int(horizon + (bottom - horizon) * t**1.6)


def _road_half(t: float, width: int) -> int:
    return int(width * (0.025 + 0.43 * t))


class Renderer:
    """Draws the road, HUD and menu panels on an existing pygame surface."""

    def __init__(self, screen: pygame.Surface) -> None:
        self.screen = screen
        self.font = pygame.font.SysFont(None, 22)
        self.small = pygame.font.SysFont(None, 16)
        self.big = pygame.font.SysFont(None, 46)

    def _gradient(self, top: int, bottom: int, upper: tuple[int, int, int], lower: tuple[int, int, int]) -> None:
        width = self.screen.get_width()
        height = max(1, bottom - top)
        for y in range(max(0, top), max(0, bottom)):
            ratio = (y - top) / height
            color = tuple(int(upper[i] + (lower[i] - upper[i]) * ratio) for i in range(3))
            pygame.draw.line(self.screen, color, (0, y), (width, y))

    def draw_panel(
        self,
        title: str,
        lines: list[str],
        selected: int | None = None,
        progress: float = 0.0,
        footer: str = "",
    ) -> None:
        width, height = self.screen.get_size()
        self._gradient(0, height, SKY_TOP, (48, 30, 66))
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((8, 10, 20, 210))
        self.screen.blit(overlay, (0, 0))

        title_surface = self.big.render(title, True, YELLOW)
        self.screen.blit(title_surface, title_surface.get_rect(center=(width // 2, height // 6)))

        y = height // 3
        for index, line in enumerate(lines):
            active = index == selected
            if active:
                pygame.draw.rect(
                    self.screen, (70, 58, 110), (width // 2 - 250, y - 6, 500, 36), border_radius=6
                )
            text = self.font.render(line, True, YELLOW if active else WHITE)
            self.screen.blit(text, text.get_rect(center=(width // 2, y + 12)))
            y += 48

        if progress > 0.0:
            bar = pygame.Rect(width // 2 - 160, height - 110, 320, 12)
            pygame.draw.rect(self.screen, (60, 64, 80), bar)
            fill = pygame.Rect(bar.x, bar.y, int(bar.width * _clamp(progress, 0.0, 1.0)), bar.height)
            pygame.draw.rect(self.screen, CYAN, fill)

        if footer:
            hint = self.small.render(footer, True, WHITE)
            self.screen.blit(hint, hint.get_rect(center=(width // 2, height - 32)))
        pygame.display.flip()

    def _sky(self, width: int, horizon: int) -> None:
        self._gradient(0, horizon, SKY_TOP, SKY_BOTTOM)
        sun = (int(width * 0.72), max(20, horizon - 52))
        pygame.draw.circle(self.screen, (255, 224, 130), sun, 34)
        for offset in (8, 18, 28):
            pygame.draw.line(
                self.screen,
                SKY_BOTTOM,
                (sun[0] - 40, sun[1] + offset),
                (sun[0] + 40, sun[1] + offset),
                4,
            )

    def _hills(self, width: int, horizon: int, distance: float) -> None:
        for layer in range(2):
            points = [(0, horizon + 24)]
            for x in range(0, width + 20, 20):
                wave = math.sin((x + distance * (0.10 + layer * 0.06)) / (90 + layer * 55))
                y = horizon - 18 - layer * 20 + wave * (20 + layer * 12)
                points.append((x, int(y)))
            points.extend([(width, horizon + 24), (0, horizon + 24)])
            pygame.draw.polygon(self.screen, HILL_FAR if layer == 0 else HILL_NEAR, points)

    def _road(self, width: int, horizon: int, bottom: int, distance: float, draw_distance: float) -> None:
        for y in range(horizon, bottom):
            t = (y - horizon) / max(1, bottom - horizon)
            half = _road_half(t, width)
            band = int((distance + (1.0 - t) * draw_distance) / 14.0) % 2
            color = (44, 44, 56) if band else (37, 37, 48)
            pygame.draw.line(self.screen, color, (width // 2 - half, y), (width // 2 + half, y))

        for side in (-1, 1):
            edge = [
                (width // 2 + side * _road_half(_road_t(z, draw_distance), width),
                 _road_y(_road_t(z, draw_distance), horizon, bottom))
                for z in range(0, int(draw_distance) + 1, 10)
            ]
            pygame.draw.lines(self.screen, LANE, False, edge, 2)

        step = 14.0
        z = -(distance % step)
        while z < draw_distance:
            z0 = max(0.0, z)
            z1 = min(draw_distance, z + step * 0.55)
            if z1 > z0:
                t0 = _road_t(z0, draw_distance)
                t1 = _road_t(z1, draw_distance)
                y0 = _road_y(t0, horizon, bottom)
                y1 = _road_y(t1, horizon, bottom)
                width0 = _road_half(t0, width)
                width1 = _road_half(t1, width)
                thickness = max(1, int(4 * t0))
                for fraction in (-0.5, 0.5):
                    pygame.draw.line(
                        self.screen,
                        LANE,
                        (int(width // 2 + fraction * width0), y0),
                        (int(width // 2 + fraction * width1), y1),
                        thickness,
                    )
            z += step

    def _obstacles(self, width: int, horizon: int, bottom: int, draw_distance: float, obstacles: Iterable[Any]) -> None:
        for obstacle in obstacles:
            z = float(obstacle.z)
            if z <= 0.0 or z >= draw_distance:
                continue
            t = _road_t(z, draw_distance)
            y = _road_y(t, horizon, bottom)
            half = _road_half(t, width)
            scale = max(0.10, t)
            block_w = max(6, int(width * 0.08 * scale + 6))
            block_h = max(8, int(150 * scale * scale + 8))
            center_x = int(width // 2 + float(obstacle.x) * half * 0.72)
            rect = pygame.Rect(center_x - block_w // 2, y - block_h, block_w, block_h)
            pygame.draw.rect(self.screen, (150, 62, 72), rect)
            pygame.draw.rect(self.screen, (255, 172, 92), rect, 2)
            pygame.draw.line(
                self.screen,
                YELLOW,
                (rect.x + 3, rect.y + 5),
                (rect.right - 3, rect.bottom - 5),
                2,
            )

    def _dashboard(self, width: int, height: int, player_x: float, steer: float) -> None:
        dash_top = int(height * 0.84)
        pygame.draw.polygon(
            self.screen,
            (26, 30, 42),
            [(0, height), (0, dash_top), (width, dash_top), (width, height)],
        )
        center = width // 2 + int(player_x * width * 0.16)
        pygame.draw.polygon(
            self.screen,
            (48, 54, 72),
            [
                (center - int(width * 0.18), height),
                (center - int(width * 0.10), dash_top),
                (center + int(width * 0.10), dash_top),
                (center + int(width * 0.18), height),
            ],
        )
        bar = pygame.Rect(width // 2 - 110, height - 30, 220, 8)
        pygame.draw.rect(self.screen, (70, 74, 92), bar)
        marker_x = bar.x + int(bar.width * _clamp((steer + 1.0) / 2.0, 0.0, 1.0))
        pygame.draw.line(self.screen, CYAN, (marker_x, bar.y - 4), (marker_x, bar.bottom + 4), 3)

    def _chaser(self, width: int, gap: float, max_gap: float) -> None:
        rect = pygame.Rect(width // 2 - 140, 12, 280, 92)
        pygame.draw.rect(self.screen, (6, 8, 16), rect)
        pygame.draw.rect(self.screen, (120, 126, 160), rect, 2)
        closeness = 1.0 - _clamp(gap / max(max_gap, 1e-6), 0.0, 1.0)
        center = (rect.centerx, rect.centery + 8)
        radius = int(8 + closeness * 38)
        pygame.draw.circle(self.screen, (70, 34, 92), center, radius + 6)
        pygame.draw.circle(self.screen, (22, 16, 38), center, radius)
        for index in range(8):
            angle = index * math.pi / 4
            point = (
                int(center[0] + math.cos(angle) * (radius + 12)),
                int(center[1] + math.sin(angle) * (radius + 12)),
            )
            pygame.draw.line(self.screen, (120, 70, 160), center, point, 2)
        label = self.small.render("REAR VIEW", True, WHITE)
        gap_text = self.small.render(f"CHASER GAP {max(0, int(gap))}", True, YELLOW)
        self.screen.blit(label, (rect.x + 8, rect.y + 6))
        self.screen.blit(gap_text, (rect.x + 8, rect.bottom - 20))

    def _hud(self, width: int, view: View) -> None:
        speed = self.big.render(f"{int(view.speed):03d}", True, WHITE)
        unit = self.small.render("SPEED", True, CYAN)
        self.screen.blit(speed, (18, 12))
        self.screen.blit(unit, (22, 58))

        status_color = {
            "SIM": CYAN,
            "CONNECTED": GREEN,
            "NO SIGNAL": YELLOW,
            "DISCONNECTED": RED,
        }.get(view.eeg_status, WHITE)
        lines = [
            (view.eeg_status, status_color),
            (f"DRIVE {view.state.upper()}", YELLOW),
            (f"LIVES {view.lives}", WHITE),
            (f"SCORE {view.score}", WHITE),
            (f"TIME {format_time(view.time_s)}", WHITE),
        ]
        for index, (text, color) in enumerate(lines):
            surface = self.small.render(text, True, color)
            self.screen.blit(surface, (18, 84 + index * 20))

        right = width - 250
        focus_text = self.small.render(f"FOCUS {int(_clamp(view.focus, 0.0, 1.0) * 100):03d}%", True, WHITE)
        self.screen.blit(focus_text, (right, 18))
        bar = pygame.Rect(right, 42, 220, 14)
        pygame.draw.rect(self.screen, (60, 64, 80), bar)
        fill = pygame.Rect(bar.x, bar.y, int(bar.width * _clamp(view.focus, 0.0, 1.0)), bar.height)
        bar_color = GREEN if view.focus >= 0.7 else YELLOW if view.focus >= 0.35 else RED
        pygame.draw.rect(self.screen, bar_color, fill)

    def _camera(self, width: int, height: int, view: View) -> None:
        rect = pygame.Rect(width - 232, height - 176, 216, 162)
        pygame.draw.rect(self.screen, (8, 10, 18), rect)
        if view.rgb is not None:
            try:
                shape = view.rgb.shape
                image = pygame.image.frombuffer(view.rgb.tobytes(), (shape[1], shape[0]), "RGB")
                self.screen.blit(pygame.transform.smoothscale(image, (rect.width, rect.height)), rect)
            except (AttributeError, ValueError, pygame.error):
                pass
        if view.hand is not None:
            x = rect.x + int(_clamp(view.hand[0], 0.0, 1.0) * rect.width)
            y = rect.y + int(_clamp(view.hand[1], 0.0, 1.0) * rect.height)
            pygame.draw.circle(self.screen, CYAN, (x, y), 7, 2)
        if not view.camera_available:
            hint = self.small.render("CAMERA OFF - USE LEFT/RIGHT", True, YELLOW)
            self.screen.blit(hint, (rect.x + 8, rect.y + 8))
        pygame.draw.rect(self.screen, (140, 146, 180), rect, 2)
        bar = pygame.Rect(rect.x + 12, rect.bottom - 18, rect.width - 24, 6)
        pygame.draw.rect(self.screen, (70, 74, 92), bar)
        marker_x = bar.x + int(bar.width * _clamp((view.steer + 1.0) / 2.0, 0.0, 1.0))
        pygame.draw.line(self.screen, CYAN, (marker_x, bar.y - 4), (marker_x, bar.bottom + 4), 3)

    def draw_game(self, view: View) -> None:
        width, height = self.screen.get_size()
        horizon = int(height * 0.35)
        bottom = int(height * 0.78)

        self._sky(width, horizon)
        self._hills(width, horizon, view.distance)
        self._road(width, horizon, bottom, view.distance, view.draw_distance)
        self._obstacles(width, horizon, bottom, view.draw_distance, view.obstacles)
        self._dashboard(width, height, view.player_x, view.steer)
        self._chaser(width, view.chaser_gap, view.chaser_max_gap)
        self._hud(width, view)
        self._camera(width, height, view)
        if view.message:
            hint = self.small.render(view.message, True, YELLOW)
            self.screen.blit(hint, (18, height - 24))
        pygame.display.flip()
