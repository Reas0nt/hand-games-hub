"""Pygame-ce drawing for Escape Drive.

This module only paints the state passed in through ``View`` and the screen
helpers; it contains no game rules, input handling or device access.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

import pygame

from sprites import SpriteBank

# --- palette ---------------------------------------------------------------------

PANEL = (16, 14, 34)
WHITE = (242, 242, 250)
MUTED = (172, 168, 200)
DIM = (96, 92, 124)
YELLOW = (255, 206, 84)
ORANGE = (255, 146, 62)
CYAN = (84, 220, 255)
GREEN = (96, 226, 140)
RED = (255, 84, 104)
SKY_TOP = (14, 10, 40)
SKY_MID = (86, 30, 100)
SKY_LOW = (252, 124, 96)
HAZE = (176, 86, 118)
MOUNTAIN_FAR = (96, 44, 112)
MOUNTAIN_NEAR = (54, 26, 78)
GRASS_A = (46, 28, 68)
GRASS_B = (56, 36, 82)
ROAD_A = (56, 54, 74)
ROAD_B = (49, 47, 66)
RUMBLE_A = (236, 232, 244)
RUMBLE_B = (220, 52, 86)
LANE_COLOR = (252, 224, 140)
SKELETON = (0, 255, 200)

# --- projection --------------------------------------------------------------------

CAM_DEPTH = 19.0
ROAD_HALF_NEAR = 0.62  # road half width at z=0, as a fraction of the screen width
LANE_SCALE = 0.72  # same factor the obstacles use to map x in [-1, 1] onto the road
HORIZON = 0.41
BASE_Y = 0.84
STRIPE = 9.0
DASH = 14.0
PROP_SPACING = 26.0
PROP_X = 2.0
OBSTACLE_HALF_WIDTH = 0.18
PLAYER_HALF_WIDTH = 0.12
DANGER_Z = 70.0
SPEED_TO_KMH = 3.0

HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)
THUMB_TIP, INDEX_TIP = 4, 8

EEG_LABELS = {
    "SIM": ("EEG SIMULADO", CYAN),
    "CONNECTED": ("EEG CONECTADO", GREEN),
    "NO SIGNAL": ("EEG SIN SEÑAL", YELLOW),
    "DISCONNECTED": ("EEG DESCONECTADO", RED),
}
STATE_LABELS = {
    "accelerating": ("TURBO", GREEN),
    "cruising": ("CRUCERO", YELLOW),
    "coasting": ("PERDIENDO VELOCIDAD", ORANGE),
    "braking": ("FRENANDO", RED),
}


@dataclass
class CameraFeed:
    rgb: Any = None
    landmarks: Sequence[tuple[float, float]] | None = None
    hands: Sequence[Sequence[tuple[float, float]]] = ()
    hand: tuple[float, float] | None = None
    available: bool = False


@dataclass
class View:
    distance: float
    draw_distance: float
    player_x: float
    speed: float
    max_speed: float
    focus: float
    steer: float
    state: str
    eeg_status: str
    chaser_gap: float
    chaser_max_gap: float
    lives: int
    max_lives: int
    score: int
    time_s: float
    obstacles: Iterable[Any]
    camera: CameraFeed = field(default_factory=CameraFeed)
    steer_zone: tuple[float, float, float] = (0.5, 0.25, 0.12)  # center, half range, dead zone
    focus_marks: tuple[float, float, float] = (0.20, 0.35, 0.70)  # brake, low, high
    wheel_state: Any = None
    horn: bool = False
    invulnerable: bool = False
    hit_flash: float = 0.0
    countdown: float | None = None
    simulated_hint: bool = False
    message: str = ""


@dataclass
class MenuItem:
    label: str
    hint: str
    icon: str


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = _clamp(t, 0.0, 1.0)
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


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


def _depth_scale(z: float) -> float:
    return CAM_DEPTH / max(z + CAM_DEPTH, 1e-3)


class Renderer:
    """Draws the road, HUD and every screen on an existing pygame surface."""

    def __init__(self, screen: pygame.Surface) -> None:
        self.screen = screen
        self.sprites = SpriteBank()
        self._size = (0, 0)
        self._text_cache: dict[tuple[int, str, tuple[int, int, int]], pygame.Surface] = {}
        self._sky: pygame.Surface | None = None
        self._vignette: pygame.Surface | None = None
        self._sheen: pygame.Surface | None = None
        self._slot_blend: dict[str, float] = {"left": 0.0, "right": 0.0}
        self._slot_locked: dict[str, bool] = {"left": False, "right": False}
        self._slot_flash: dict[str, float] = {"left": 0.0, "right": 0.0}
        self._horn_pulse = 0.0
        self._last_cockpit_at: float | None = None
        self._layout()

    # --- layout and primitives ---------------------------------------------------

    def _layout(self) -> None:
        width, height = self.screen.get_size()
        self._size = (width, height)
        self.u = max(0.6, min(width / 960, height / 640))
        names = "segoeui,arial,dejavusans,freesans"

        def font(size: int, bold: bool = False) -> pygame.font.Font:
            return pygame.font.SysFont(names, max(10, int(size * self.u)), bold=bold)

        self.f_huge = font(78, True)
        self.f_big = font(44, True)
        self.f_title = font(28, True)
        self.f_mid = font(20, True)
        self.f_body = font(18)
        self.f_small = font(14, True)
        self.horizon = int(height * HORIZON)
        self.base_y = int(height * BASE_Y)
        self._sky = None
        self._vignette = None
        self._sheen = None
        self._text_cache.clear()

    def _check_size(self) -> None:
        if self.screen.get_size() != self._size:
            self._layout()

    def _px(self, value: float) -> int:
        return max(1, int(value * self.u))

    def _render_text(self, font: pygame.font.Font, text: str, color) -> pygame.Surface:
        key = (id(font), text, tuple(color))
        surface = self._text_cache.get(key)
        if surface is None:
            if len(self._text_cache) > 400:
                self._text_cache.clear()
            surface = font.render(text, True, color)
            self._text_cache[key] = surface
        return surface

    def _text(self, font, text: str, color, pos, anchor: str = "topleft", shadow: bool = True) -> pygame.Rect:
        surface = self._render_text(font, text, color)
        rect = surface.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        if shadow:
            back = self._render_text(font, text, (0, 0, 0))
            offset = self._px(2)
            self.screen.blit(back, rect.move(offset, offset))
        self.screen.blit(surface, rect)
        return rect

    def _wrap(self, font, text: str, width: int) -> list[str]:
        lines: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            if current and font.size(candidate)[0] > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines

    def _panel(self, rect: pygame.Rect, alpha: int = 200, border=(110, 100, 170), fill=PANEL, radius: int | None = None, width: int | None = None) -> None:
        radius = self._px(14) if radius is None else radius
        surface = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(surface, (*fill, alpha), surface.get_rect(), border_radius=radius)
        self.screen.blit(surface, rect.topleft)
        if border is not None:
            pygame.draw.rect(self.screen, border, rect, width or self._px(2), border_radius=radius)

    def _overlay(self, color, alpha: int, rect: pygame.Rect | None = None) -> None:
        rect = rect or self.screen.get_rect()
        surface = pygame.Surface(rect.size, pygame.SRCALPHA)
        surface.fill((*color, max(0, min(255, alpha))))
        self.screen.blit(surface, rect.topleft)

    def _ring(self, center, r_out: float, r_in: float, start_deg: float, end_deg: float, color) -> None:
        """Filled annulus sector, angles in degrees, counter-clockwise from 3 o'clock."""
        if abs(end_deg - start_deg) < 0.5:
            return
        steps = max(4, int(abs(end_deg - start_deg) / 4))
        outer, inner = [], []
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            outer.append((center[0] + math.cos(a) * r_out, center[1] - math.sin(a) * r_out))
            inner.append((center[0] + math.cos(a) * r_in, center[1] - math.sin(a) * r_in))
        pygame.draw.polygon(self.screen, color, outer + inner[::-1])

    def _progress_ring(self, center, radius: float, thickness: float, progress: float, color, track=(60, 56, 90)) -> None:
        self._ring(center, radius, radius - thickness, 0, 360, track)
        if progress > 0.0:
            self._ring(center, radius, radius - thickness, 90, 90 - 360 * _clamp(progress, 0.0, 1.0), color)

    def _bar(self, rect: pygame.Rect, progress: float, color, track=(52, 48, 80)) -> None:
        radius = rect.height // 2
        pygame.draw.rect(self.screen, track, rect, border_radius=radius)
        fill = rect.copy()
        fill.width = int(rect.width * _clamp(progress, 0.0, 1.0))
        if fill.width > 0:
            pygame.draw.rect(self.screen, color, fill, border_radius=radius)

    def _pill(self, text: str, color, pos, anchor: str = "topleft", font=None) -> pygame.Rect:
        font = font or self.f_small
        surface = self._render_text(font, text, color)
        pad_x, pad_y = self._px(10), self._px(4)
        rect = pygame.Rect(0, 0, surface.get_width() + pad_x * 2, surface.get_height() + pad_y * 2)
        setattr(rect, anchor, (int(pos[0]), int(pos[1])))
        self._panel(rect, alpha=220, border=color, fill=(12, 10, 26), radius=rect.height // 2)
        self.screen.blit(surface, surface.get_rect(center=rect.center))
        return rect

    def _heart(self, center, size: float, color, filled: bool = True) -> None:
        points = []
        for i in range(32):
            t = i / 32 * math.tau
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            points.append((center[0] + x * size / 34, center[1] - y * size / 34))
        pygame.draw.polygon(self.screen, color, points, 0 if filled else self._px(2))

    def _bolt(self, center, size: float, color) -> None:
        x, y = center
        s = size
        points = [(x + 0.1 * s, y - 0.5 * s), (x - 0.3 * s, y + 0.05 * s), (x - 0.02 * s, y + 0.05 * s),
                  (x - 0.15 * s, y + 0.5 * s), (x + 0.3 * s, y - 0.1 * s), (x + 0.02 * s, y - 0.1 * s)]
        pygame.draw.polygon(self.screen, color, points)

    def _icon(self, name: str, center, size: float, color) -> None:
        x, y = int(center[0]), int(center[1])
        s = size
        line = max(2, int(s * 0.09))
        if name == "play":
            pygame.draw.polygon(self.screen, color, [(x - 0.3 * s, y - 0.4 * s), (x - 0.3 * s, y + 0.4 * s), (x + 0.42 * s, y)])
        elif name == "hand":
            palm = pygame.Rect(0, 0, int(0.56 * s), int(0.5 * s))
            palm.midtop = (x, int(y - 0.05 * s))
            pygame.draw.rect(self.screen, color, palm, border_radius=int(0.16 * s))
            for i, height in enumerate((0.42, 0.5, 0.48, 0.38)):
                fx = palm.x + int((i + 0.5) * palm.width / 4)
                pygame.draw.line(self.screen, color, (fx, palm.y + 2), (fx, int(palm.y - height * s * 0.8)), max(3, int(s * 0.11)))
            pygame.draw.line(self.screen, color, (palm.x + 2, palm.centery), (int(palm.x - 0.2 * s), int(palm.y - 0.02 * s)), max(3, int(s * 0.11)))
        elif name == "eeg":
            pygame.draw.circle(self.screen, color, (x, y), int(0.46 * s), line)
            points = []
            for i in range(25):
                t = i / 24
                amp = 0.22 * s * math.sin(t * math.pi) * (1.0 if i % 6 else 1.6)
                points.append((x - 0.36 * s + t * 0.72 * s, y + math.sin(t * math.tau * 2.5) * amp))
            pygame.draw.lines(self.screen, color, False, points, line)
        elif name in ("toggle_on", "toggle_off"):
            rect = pygame.Rect(0, 0, int(0.9 * s), int(0.46 * s))
            rect.center = (x, y)
            on = name == "toggle_on"
            pygame.draw.rect(self.screen, color if on else DIM, rect, 0 if on else line, border_radius=rect.height // 2)
            knob_x = rect.right - rect.height // 2 if on else rect.x + rect.height // 2
            pygame.draw.circle(self.screen, (20, 18, 40) if on else color, (knob_x, y), int(rect.height * 0.36))
        elif name == "check":
            pygame.draw.circle(self.screen, color, (x, y), int(0.46 * s), line)
            pygame.draw.lines(self.screen, color, False, [(x - 0.22 * s, y), (x - 0.05 * s, y + 0.18 * s), (x + 0.24 * s, y - 0.18 * s)], line + 1)
        elif name == "exit":
            door = pygame.Rect(0, 0, int(0.5 * s), int(0.8 * s))
            door.center = (int(x - 0.12 * s), y)
            pygame.draw.rect(self.screen, color, door, line, border_radius=int(0.05 * s))
            pygame.draw.line(self.screen, color, (x, y), (int(x + 0.45 * s), y), line)
            pygame.draw.polygon(self.screen, color, [(x + 0.48 * s, y), (x + 0.3 * s, y - 0.15 * s), (x + 0.3 * s, y + 0.15 * s)])
        elif name == "storm":
            for dx, dy, r in ((-0.2, 0.0, 0.2), (0.05, -0.12, 0.26), (0.26, 0.02, 0.18)):
                pygame.draw.circle(self.screen, color, (int(x + dx * s), int(y + dy * s - 0.1 * s)), int(r * s))
            self._bolt((x, y + 0.28 * s), 0.5 * s, YELLOW)
        elif name == "pinch":
            pygame.draw.arc(self.screen, color, (x - 0.45 * s, y - 0.5 * s, 0.7 * s, 0.9 * s), 0.2, 2.6, line)
            pygame.draw.arc(self.screen, color, (x - 0.25 * s, y - 0.1 * s, 0.7 * s, 0.6 * s), 3.4, 5.9, line)
            pygame.draw.circle(self.screen, YELLOW, (int(x + 0.2 * s), int(y + 0.0 * s)), max(3, int(0.1 * s)))

    # --- scene ---------------------------------------------------------------------

    def _project(self, z: float) -> tuple[float, int, float]:
        scale = _depth_scale(z)
        y = int(self.horizon + (self.base_y - self.horizon) * scale)
        half = ROAD_HALF_NEAR * self._size[0] * scale
        return scale, y, half

    def _build_sky(self) -> pygame.Surface:
        width, _ = self._size
        horizon = self.horizon
        sky = pygame.Surface((width, horizon + 2))
        for y in range(horizon + 2):
            t = y / max(1, horizon)
            color = _mix(SKY_TOP, SKY_MID, t / 0.6) if t < 0.6 else _mix(SKY_MID, SKY_LOW, (t - 0.6) / 0.4)
            pygame.draw.line(sky, color, (0, y), (width, y))
        rng = random.Random(7)
        for _ in range(int(width * horizon / 5000)):
            sx, sy = rng.randrange(width), rng.randrange(int(horizon * 0.6))
            shade = rng.randrange(120, 255)
            sky.set_at((sx, sy), (shade, shade, min(255, shade + 20)))
        radius = int(horizon * 0.34)
        center = (width // 2, int(horizon * 0.92))
        glow = pygame.Surface((radius * 4, radius * 4), pygame.SRCALPHA)
        for i in range(12, 0, -1):
            pygame.draw.circle(glow, (255, 140, 120, 9), (radius * 2, radius * 2), int(radius * (1 + i * 0.08)))
        sky.blit(glow, (center[0] - radius * 2, center[1] - radius * 2))
        for dy in range(-radius, radius + 1):
            y = center[1] + dy
            if y < 0 or y >= horizon + 2:
                continue
            t = (dy + radius) / (2 * radius)
            # Retro sun with horizontal cuts growing toward the bottom.
            if t > 0.55 and int((t - 0.55) * 60) % 3 == 0:
                continue
            half = int(math.sqrt(max(0, radius * radius - dy * dy)))
            pygame.draw.line(sky, _mix((255, 236, 140), (255, 84, 140), t), (center[0] - half, y), (center[0] + half, y))
        return sky

    def _mountains(self, distance: float, player_x: float) -> None:
        width, _ = self._size
        horizon = self.horizon
        for layer, color in enumerate((MOUNTAIN_FAR, MOUNTAIN_NEAR)):
            shift = distance * (0.04 + layer * 0.05) + player_x * (30 + layer * 40) * self.u
            amp = horizon * (0.16 - layer * 0.06)
            points = [(0, horizon + 2)]
            step = max(8, width // 80)
            for x in range(0, width + step, step):
                wx = (x + shift) / (width * 0.25)
                peak = abs(math.sin(wx * 1.3 + layer)) * 0.6 + abs(math.sin(wx * 3.1 + 2 * layer)) * 0.3 + math.sin(wx * 7.0) * 0.06
                points.append((x, int(horizon - amp * peak - layer * 4)))
            points.append((width, horizon + 2))
            pygame.draw.polygon(self.screen, color, points)

    def _road(self, distance: float, player_x: float, draw_distance: float) -> None:
        width, height = self._size
        center_x = width / 2
        span = self.base_y - self.horizon
        fog_far = draw_distance * 1.25
        fill = self.screen.fill
        for y in range(self.horizon, height):
            scale = (y - self.horizon + 0.5) / span
            z = CAM_DEPTH / scale - CAM_DEPTH
            world = distance + z
            fog = _clamp(z / fog_far, 0.0, 1.0) ** 0.7
            band = int(world / STRIPE) % 2
            fill(_mix(GRASS_A if band else GRASS_B, HAZE, fog), (0, y, width, 1))
            half = ROAD_HALF_NEAR * width * scale
            center = center_x - player_x * LANE_SCALE * half
            rumble = max(1.0, half * 0.08)
            fill(_mix(RUMBLE_A if band else RUMBLE_B, HAZE, fog), (int(center - half - rumble), y, int(2 * (half + rumble)) + 1, 1))
            fill(_mix(ROAD_A if band else ROAD_B, HAZE, fog), (int(center - half), y, int(2 * half) + 1, 1))
            if (world / DASH) % 1.0 < 0.5:
                lane_w = max(1, int(half * 0.03))
                color = _mix(LANE_COLOR, HAZE, fog)
                for fraction in (-1 / 3, 1 / 3):
                    fill(color, (int(center + fraction * half - lane_w / 2), y, lane_w, 1))

    def _props(self, distance: float, draw_distance: float) -> list[tuple[float, str, float]]:
        items = []
        first = int(distance // PROP_SPACING) + 1
        last = int((distance + draw_distance) // PROP_SPACING)
        for k in range(first, last + 1):
            z = k * PROP_SPACING - distance
            jitter = ((k * 37) % 7) / 7 * 0.4
            if k % 3 == 0:
                items.append((z, "lamp", -(PROP_X - 0.2)))
                items.append((z, "lamp_r", PROP_X - 0.2))
            else:
                items.append((z, "palm", -(PROP_X + jitter)))
                items.append((z + PROP_SPACING / 2, "palm_r", PROP_X + 0.4 - jitter))
        return items

    def _shadow(self, midbottom, width: int) -> None:
        if width < 6:
            return
        rect = pygame.Rect(0, 0, int(width * 1.1), max(3, int(width * 0.16)))
        rect.center = (midbottom[0], midbottom[1] - rect.height // 4)
        surface = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.ellipse(surface, (0, 0, 0, 90), surface.get_rect())
        self.screen.blit(surface, rect.topleft)

    def _world_sprite(self, z: float, name: str, x: float, player_x: float, draw_distance: float, danger: bool = False) -> None:
        if z <= 0.4:
            return
        scale, y, half = self._project(z)
        screen_x = self._size[0] / 2 + (x - player_x) * LANE_SCALE * half
        if name.startswith("lamp"):
            width = int(half * 0.32)
            anchor = 0.24 if name == "lamp" else 0.76
        elif name.startswith("palm"):
            width = int(half * 0.62)
            anchor = 0.47 if name == "palm" else 0.53
        else:
            width = int(2 * OBSTACLE_HALF_WIDTH * LANE_SCALE * half)
            anchor = 0.5
        if width < 3:
            return
        image = self.sprites.get(name, width)
        left = int(screen_x - image.get_width() * anchor)
        if left > self._size[0] or left + image.get_width() < 0:
            return
        fog = _clamp(z / (draw_distance * 1.25), 0.0, 1.0) ** 0.7
        if fog > 0.25:
            image = image.copy()
            image.set_alpha(int(255 * (1.0 - fog * 0.85)))
        if not name.startswith(("lamp", "palm")):
            self._shadow((int(screen_x), y), image.get_width())
        self.screen.blit(image, (left, y - image.get_height()))
        if danger:
            pulse = 0.5 + 0.5 * math.sin(time.monotonic() * 14)
            size = max(8, int(image.get_width() * 0.22))
            tip = (int(screen_x), y - image.get_height() - self._px(6))
            color = _mix(RED, YELLOW, pulse)
            pygame.draw.polygon(self.screen, color, [(tip[0] - size // 2, tip[1] - size), (tip[0] + size // 2, tip[1] - size), tip])

    def _scene(self, distance: float, player_x: float, draw_distance: float, obstacles: Iterable[Any] = ()) -> None:
        if self._sky is None:
            self._sky = self._build_sky()
        self.screen.blit(self._sky, (0, 0))
        self._mountains(distance, player_x)
        self._road(distance, player_x, draw_distance)
        items = [(z, name, x, False) for z, name, x in self._props(distance, draw_distance)]
        hit_range = OBSTACLE_HALF_WIDTH + PLAYER_HALF_WIDTH
        for obstacle in obstacles:
            z = float(obstacle.z)
            danger = z < DANGER_Z and abs(float(obstacle.x) - player_x) < hit_range
            items.append((z, getattr(obstacle, "kind", "cones"), float(obstacle.x), danger))
        items.sort(key=lambda item: -item[0])
        for z, name, x, danger in items:
            if z < draw_distance:
                self._world_sprite(z, name, x, player_x, draw_distance, danger)

    def _cockpit(self, view: View, shake: tuple[float, float]) -> None:
        """Draw the first-person car hood, windshield frame, dashboard and steering wheel."""
        width, height = self._size
        sx, sy = shake
        speed_ratio = _clamp(view.speed / max(view.max_speed, 1.0), 0.0, 1.0)
        bob = math.sin(view.distance * 2.1) * self._px(2.4) * speed_ratio
        lean = -view.steer * self._px(14)

        hood_top = int(height * 0.725 + bob + sy)
        dash_y = int(height * 0.785 + bob * 0.6 + sy)
        hood_cx = width // 2 + int(lean * 0.45 + sx)

        # --- car hood visible through lower windshield ---
        far_hw = int(width * 0.165)
        near_hw = int(width * 0.285)
        hood_dark = (146, 22, 46)
        hood_body = (212, 38, 66)
        hood_hi = (244, 92, 114)
        invuln_blink = view.invulnerable and int(time.monotonic() * 12) % 2 == 0
        if invuln_blink:
            hood_body = (248, 72, 92)

        hood_poly = [
            (hood_cx - near_hw, dash_y + self._px(14)),
            (hood_cx - far_hw, hood_top + self._px(4)),
            (hood_cx - int(far_hw * 0.65), hood_top),
            (hood_cx + int(far_hw * 0.65), hood_top),
            (hood_cx + far_hw, hood_top + self._px(4)),
            (hood_cx + near_hw, dash_y + self._px(14)),
        ]
        pygame.draw.polygon(self.screen, hood_dark, [(x, y - self._px(3)) for x, y in hood_poly])
        pygame.draw.polygon(self.screen, hood_body, hood_poly)
        # Subtle metallic front highlight and hood creases.
        pygame.draw.line(
            self.screen,
            hood_hi,
            (hood_cx - int(far_hw * 0.78), hood_top + self._px(3)),
            (hood_cx + int(far_hw * 0.78), hood_top + self._px(3)),
            self._px(2),
        )
        for side in (-1, 1):
            pygame.draw.line(
                self.screen,
                hood_dark,
                (hood_cx + side * int(far_hw * 0.62), hood_top + self._px(4)),
                (hood_cx + side * int(near_hw * 0.72), dash_y + self._px(8)),
                self._px(2),
            )
        # Twin white racing stripes converging toward the horizon.
        for side in (-1, 1):
            in_top = hood_cx + side * self._px(8)
            out_top = hood_cx + side * self._px(24)
            in_bot = hood_cx + side * self._px(12)
            out_bot = hood_cx + side * self._px(36)
            pygame.draw.polygon(
                self.screen,
                (244, 242, 248),
                [(in_top, hood_top + self._px(1)), (out_top, hood_top + self._px(1)), (out_bot, dash_y + self._px(12)), (in_bot, dash_y + self._px(12))],
            )

        # --- subtle windshield glass sheen (cached per screen size) ---
        if self._sheen is None:
            sheen = pygame.Surface((width, height), pygame.SRCALPHA)
            sheen_h = int(height * 0.80)
            pygame.draw.polygon(
                sheen,
                (210, 226, 255, 16),
                [(int(width * 0.05), 0), (int(width * 0.13), 0), (int(width * 0.04), sheen_h), (0, sheen_h)],
            )
            pygame.draw.polygon(
                sheen,
                (210, 226, 255, 14),
                [(int(width * 0.90), 0), (int(width * 0.95), 0), (width, int(sheen_h * 0.7)), (int(width * 0.96), int(sheen_h * 0.7))],
            )
            self._sheen = sheen
        self.screen.blit(self._sheen, (0, 0))

        # --- roof visor, A-pillars and mirror stalk ---
        pillar_dark = (14, 15, 24)
        pillar_trim = (44, 48, 68)
        roof_h = self._px(16)
        pygame.draw.rect(self.screen, pillar_dark, (0, 0, width, roof_h))
        pygame.draw.line(self.screen, pillar_trim, (0, roof_h), (width, roof_h), self._px(2))
        # Left A-pillar.
        l_pillar = [(0, 0), (self._px(44), 0), (self._px(18), dash_y + self._px(16)), (0, dash_y + self._px(16))]
        pygame.draw.polygon(self.screen, pillar_dark, l_pillar)
        pygame.draw.line(self.screen, pillar_trim, l_pillar[1], l_pillar[2], self._px(2))
        # Right A-pillar.
        r_pillar = [(width, 0), (width - self._px(44), 0), (width - self._px(18), dash_y + self._px(16)), (width, dash_y + self._px(16))]
        pygame.draw.polygon(self.screen, pillar_dark, r_pillar)
        pygame.draw.line(self.screen, pillar_trim, r_pillar[1], r_pillar[2], self._px(2))
        # Rearview mirror stalk attached to roof header.
        stalk_w = self._px(10)
        pygame.draw.rect(self.screen, (26, 28, 42), (width // 2 - stalk_w // 2, roof_h - 2, stalk_w, self._px(18)))

        # --- sculpted dashboard shell ---
        dash_top = [
            (0, dash_y + self._px(4)),
            (int(width * 0.14), dash_y - self._px(8)),
            (int(width * 0.34), dash_y - self._px(6)),
            (int(width * 0.42), dash_y + self._px(4)),
            (int(width * 0.58), dash_y + self._px(4)),
            (int(width * 0.66), dash_y - self._px(6)),
            (int(width * 0.86), dash_y - self._px(8)),
            (width, dash_y + self._px(4)),
        ]
        dash_poly = dash_top + [(width, height), (0, height)]
        pygame.draw.polygon(self.screen, (18, 20, 32), dash_poly)
        # Subtle lower panel depth strip.
        lower_y = dash_y + self._px(28)
        pygame.draw.polygon(self.screen, (12, 13, 22), [(0, lower_y), (width, lower_y), (width, height), (0, height)])
        # Ambient cockpit LED accent line reacting to drive state / hit.
        accent = STATE_LABELS.get(view.state, ("", CYAN))[1]
        if view.hit_flash > 0.0 or invuln_blink:
            accent = RED
        pygame.draw.lines(self.screen, (42, 46, 66), False, dash_top, self._px(5))
        pygame.draw.lines(self.screen, accent, False, [(x, y + self._px(5)) for x, y in dash_top], self._px(2))

        # --- rotating sports steering wheel ---
        wheel_size = self._px(240)
        wheel_img = self.sprites.get("wheel", wheel_size)
        angle = -_clamp(view.steer, -1.0, 1.0) * 68.0
        if abs(angle) > 0.3:
            wheel_img = pygame.transform.rotozoom(wheel_img, angle, 1.0)
        wheel_center = (int(width // 2 + sx), int(height * 0.915 + bob * 0.4 + sy))
        # Steering column housing behind the center hub.
        col_w = self._px(78)
        pygame.draw.rect(
            self.screen,
            (10, 11, 18),
            (wheel_center[0] - col_w // 2, wheel_center[1] - self._px(54), col_w, height - wheel_center[1] + self._px(58)),
            border_radius=self._px(14),
        )
        self.screen.blit(wheel_img, wheel_img.get_rect(center=wheel_center))
        self._driver_hand(view, wheel_center, wheel_size, angle)

    def _driver_hand(
        self,
        view: View,
        wheel_center: tuple[int, int],
        wheel_size: int,
        wheel_angle: float,
    ) -> None:
        """Draw both hands: free-floating when open, magnetized onto the rim on grab, plus center horn."""
        now = time.monotonic()
        first_frame = self._last_cockpit_at is None
        dt = 0.0 if first_frame else min(0.05, max(0.0, now - self._last_cockpit_at))
        self._last_cockpit_at = now

        ws = view.wheel_state
        slots = {
            "left": ws.left if ws is not None else None,
            "right": ws.right if ws is not None else None,
        }
        locked_hands = ws.locked_hands if ws is not None else 0
        horn_active = bool(view.horn or (ws is not None and ws.horn))
        any_near_horn = any(s is not None and s.near_horn for s in slots.values())

        # --- center horn button feedback ---
        horn_r = int(wheel_size * 0.145)
        if horn_active:
            self._horn_pulse = (self._horn_pulse + max(dt, 0.016) * 2.8) % 1.0
            pygame.draw.circle(self.screen, YELLOW, wheel_center, horn_r + self._px(3))
            pygame.draw.circle(self.screen, (46, 36, 18), wheel_center, horn_r - self._px(2))
            # Expanding golden soundwave rings from the horn center.
            for k in range(2):
                phase = (self._horn_pulse + k * 0.5) % 1.0
                wave_r = int(horn_r + phase * wheel_size * 0.52)
                wave = pygame.Surface((wave_r * 2 + 8, wave_r * 2 + 8), pygame.SRCALPHA)
                alpha = int(210 * (1.0 - phase))
                pygame.draw.circle(wave, (*YELLOW, alpha), (wave_r + 4, wave_r + 4), wave_r, self._px(3))
                self.screen.blit(wave, wave.get_rect(center=wheel_center))
        elif any_near_horn:
            pulse = 0.5 + 0.5 * math.sin(now * 8.0)
            pygame.draw.circle(self.screen, YELLOW, wheel_center, int(horn_r + self._px(4) + pulse * self._px(4)), self._px(2))
            self._text(self.f_small, "BOCINA", YELLOW, (wheel_center[0], wheel_center[1] - horn_r - self._px(10)), "midbottom")

        # --- left and right hands ---
        r_rim = wheel_size * 0.445
        center_x = view.steer_zone[0]
        rim_base = {"left": 130.0, "right": 50.0}
        hand_offset_deg = {"left": 32.0, "right": -32.0}

        for side in ("left", "right"):
            slot = slots[side]
            locked = bool(slot is not None and slot.locked)
            pressing_horn = bool(slot is not None and slot.pressing_horn)

            if first_frame:
                self._slot_blend[side] = 1.0 if locked else 0.0
                self._slot_locked[side] = locked
            else:
                if locked and not self._slot_locked[side]:
                    self._slot_flash[side] = 1.0
                self._slot_locked[side] = locked
                if locked:
                    self._slot_blend[side] = min(1.0, self._slot_blend[side] + dt * 15.0)
                else:
                    self._slot_blend[side] = max(0.0, self._slot_blend[side] - dt * 10.0)
            if self._slot_flash[side] > 0.0:
                self._slot_flash[side] = max(0.0, self._slot_flash[side] - dt * 3.2)

            if slot is None and self._slot_blend[side] <= 0.02:
                continue

            # Rim anchor point rotates with the wheel.
            anchor_rad = math.radians(rim_base[side] + wheel_angle)
            anchor_x = wheel_center[0] + math.cos(anchor_rad) * r_rim
            anchor_y = wheel_center[1] - math.sin(anchor_rad) * r_rim

            # Free-hand cockpit position maps camera (x, y) around the steering wheel.
            if slot is not None:
                vis_x = wheel_center[0] + (slot.x - center_x) * wheel_size * 1.45
                vis_y = wheel_center[1] - wheel_size * 0.08 + (slot.y - 0.58) * wheel_size * 1.25
            else:
                vis_x, vis_y = anchor_x, anchor_y

            grip_name = "hand_grip_l" if side == "left" else "hand_grip"
            open_name = "hand_open_l" if side == "left" else "hand_open"

            if pressing_horn:
                # Hand pressed directly onto the center horn button.
                hand_w = self._px(84)
                img = self.sprites.get(grip_name, hand_w)
                self.screen.blit(img, img.get_rect(center=(wheel_center[0], wheel_center[1] + self._px(10))))
                continue

            t = self._slot_blend[side]
            ease = t * t * (3.0 - 2.0 * t)
            pos_x = vis_x + (anchor_x - vis_x) * ease
            pos_y = vis_y + (anchor_y - vis_y) * ease

            if ease < 0.55:
                # Free hand floating over the cockpit.
                near = bool(slot is not None and slot.near_wheel and not slot.near_horn)
                if near:
                    # Pulsing cyan magnet spot on this side of the wheel rim.
                    pulse = 0.5 + 0.5 * math.sin(now * 7.0)
                    ring_r = int(self._px(14) + pulse * self._px(5))
                    pygame.draw.circle(self.screen, CYAN, (int(anchor_x), int(anchor_y)), ring_r, self._px(2))
                    pygame.draw.circle(self.screen, (150, 244, 255), (int(anchor_x), int(anchor_y)), self._px(4))
                    for step in range(1, 5):
                        frac = step / 5.0
                        dx = pos_x + (anchor_x - pos_x) * frac
                        dy = pos_y + (anchor_y - pos_y) * frac
                        pygame.draw.circle(self.screen, CYAN, (int(dx), int(dy)), self._px(2))

                hand_w = self._px(90)
                img = self.sprites.get(open_name, hand_w)
                tilt = (12.0 if side == "left" else -12.0) - ((slot.x - center_x) * 18.0 if slot else 0.0)
                if abs(tilt) > 0.5:
                    img = pygame.transform.rotozoom(img, tilt, 1.0)
                shadow_r = pygame.Rect(0, 0, int(hand_w * 0.70), int(hand_w * 0.30))
                shadow_r.center = (int(pos_x + self._px(6)), int(pos_y + self._px(20)))
                shadow = pygame.Surface(shadow_r.size, pygame.SRCALPHA)
                pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
                self.screen.blit(shadow, shadow_r.topleft)
                self.screen.blit(img, img.get_rect(center=(int(pos_x), int(pos_y))))
            else:
                # Magnetized gripping glove locked onto the rim and rotating with the wheel.
                hand_w = self._px(86)
                img = self.sprites.get(grip_name, hand_w)
                hand_angle = wheel_angle + hand_offset_deg[side]
                if abs(hand_angle) > 0.4:
                    img = pygame.transform.rotozoom(img, hand_angle, 1.0)
                out_rad = math.radians(hand_angle - 90.0)
                draw_x = pos_x + math.cos(out_rad) * self._px(12)
                draw_y = pos_y - math.sin(out_rad) * self._px(12)
                self.screen.blit(img, img.get_rect(center=(int(draw_x), int(draw_y))))

                if self._slot_flash[side] > 0.0:
                    ripple_r = int(self._px(16) + (1.0 - self._slot_flash[side]) * self._px(34))
                    ripple = pygame.Surface((ripple_r * 2 + 6, ripple_r * 2 + 6), pygame.SRCALPHA)
                    alpha = int(225 * self._slot_flash[side])
                    pygame.draw.circle(ripple, (*GREEN, alpha), (ripple_r + 3, ripple_r + 3), ripple_r, self._px(3))
                    self.screen.blit(ripple, ripple.get_rect(center=(int(anchor_x), int(anchor_y))))

        # --- concise steering / horn status pill above the wheel ---
        if view.countdown is None:
            pill_y = wheel_center[1] - wheel_size // 2 - self._px(26)
            if horn_active:
                self._pill("¡BEEP! BOCINA", YELLOW, (wheel_center[0], pill_y), "midbottom")
            elif locked_hands == 2:
                self._pill("2 MANOS · GIRO RÁPIDO", GREEN, (wheel_center[0], pill_y), "midbottom")
            elif locked_hands == 1:
                self._pill("1 MANO · CON RESISTENCIA", ORANGE, (wheel_center[0], pill_y), "midbottom")
            elif any(s is not None for s in slots.values()):
                self._pill("ACERCA Y APRIETA EN EL VOLANTE", YELLOW, (wheel_center[0], pill_y), "midbottom")

    def _speed_lines(self, view: View) -> None:
        ratio = view.speed / max(view.max_speed, 1.0)
        if ratio < 0.7:
            return
        width, height = self._size
        strength = (ratio - 0.7) / 0.3
        vanish = (width / 2, self.horizon)
        seed = int(time.monotonic() * 20)
        rng = random.Random(seed)
        for _ in range(int(6 + 10 * strength)):
            angle = rng.uniform(0.15, 1.2) * rng.choice((-1, 1))
            direction = (math.sin(angle), math.cos(angle) * 0.6)
            r0 = rng.uniform(0.45, 0.7) * width
            r1 = r0 + rng.uniform(0.08, 0.2) * width
            a = (vanish[0] + direction[0] * r0, vanish[1] + direction[1] * r0)
            b = (vanish[0] + direction[0] * r1, vanish[1] + direction[1] * r1)
            pygame.draw.line(self.screen, _mix((200, 190, 230), WHITE, strength), a, b, self._px(2))

    def _danger_vignette(self, closeness: float) -> None:
        danger = _clamp((closeness - 0.55) / 0.45, 0.0, 1.0)
        if danger <= 0.0:
            return
        if self._vignette is None:
            width, height = self._size
            surface = pygame.Surface((width, height), pygame.SRCALPHA)
            rings = 36
            step = max(2, int(min(width, height) * 0.22 / rings))
            for i in range(rings):
                alpha = int(230 * (1 - i / rings) ** 2.2)
                pygame.draw.rect(surface, (50, 6, 70, alpha), (i * step, i * step, width - 2 * i * step, height - 2 * i * step), step)
            self._vignette = surface
        pulse = 0.75 + 0.25 * math.sin(time.monotonic() * 8)
        self._vignette.set_alpha(int(255 * danger * pulse))
        self.screen.blit(self._vignette, (0, 0))

    # --- HUD --------------------------------------------------------------------------

    def _speed_panel(self, view: View) -> None:
        _, height = self._size
        m = self._px(12)
        rect = pygame.Rect(m, 0, self._px(296), self._px(144))
        rect.bottom = height - m
        self._panel(rect, alpha=230, border=(68, 72, 108))
        center = (rect.x + self._px(76), rect.y + self._px(78))
        radius = self._px(56)
        ratio = _clamp(view.speed / max(view.max_speed, 1.0), 0.0, 1.0)
        self._ring(center, radius, radius - self._px(10), -40, 220, (52, 48, 80))
        color = _mix(CYAN, YELLOW, ratio * 2) if ratio < 0.5 else _mix(YELLOW, RED, (ratio - 0.5) * 2)
        self._ring(center, radius, radius - self._px(10), 220 - 260 * ratio, 220, color)
        for i in range(7):
            a = math.radians(220 - i * 260 / 6)
            p0 = (center[0] + math.cos(a) * (radius - self._px(13)), center[1] - math.sin(a) * (radius - self._px(13)))
            p1 = (center[0] + math.cos(a) * (radius - self._px(19)), center[1] - math.sin(a) * (radius - self._px(19)))
            pygame.draw.line(self.screen, MUTED, p0, p1, self._px(2))
        needle = math.radians(220 - 260 * ratio)
        tip = (center[0] + math.cos(needle) * (radius - self._px(6)), center[1] - math.sin(needle) * (radius - self._px(6)))
        pygame.draw.line(self.screen, WHITE, center, tip, self._px(3))
        pygame.draw.circle(self.screen, WHITE, center, self._px(5))
        self._text(self.f_title, f"{int(view.speed * SPEED_TO_KMH)}", WHITE, (center[0], center[1] + self._px(22)), "center")
        self._text(self.f_small, "km/h", MUTED, (center[0], center[1] + self._px(44)), "center", shadow=False)

        col = rect.x + self._px(154)
        self._text(self.f_small, "VIDAS", MUTED, (col, rect.y + self._px(12)), shadow=False)
        for i in range(view.max_lives):
            alive = i < view.lives
            self._heart((col + self._px(14 + i * 32), rect.y + self._px(44)), self._px(25), RED if alive else DIM, alive)
        self._text(self.f_small, "TIEMPO", MUTED, (col, rect.y + self._px(68)), shadow=False)
        self._text(self.f_mid, format_time(view.time_s), WHITE, (col + self._px(62), rect.y + self._px(65)))
        self._text(self.f_small, "PUNTOS", MUTED, (col, rect.y + self._px(100)), shadow=False)
        self._text(self.f_mid, f"{view.score}", YELLOW, (col + self._px(62), rect.y + self._px(97)))

    def _mirror(self, view: View) -> None:
        width, _ = self._size
        rect = pygame.Rect(0, 0, self._px(276), self._px(80))
        rect.midtop = (width // 2, self._px(24))
        closeness = 1.0 - _clamp(view.chaser_gap / max(view.chaser_max_gap, 1e-6), 0.0, 1.0)
        danger_color = GREEN if closeness < 0.45 else YELLOW if closeness < 0.72 else RED
        frame = rect.inflate(self._px(10), self._px(10))
        pygame.draw.rect(self.screen, (22, 20, 34), frame, border_radius=self._px(30))

        inner = pygame.Surface(rect.size)
        for y in range(rect.height):
            pygame.draw.line(inner, _mix((20, 14, 44), (150, 70, 110), y / rect.height), (0, y), (rect.width, y))
        vanish = (rect.width // 2, int(rect.height * 0.42))
        pygame.draw.polygon(inner, (54, 50, 70), [(vanish[0] - 3, vanish[1]), (vanish[0] + 3, vanish[1]), (int(rect.width * 0.85), rect.height), (int(rect.width * 0.15), rect.height)])
        pygame.draw.line(inner, LANE_COLOR, vanish, (vanish[0], rect.height), 1)
        cloud_r = (6 + closeness * 30) * self.u
        now = time.monotonic()
        for i in range(7):
            a = i / 7 * math.tau + now * 0.6
            offset = (math.cos(a) * cloud_r * 0.9, math.sin(a) * cloud_r * 0.35)
            pygame.draw.circle(inner, (36, 18, 58), (int(vanish[0] + offset[0]), int(vanish[1] + offset[1])), int(cloud_r * 0.7))
        pygame.draw.circle(inner, (24, 10, 40), vanish, int(cloud_r * 0.8))
        self.screen.blit(inner, rect.topleft)
        if closeness > 0.3 and int(now * 6) % 4 == 0:
            self._bolt((rect.x + vanish[0] + cloud_r * 0.3, rect.y + vanish[1] + cloud_r * 0.4), cloud_r * 1.2, YELLOW)
        border = danger_color if closeness < 0.72 or int(now * 6) % 2 else WHITE
        pygame.draw.rect(self.screen, border, frame, self._px(3), border_radius=self._px(30))
        self._text(self.f_small, "RETROVISOR", MUTED, (rect.x + self._px(18), rect.y + self._px(4)), shadow=False)

        label = f"TORMENTA A {max(0, int(view.chaser_gap))} m"
        self._text(self.f_mid, label, danger_color, (width // 2, frame.bottom + self._px(6)), "midtop")
        bar = pygame.Rect(0, 0, rect.width, self._px(8))
        bar.midtop = (width // 2, frame.bottom + self._px(34))
        self._bar(bar, closeness, danger_color)
        self._text(self.f_small, "lejos", MUTED, (bar.x, bar.bottom + self._px(2)), shadow=False)
        self._text(self.f_small, "cerca", MUTED, (bar.right, bar.bottom + self._px(2)), "topright", shadow=False)

    def _focus_panel(self, view: View) -> None:
        width, _ = self._size
        rect = pygame.Rect(0, self._px(24), self._px(292), self._px(154 if view.simulated_hint else 134))
        rect.right = width - self._px(28)
        self._panel(rect, alpha=190)
        pad = self._px(14)
        self._text(self.f_small, "CONCENTRACIÓN", MUTED, (rect.x + pad, rect.y + pad), shadow=False)
        label, color = EEG_LABELS.get(view.eeg_status, (view.eeg_status, WHITE))
        self._pill(label, color, (rect.right - pad, rect.y + pad - self._px(4)), "topright")

        focus = _clamp(view.focus, 0.0, 1.0)
        self._text(self.f_big, f"{int(focus * 100)}%", WHITE, (rect.x + pad, rect.y + self._px(28)))
        state_label, state_color = STATE_LABELS.get(view.state, (view.state.upper(), WHITE))
        self._text(self.f_mid, state_label, state_color, (rect.right - pad, rect.y + self._px(46)), "topright")

        bar = pygame.Rect(rect.x + pad, rect.y + self._px(96), rect.width - 2 * pad, self._px(12))
        brake, low, high = view.focus_marks
        zones = ((0.0, brake, RED, "FRENO"), (brake, low, ORANGE, "LENTO"), (low, high, YELLOW, "CRUCERO"), (high, 1.0, GREEN, "TURBO"))
        labels = []
        for start, end, zone_color, name in zones:
            x0 = bar.x + int(bar.width * start)
            x1 = bar.x + int(bar.width * end)
            active = start <= focus < end or (end == 1.0 and focus >= 1.0)
            segment = pygame.Rect(x0, bar.y, max(1, x1 - x0 - self._px(2)), bar.height)
            pygame.draw.rect(self.screen, zone_color if active else _mix(zone_color, PANEL, 0.65), segment, border_radius=self._px(3))
            surface = self._render_text(self.f_small, name, zone_color if active else DIM)
            label_rect = surface.get_rect(midtop=((x0 + x1) // 2, bar.bottom + self._px(4)))
            label_rect.clamp_ip(pygame.Rect(bar.x, label_rect.y, bar.width, label_rect.height))
            labels.append((active, label_rect.width <= x1 - x0, surface, label_rect))
        # The active label always shows; others only when they fit and do not collide.
        shown = [lbl_rect for active, _, _, lbl_rect in labels if active]
        for active, fits, surface, lbl_rect in labels:
            if active or (fits and not any(lbl_rect.colliderect(other.inflate(self._px(6), 0)) for other in shown)):
                self.screen.blit(surface, lbl_rect)
        marker_x = bar.x + int(bar.width * focus)
        pygame.draw.polygon(self.screen, WHITE, [(marker_x, bar.y - self._px(1)), (marker_x - self._px(6), bar.y - self._px(9)), (marker_x + self._px(6), bar.y - self._px(9))])
        pygame.draw.line(self.screen, WHITE, (marker_x, bar.y), (marker_x, bar.bottom), self._px(2))
        if view.simulated_hint:
            self._text(self.f_small, "Flechas arriba/abajo: simular", CYAN, (rect.x + pad, rect.bottom - self._px(22)), shadow=False)

    def _camera_view(
        self,
        rect: pygame.Rect,
        feed: CameraFeed,
        zone: tuple[float, float, float] | None = None,
        target: float | None = None,
        target_ok: bool = False,
        columns: tuple[float, float, int, int] | None = None,
        progress: float = 0.0,
    ) -> None:
        pygame.draw.rect(self.screen, (8, 8, 18), rect)
        if feed.rgb is not None:
            try:
                shape = feed.rgb.shape
                image = pygame.image.frombuffer(feed.rgb.tobytes(), (shape[1], shape[0]), "RGB")
                self.screen.blit(pygame.transform.smoothscale(image, rect.size), rect)
            except (AttributeError, ValueError, pygame.error):
                pass

        def x_px(value: float) -> int:
            return rect.x + int(_clamp(value, 0.0, 1.0) * rect.width)

        if zone is not None:
            center, half_range, dead = zone
            dead_l, dead_r = x_px(center - dead * half_range), x_px(center + dead * half_range)
            lock_l, lock_r = x_px(center - half_range), x_px(center + half_range)
            self._overlay((60, 140, 255), 55, pygame.Rect(lock_l, rect.y, max(1, dead_l - lock_l), rect.height))
            self._overlay((255, 150, 60), 55, pygame.Rect(dead_r, rect.y, max(1, lock_r - dead_r), rect.height))
            self._overlay((255, 255, 255), 35, pygame.Rect(dead_l, rect.y, max(1, dead_r - dead_l), rect.height))
            for x in (lock_l, lock_r):
                pygame.draw.line(self.screen, WHITE, (x, rect.y), (x, rect.bottom), 1)
            for y in range(rect.y, rect.bottom, self._px(10)):
                pygame.draw.line(self.screen, WHITE, (x_px(center), y), (x_px(center), y + self._px(5)), 1)
            self._text(self.f_small, "IZQ", (150, 200, 255), ((lock_l + dead_l) // 2, rect.bottom - self._px(6)), "midbottom")
            self._text(self.f_small, "DER", (255, 200, 150), ((dead_r + lock_r) // 2, rect.bottom - self._px(6)), "midbottom")
            # Subtle wheel capture & center horn reference rings inside the camera feed.
            wc = (x_px(center), rect.y + int(0.58 * rect.height))
            grab_rect = pygame.Rect(0, 0, int(0.72 * rect.width), int(0.72 * rect.height))
            grab_rect.center = wc
            pygame.draw.ellipse(self.screen, (110, 210, 255), grab_rect, 1)
            horn_rect = pygame.Rect(0, 0, int(0.19 * rect.width), int(0.22 * rect.height))
            horn_rect.center = wc
            pygame.draw.ellipse(self.screen, YELLOW, horn_rect, 1)

        if target is not None:
            band = pygame.Rect(x_px(0.5 - target), rect.y, x_px(0.5 + target) - x_px(0.5 - target), rect.height)
            self._overlay(GREEN if target_ok else (255, 255, 255), 70 if target_ok else 40, band)
            pygame.draw.rect(self.screen, GREEN if target_ok else WHITE, band, self._px(2))
            self._text(self.f_small, "ZONA CENTRAL", GREEN if target_ok else WHITE, (band.centerx, band.y + self._px(8)), "midtop")

        if columns is not None:
            lo, hi, count, selected = columns
            for i in range(count):
                x0, x1 = x_px(lo + (hi - lo) * i / count), x_px(lo + (hi - lo) * (i + 1) / count)
                if i == selected:
                    self._overlay(YELLOW, 60, pygame.Rect(x0, rect.y, max(1, x1 - x0), rect.height))
                pygame.draw.line(self.screen, (255, 255, 255), (x0, rect.y), (x0, rect.bottom), 1)
            pygame.draw.line(self.screen, (255, 255, 255), (x_px(hi), rect.y), (x_px(hi), rect.bottom), 1)

        all_hands = list(feed.hands) if feed.hands else ([feed.landmarks] if feed.landmarks else [])
        for lms in all_hands:
            if len(lms) >= 21:
                points = [(rect.x + int(_clamp(x, 0, 1) * rect.width), rect.y + int(_clamp(y, 0, 1) * rect.height)) for x, y in lms]
                for a, b in HAND_CONNECTIONS:
                    pygame.draw.line(self.screen, SKELETON, points[a], points[b], self._px(2))
                for point in points:
                    pygame.draw.circle(self.screen, WHITE, point, self._px(2.5))
                pygame.draw.line(self.screen, YELLOW, points[THUMB_TIP], points[INDEX_TIP], self._px(2))
                palm = points[9]
                pygame.draw.circle(self.screen, CYAN, palm, self._px(10), self._px(2))
        if feed.hand is not None and progress > 0.0:
            hx = rect.x + int(_clamp(feed.hand[0], 0, 1) * rect.width)
            hy = rect.y + int(_clamp(feed.hand[1], 0, 1) * rect.height)
            self._progress_ring((hx, hy), self._px(22), self._px(5), progress, YELLOW, track=(40, 40, 60))

        if not feed.available:
            self._overlay((0, 0, 0), 150, rect)
            self._text(self.f_mid, "CÁMARA NO DISPONIBLE", YELLOW, (rect.centerx, rect.centery - self._px(12)), "center")
            self._text(self.f_small, "Usa el teclado (flechas)", WHITE, (rect.centerx, rect.centery + self._px(14)), "center")
        elif feed.rgb is None:
            self._text(self.f_mid, "Iniciando cámara...", WHITE, rect.center, "center")
        pygame.draw.rect(self.screen, (150, 146, 200), rect, self._px(2))

    def _camera_panel(self, view: View) -> None:
        width, height = self._size
        m = self._px(12)
        cam_w = self._px(236)
        cam_h = int(cam_w * 0.75)
        rect = pygame.Rect(0, 0, cam_w + 2 * self._px(10), cam_h + self._px(74))
        rect.bottomright = (width - m, height - m)
        self._panel(rect, alpha=230, border=(78, 84, 124))
        self._text(self.f_small, "VOLANTE (MANOS)", MUTED, (rect.x + self._px(12), rect.y + self._px(9)), shadow=False)
        feed = view.camera
        if feed.available:
            locked = view.wheel_state.locked_hands if view.wheel_state is not None else 0
            horn = bool(view.horn or (view.wheel_state is not None and view.wheel_state.horn))
            has_hand = bool(feed.hands) or feed.hand is not None
            if horn:
                pill_text, pill_color = "¡BOCINA!", YELLOW
            elif locked >= 2:
                pill_text, pill_color = "2 MANOS", GREEN
            elif locked == 1:
                pill_text, pill_color = "1 MANO", ORANGE
            elif has_hand:
                pill_text, pill_color = "LIBRES", CYAN
            else:
                pill_text, pill_color = "NO VISIBLE", RED
            self._pill(pill_text, pill_color, (rect.right - self._px(10), rect.y + self._px(5)), "topright")
        cam_rect = pygame.Rect(rect.x + self._px(10), rect.y + self._px(32), cam_w, cam_h)
        self._camera_view(cam_rect, feed, zone=view.steer_zone)

        bar = pygame.Rect(cam_rect.x + self._px(34), cam_rect.bottom + self._px(18), cam_w - self._px(68), self._px(12))
        pygame.draw.rect(self.screen, (52, 48, 80), bar, border_radius=bar.height // 2)
        mid = bar.centerx
        steer = _clamp(view.steer, -1.0, 1.0)
        end = mid + int(steer * bar.width / 2)
        fill = pygame.Rect(min(mid, end), bar.y, max(2, abs(end - mid)), bar.height)
        pygame.draw.rect(self.screen, CYAN, fill, border_radius=bar.height // 2)
        pygame.draw.line(self.screen, WHITE, (mid, bar.y - self._px(3)), (mid, bar.bottom + self._px(3)), self._px(2))
        self._text(self.f_small, "IZQ", (150, 200, 255), (bar.x - self._px(6), bar.centery), "midright", shadow=False)
        self._text(self.f_small, "DER", (255, 200, 150), (bar.right + self._px(6), bar.centery), "midleft", shadow=False)

    def _toast(self, message: str, y: int) -> None:
        if not message:
            return
        surface = self._render_text(self.f_mid, message, WHITE)
        rect = surface.get_rect()
        rect.inflate_ip(self._px(36), self._px(16))
        rect.midtop = (self._size[0] // 2, y)
        self._panel(rect, alpha=225, border=YELLOW, radius=rect.height // 2)
        self.screen.blit(surface, surface.get_rect(center=rect.center))

    def _instruction_rows(self, rect: pygame.Rect, rows: list[tuple[str, str]], title: str | None = None) -> None:
        self._panel(rect, alpha=210)
        pad = self._px(16)
        y = rect.y + pad
        if title:
            self._text(self.f_small, title, MUTED, (rect.x + pad, y), shadow=False)
            y += self._px(26)
        icon_size = self._px(36)
        text_x = rect.x + pad + icon_size + self._px(16)
        avail = rect.right - pad - text_x
        for icon, text in rows:
            lines = self._wrap(self.f_body, text, avail)
            block = max(icon_size, len(lines) * self.f_body.get_linesize())
            self._icon(icon, (rect.x + pad + icon_size // 2, y + block // 2), icon_size, CYAN)
            ty = y + (block - len(lines) * self.f_body.get_linesize()) // 2
            for line in lines:
                self._text(self.f_body, line, WHITE, (text_x, ty), shadow=False)
                ty += self.f_body.get_linesize()
            y += block + self._px(12)

    def _footer(self, text: str, confirm: float = 0.0) -> None:
        width, height = self._size
        y = height - self._px(30)
        if confirm > 0.0:
            bar = pygame.Rect(0, 0, self._px(260), self._px(8))
            bar.midbottom = (width // 2, y - self._px(16))
            self._bar(bar, confirm, YELLOW)
        self._text(self.f_body, text, MUTED, (width // 2, y), "center")

    def _countdown(self, view: View) -> None:
        width, height = self._size
        self._overlay((8, 6, 20), 115)
        remaining = view.countdown or 0.0
        number = max(1, math.ceil(remaining))
        frac = remaining - math.floor(remaining) if remaining > 0 else 0.0
        font = self.f_huge
        surface = self._render_text(font, str(number), YELLOW)
        scale = 1.0 + 0.45 * frac
        surface = pygame.transform.rotozoom(surface, 0, scale)
        self._text(self.f_title, "¡PREPÁRATE!", WHITE, (width // 2, int(height * 0.275)), "center")
        self.screen.blit(surface, surface.get_rect(center=(width // 2, int(height * 0.365))))
        camera_panel_w = self._px(276)
        rect = pygame.Rect(0, 0, min(self._px(580), width - camera_panel_w - self._px(36)), self._px(178))
        rect.midtop = ((width - camera_panel_w) // 2, int(height * 0.44))
        self._instruction_rows(
            rect,
            [
                ("hand", "Acerca tus manos al volante y ciérralas (2 manos = giro rápido)."),
                ("eeg", "Aprieta el centro para bocina. Concéntrate para acelerar."),
                ("storm", "Esquiva obstáculos y evita que la tormenta te alcance."),
            ],
            "CÓMO SE JUEGA",
        )

    # --- screens --------------------------------------------------------------------------

    def draw_game(self, view: View) -> None:
        self._check_size()
        width, height = self._size
        shake = (0.0, 0.0)
        if view.hit_flash > 0.0:
            amp = self._px(10) * view.hit_flash
            shake = (math.sin(view.hit_flash * 52.0) * amp, math.cos(view.hit_flash * 41.0) * amp * 0.6)

        self._scene(view.distance, view.player_x, view.draw_distance, view.obstacles)
        self._speed_lines(view)
        closeness = 1.0 - _clamp(view.chaser_gap / max(view.chaser_max_gap, 1e-6), 0.0, 1.0)
        self._danger_vignette(closeness)
        self._cockpit(view, shake)
        if view.hit_flash > 0.0:
            self._overlay((255, 40, 60), int(140 * view.hit_flash))
        self._speed_panel(view)
        self._mirror(view)
        self._focus_panel(view)
        self._camera_panel(view)
        self._pill("Esc: menú", MUTED, (self._px(38), self._px(24)), "topleft")
        if view.countdown is not None:
            self._countdown(view)
        elif view.camera.available and view.camera.hand is None and int(time.monotonic() * 3) % 2 == 0:
            self._toast("MUESTRA TU MANO A LA CÁMARA", int(height * 0.50))
        self._toast(view.message, int(height * 0.30))
        pygame.display.flip()

    def _background(self, dim: int = 130) -> None:
        self._check_size()
        distance = time.monotonic() * 18.0
        self._scene(distance, 0.0, 200.0)
        self._overlay((8, 6, 22), dim)

    def _title(self, title: str, subtitle: str = "") -> None:
        width, height = self._size
        self._text(self.f_big, title, YELLOW, (width // 2, int(height * 0.08)), "center")
        if subtitle:
            self._text(self.f_body, subtitle, WHITE, (width // 2, int(height * 0.08) + self._px(36)), "center")

    def draw_menu(
        self,
        items: Sequence[MenuItem],
        selected: int,
        feed: CameraFeed,
        confirm: float = 0.0,
        hand_slot: float | None = None,
        columns: tuple[float, float] = (0.15, 0.85),
        message: str = "",
    ) -> None:
        self._background(110)
        width, height = self._size
        self._text(self.f_huge, "ESCAPE EN RUTA", YELLOW, (width // 2, int(height * 0.085)), "center")
        self._text(self.f_body, "Gira con la mano  ·  Acelera con tu concentración  ·  Escapa de la tormenta", WHITE, (width // 2, int(height * 0.085) + self._px(48)), "center")

        count = len(items)
        strip = pygame.Rect(int(width * 0.05), int(height * 0.23), int(width * 0.90), self._px(140))
        gap = self._px(10)
        card_w = (strip.width - gap * (count - 1)) // count
        for i, item in enumerate(items):
            active = i == selected
            rect = pygame.Rect(strip.x + i * (card_w + gap), strip.y, card_w, strip.height)
            if active:
                rect.y -= self._px(8)
            self._panel(rect, alpha=235 if active else 190, border=YELLOW if active else (90, 84, 140), fill=(48, 38, 92) if active else PANEL, width=self._px(3) if active else self._px(2))
            color = YELLOW if active else WHITE
            self._icon(item.icon, (rect.centerx, rect.y + self._px(34)), self._px(38), color)
            lines = self._wrap(self.f_mid, item.label, card_w - self._px(14))
            ty = rect.y + self._px(64)
            for line in lines[:2]:
                self._text(self.f_mid, line, color, (rect.centerx, ty), "midtop", shadow=False)
                ty += self.f_mid.get_linesize()
            if active and confirm > 0.0:
                bar = pygame.Rect(rect.x + self._px(10), rect.bottom - self._px(13), rect.width - self._px(20), self._px(7))
                self._bar(bar, confirm, YELLOW)
        if hand_slot is not None:
            hx = strip.x + int(_clamp(hand_slot, 0.0, 1.0) * strip.width)
            hy = strip.bottom + self._px(14)
            pygame.draw.polygon(self.screen, CYAN, [(hx, hy - self._px(10)), (hx - self._px(10), hy + self._px(4)), (hx + self._px(10), hy + self._px(4))])
            self._text(self.f_small, "TU MANO", CYAN, (hx, hy + self._px(5)), "midtop")

        hint = items[selected].hint if items else ""
        self._text(self.f_mid, hint, WHITE, (width // 2, strip.bottom + self._px(50)), "center")

        top = strip.bottom + self._px(74)
        panel_h = max(self._px(150), height - top - self._px(52))
        cam_h = panel_h - self._px(42)
        cam_w = int(cam_h * 4 / 3)
        cam_panel = pygame.Rect(int(width * 0.05), top, cam_w + 2 * self._px(10), panel_h)
        self._panel(cam_panel, alpha=210)
        self._text(self.f_small, "CÁMARA", MUTED, (cam_panel.x + self._px(12), cam_panel.y + self._px(9)), shadow=False)
        if feed.available:
            seen = feed.hand is not None
            self._pill("DETECTADA" if seen else "NO VISIBLE", GREEN if seen else RED, (cam_panel.right - self._px(10), cam_panel.y + self._px(5)), "topright")
        cam_rect = pygame.Rect(cam_panel.x + self._px(10), cam_panel.y + self._px(32), cam_w, cam_h)
        self._camera_view(cam_rect, feed, columns=(columns[0], columns[1], count, selected), progress=confirm)
        info = pygame.Rect(cam_panel.right + self._px(16), top, int(width * 0.95) - cam_panel.right - self._px(16), panel_h)
        self._instruction_rows(
            info,
            [
                ("hand", "Mueve la mano a la izquierda o derecha para elegir una opción."),
                ("pinch", "Junta pulgar e índice (pellizco) y mantenlo para confirmar."),
                ("check", "Teclado: flechas para elegir, Enter para confirmar, Esc para salir."),
            ],
            "CÓMO SE USA",
        )
        if message:
            self._toast(message, height - self._px(44))
        pygame.display.flip()

    def draw_calibrate_hand(self, feed: CameraFeed, tolerance: float, progress: float, inside: bool) -> None:
        self._background(150)
        width, height = self._size
        self._title("CALIBRAR MANO", "Pon la mano en la franja central y mantenla quieta: ese será tu \"volante recto\".")
        cam_w = min(int(width * 0.52), int((height * 0.56) * 4 / 3))
        cam_rect = pygame.Rect(0, 0, cam_w, int(cam_w * 0.75))
        cam_rect.midtop = (width // 2, int(height * 0.19))
        self._camera_view(cam_rect, feed, target=tolerance, target_ok=inside, progress=progress if inside else 0.0)
        if not feed.available:
            status, color = "Sin cámara: no se puede calibrar la mano.", RED
        elif feed.hand is None:
            status, color = "No vemos tu mano: acércala a la cámara con la palma abierta.", RED
        elif not inside:
            status, color = "Mueve la mano hacia la franja central.", YELLOW
        else:
            status, color = "¡Perfecto! Mantén la posición...", GREEN
        self._text(self.f_mid, status, color, (width // 2, cam_rect.bottom + self._px(26)), "center")
        bar = pygame.Rect(0, 0, cam_w, self._px(12))
        bar.midtop = (width // 2, cam_rect.bottom + self._px(48))
        self._bar(bar, progress, GREEN)
        self._footer("Esc: volver al menú")
        pygame.display.flip()

    def draw_calibrate_eeg(self, progress: float, remaining_s: float, samples: int, attention: float | None, status: str) -> None:
        self._background(150)
        width, height = self._size
        self._title("CALIBRAR EEG", "Mira un punto fijo, respira tranquilo y concéntrate. Medimos tu rango de atención.")
        center = (width // 2, int(height * 0.46))
        radius = self._px(110)
        self._progress_ring(center, radius, self._px(16), progress, CYAN)
        self._text(self.f_huge, f"{max(0, math.ceil(remaining_s))}", WHITE, (center[0], center[1] - self._px(10)), "center")
        self._text(self.f_small, "segundos", MUTED, (center[0], center[1] + self._px(36)), "center", shadow=False)
        label, color = EEG_LABELS.get(status, (status, WHITE))
        self._pill(label, color, (width // 2, center[1] + radius + self._px(22)), "midtop", font=self.f_mid)
        value = "-" if attention is None else f"{attention:.0f}"
        self._text(self.f_mid, f"Atención actual: {value}    ·    Muestras: {samples}", WHITE, (width // 2, center[1] + radius + self._px(80)), "center")
        self._footer("Esc: volver al menú" + ("   ·   Flechas arriba/abajo: simular" if status == "SIM" else ""))
        pygame.display.flip()

    def draw_device(self, rows: Sequence[tuple[str, str, bool | None]], feed: CameraFeed, confirm: float = 0.0) -> None:
        self._background(150)
        width, height = self._size
        self._title("REVISAR EQUIPO", "Comprueba que la cámara ve tu mano y que el sensor EEG envía datos.")
        top = int(height * 0.20)
        list_rect = pygame.Rect(int(width * 0.06), top, int(width * 0.40), int(height * 0.62))
        self._panel(list_rect, alpha=215)
        row_h = list_rect.height // max(1, len(rows))
        for i, (label, value, ok) in enumerate(rows):
            y = list_rect.y + i * row_h + row_h // 2
            color = GREEN if ok else RED if ok is False else DIM
            pygame.draw.circle(self.screen, color, (list_rect.x + self._px(26), y), self._px(8))
            self._text(self.f_body, label, MUTED, (list_rect.x + self._px(46), y), "midleft", shadow=False)
            self._text(self.f_mid, value, WHITE if ok is not False else RED, (list_rect.right - self._px(18), y), "midright", shadow=False)
        cam_panel = pygame.Rect(list_rect.right + self._px(24), top, int(width * 0.94) - list_rect.right - self._px(24), list_rect.height)
        self._panel(cam_panel, alpha=215)
        self._text(self.f_small, "VISTA DE CÁMARA", MUTED, (cam_panel.x + self._px(14), cam_panel.y + self._px(10)), shadow=False)
        if feed.available:
            seen = feed.hand is not None
            self._pill("DETECTADA" if seen else "NO VISIBLE", GREEN if seen else RED, (cam_panel.right - self._px(12), cam_panel.y + self._px(6)), "topright")
        inner_w = cam_panel.width - 2 * self._px(14)
        inner_h = cam_panel.height - self._px(48)
        cam_w = min(inner_w, int(inner_h * 4 / 3))
        cam_h = int(cam_w * 0.75)
        cam_rect = pygame.Rect(0, 0, cam_w, cam_h)
        cam_rect.center = (cam_panel.centerx, cam_panel.y + self._px(36) + inner_h // 2)
        self._camera_view(cam_rect, feed, progress=confirm)
        self._footer("Pellizca y mantén, o pulsa Enter, para volver al menú", confirm)
        pygame.display.flip()

    def draw_results(self, caught: bool, stats: Sequence[tuple[str, str]], record: bool, feed: CameraFeed, confirm: float = 0.0) -> None:
        self._background(160)
        width, height = self._size
        title = "¡TE ALCANZÓ LA TORMENTA!" if caught else "¡AUTO DESTROZADO!"
        self._text(self.f_big, title, RED, (width // 2, int(height * 0.14)), "center")
        if record:
            pulse = 0.5 + 0.5 * math.sin(time.monotonic() * 6)
            self._text(self.f_title, "¡NUEVO RÉCORD!", _mix(YELLOW, WHITE, pulse), (width // 2, int(height * 0.24)), "center")
        count = len(stats)
        card_w, card_h, gap = self._px(170), self._px(110), self._px(16)
        total = count * card_w + (count - 1) * gap
        x = (width - total) // 2
        y = int(height * 0.34)
        for label, value in stats:
            rect = pygame.Rect(x, y, card_w, card_h)
            self._panel(rect, alpha=220)
            self._text(self.f_small, label, MUTED, (rect.centerx, rect.y + self._px(18)), "midtop", shadow=False)
            self._text(self.f_big, value, WHITE, (rect.centerx, rect.y + self._px(44)), "midtop")
            x += card_w + gap
        cam_w = self._px(200)
        cam_rect = pygame.Rect(0, 0, cam_w, int(cam_w * 0.75))
        cam_rect.midtop = (width // 2, y + card_h + self._px(30))
        self._camera_view(cam_rect, feed, progress=confirm)
        self._footer("Pellizca y mantén, o pulsa Enter, para volver al menú", confirm)
        pygame.display.flip()
