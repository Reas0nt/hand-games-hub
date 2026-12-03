"""Procedural sprite assets for Escape Drive.

Every sprite is painted once at twice its base size and smooth-scaled down,
which gives anti-aliased edges without shipping image files. ``SpriteBank``
caches scaled copies so the renderer can ask for any on-screen width.
"""

from __future__ import annotations

import math
from typing import Callable

import pygame

SUPERSAMPLE = 2
BASE_WIDTH = 240
CACHE_LIMIT = 600

Color = tuple[int, int, int]


def _shade(color: Color, factor: float) -> Color:
    return tuple(max(0, min(255, int(channel * factor))) for channel in color)  # type: ignore[return-value]


class _Canvas:
    """Draw in base units on a supersampled transparent surface."""

    def __init__(self, width: int, height: int) -> None:
        self.size = (width, height)
        self.surface = pygame.Surface((width * SUPERSAMPLE, height * SUPERSAMPLE), pygame.SRCALPHA)

    @staticmethod
    def _s(value: float) -> int:
        return int(round(value * SUPERSAMPLE))

    def _pts(self, points: list[tuple[float, float]]) -> list[tuple[int, int]]:
        return [(self._s(x), self._s(y)) for x, y in points]

    def rect(self, color, x, y, w, h, radius: float = 0, width: float = 0) -> None:
        pygame.draw.rect(
            self.surface,
            color,
            (self._s(x), self._s(y), self._s(w), self._s(h)),
            self._s(width) if width else 0,
            border_radius=self._s(radius),
        )

    def poly(self, color, points, width: float = 0) -> None:
        pygame.draw.polygon(self.surface, color, self._pts(points), self._s(width) if width else 0)

    def circle(self, color, x, y, r, width: float = 0) -> None:
        pygame.draw.circle(self.surface, color, (self._s(x), self._s(y)), self._s(r), self._s(width) if width else 0)

    def ellipse(self, color, x, y, w, h, width: float = 0) -> None:
        pygame.draw.ellipse(
            self.surface, color, (self._s(x), self._s(y), self._s(w), self._s(h)), self._s(width) if width else 0
        )

    def line(self, color, a, b, width: float = 1) -> None:
        pygame.draw.line(self.surface, color, (self._s(a[0]), self._s(a[1])), (self._s(b[0]), self._s(b[1])), max(1, self._s(width)))

    def lines(self, color, points, width: float = 1) -> None:
        pygame.draw.lines(self.surface, color, False, self._pts(points), max(1, self._s(width)))

    def clip(self, x=None, y=None, w=None, h=None) -> None:
        if x is None:
            self.surface.set_clip(None)
        else:
            self.surface.set_clip(pygame.Rect(self._s(x), self._s(y), self._s(w), self._s(h)))

    def done(self) -> pygame.Surface:
        return pygame.transform.smoothscale(self.surface, self.size)


# --- vehicles -----------------------------------------------------------------


def make_car(body: Color, lights_on: bool = False, stripes: bool = True) -> pygame.Surface:
    """Rear view of a low sports car, 240x150 base units."""
    c = _Canvas(BASE_WIDTH, 150)
    dark = _shade(body, 0.55)
    light = _shade(body, 1.25)
    tire = (18, 18, 24)

    # Tires peek out under the body.
    c.rect(tire, 14, 100, 42, 48, radius=8)
    c.rect(tire, 184, 100, 42, 48, radius=8)
    c.rect((54, 54, 64), 20, 136, 30, 6, radius=3)
    c.rect((54, 54, 64), 190, 136, 30, 6, radius=3)

    # Cabin and glass.
    c.poly(dark, [(50, 18), (190, 18), (214, 74), (26, 74)])
    c.poly(body, [(54, 20), (186, 20), (208, 72), (32, 72)])
    c.poly((26, 34, 58), [(64, 28), (176, 28), (194, 66), (46, 66)])
    c.poly((70, 92, 140), [(70, 30), (110, 30), (84, 64), (52, 64)])
    c.line((150, 170, 220), (120, 31), (100, 63), 2)

    # Lower body with a soft top highlight.
    c.poly(dark, [(4, 74), (236, 74), (238, 124), (226, 136), (14, 136), (2, 124)])
    c.poly(body, [(8, 72), (232, 72), (234, 120), (224, 130), (16, 130), (6, 120)])
    c.poly(light, [(10, 72), (230, 72), (231, 80), (9, 80)])
    if stripes:
        c.rect((245, 245, 250), 104, 20, 10, 8)
        c.rect((245, 245, 250), 126, 20, 10, 8)
        c.rect((245, 245, 250), 104, 80, 10, 50)
        c.rect((245, 245, 250), 126, 80, 10, 50)

    # Spoiler.
    c.rect((34, 34, 44), 12, 60, 216, 9, radius=3)
    c.rect((34, 34, 44), 50, 68, 8, 8)
    c.rect((34, 34, 44), 182, 68, 8, 8)

    # Tail lights: brighter when braking or coasting.
    lamp = (255, 60, 70) if lights_on else (150, 30, 44)
    core = (255, 210, 190) if lights_on else (210, 70, 80)
    for x in (16, 166):
        c.rect((40, 10, 16), x - 2, 82, 62, 20, radius=5)
        c.rect(lamp, x, 84, 58, 16, radius=4)
        c.rect(core, x + 6, 88, 46, 6, radius=3)

    # Bumper, plate and exhausts.
    c.rect(_shade(body, 0.4), 18, 118, 204, 14, radius=5)
    c.rect((236, 234, 220), 94, 102, 52, 16, radius=3)
    c.rect((60, 60, 70), 94, 102, 52, 16, radius=3, width=2)
    c.rect((60, 60, 70), 104, 108, 32, 3)
    c.circle((90, 90, 100), 66, 134, 7)
    c.circle((30, 30, 36), 66, 134, 4)
    c.circle((90, 90, 100), 174, 134, 7)
    c.circle((30, 30, 36), 174, 134, 4)
    return c.done()


# --- obstacles ----------------------------------------------------------------


def make_cones() -> pygame.Surface:
    """Three traffic cones side by side, 240x120."""
    c = _Canvas(BASE_WIDTH, 120)
    orange, shadow = (255, 120, 34), (200, 78, 20)
    for cx in (40, 120, 200):
        c.rect((30, 30, 36), cx - 36, 104, 72, 14, radius=4)
        c.poly(orange, [(cx - 8, 6), (cx + 8, 6), (cx + 28, 104), (cx - 28, 104)])
        c.poly(shadow, [(cx + 2, 6), (cx + 8, 6), (cx + 28, 104), (cx + 10, 104)])
        c.poly((250, 250, 250), [(cx - 14, 36), (cx + 14, 36), (cx + 18, 54), (cx - 18, 54)])
        c.poly((250, 250, 250), [(cx - 21, 70), (cx + 21, 70), (cx + 24, 84), (cx - 24, 84)])
        c.ellipse((255, 170, 90), cx - 8, 2, 16, 8)
    return c.done()


def make_barrier() -> pygame.Surface:
    """Striped road-works barrier with warning lamps, 240x150."""
    c = _Canvas(BASE_WIDTH, 150)
    leg = (60, 62, 74)
    c.rect(leg, 24, 40, 14, 108, radius=3)
    c.rect(leg, 202, 40, 14, 108, radius=3)
    c.rect((40, 40, 50), 10, 140, 42, 10, radius=3)
    c.rect((40, 40, 50), 188, 140, 42, 10, radius=3)

    for top, height in ((44, 44), (100, 26)):
        c.rect((250, 250, 250), 6, top, 228, height, radius=4)
        c.clip(6, top, 228, height)
        for x in range(-60, 260, 40):
            c.poly((222, 36, 50), [(x, top + height), (x + 20, top + height), (x + 20 + height, top), (x + height, top)])
        c.clip()
        c.rect((40, 30, 40), 6, top, 228, height, radius=4, width=2)

    for x in (40, 200):
        c.rect((50, 50, 60), x - 4, 26, 8, 18)
        c.circle((255, 190, 60), x, 22, 13)
        c.circle((255, 240, 180), x - 3, 19, 5)
    return c.done()


def make_barrels() -> pygame.Surface:
    """Two hazard drums, 240x170."""
    c = _Canvas(BASE_WIDTH, 170)
    for left, body in ((10, (36, 110, 210)), (126, (240, 170, 40))):
        dark = _shade(body, 0.6)
        light = _shade(body, 1.2)
        w = 104
        c.rect(dark, left, 22, w, 140, radius=10)
        c.rect(body, left + 4, 22, w - 18, 140, radius=10)
        c.rect(light, left + 14, 30, 12, 124, radius=6)
        for y in (56, 112):
            c.rect(dark, left, y, w, 7)
        c.rect((30, 30, 30), left + 18, 74, w - 36, 26, radius=4)
        c.clip(left + 18, 74, w - 36, 26)
        for x in range(left, left + w, 18):
            c.poly((250, 210, 40), [(x, 100), (x + 9, 100), (x + 35, 74), (x + 26, 74)])
        c.clip()
        c.ellipse(dark, left, 10, w, 26)
        c.ellipse(light, left + 6, 14, w - 12, 18)
        c.ellipse(dark, left + 30, 18, 14, 8)
    return c.done()


def make_rock() -> pygame.Surface:
    """Fallen boulder, 240x150."""
    c = _Canvas(BASE_WIDTH, 150)
    base, dark, light = (118, 104, 112), (74, 64, 76), (160, 146, 150)
    outline = [(10, 146), (4, 104), (30, 54), (78, 20), (140, 10), (190, 34), (226, 76), (236, 120), (228, 146)]
    c.poly(dark, outline)
    c.poly(base, [(18, 140), (14, 104), (36, 60), (80, 28), (138, 18), (184, 40), (216, 80), (224, 120), (216, 140)])
    c.poly(light, [(80, 28), (138, 18), (150, 44), (102, 66), (52, 70), (36, 60)])
    c.poly(dark, [(150, 44), (184, 40), (216, 80), (224, 120), (170, 100)])
    c.lines((60, 52, 62), [(102, 66), (118, 104), (96, 140)], 3)
    c.lines((60, 52, 62), [(170, 100), (150, 128)], 3)
    # A small rock beside the boulder.
    c.poly(dark, [(186, 148), (192, 126), (214, 118), (236, 132), (238, 148)])
    c.poly(light, [(194, 128), (214, 120), (226, 128), (204, 134)])
    return c.done()


def make_rival_car() -> pygame.Surface:
    return make_car((54, 132, 228), lights_on=True, stripes=False)


# --- roadside props -------------------------------------------------------------


def make_palm() -> pygame.Surface:
    """Palm tree silhouette, 170x230."""
    c = _Canvas(170, 230)
    trunk, trunk_dark = (110, 66, 74), (70, 40, 54)
    spine = [(80 + 16 * math.sin(i / 10 * 1.5), 226 - i * 17) for i in range(11)]
    left = [(x - (10 - i * 0.5), y) for i, (x, y) in enumerate(spine)]
    right = [(x + (10 - i * 0.5), y) for i, (x, y) in enumerate(spine)]
    c.poly(trunk_dark, left + list(reversed(right)))
    c.poly(trunk, [(x + 2, y) for x, y in left] + list(reversed([(x - 3, y) for x, y in right])))
    for i, (x, y) in enumerate(spine[:-1]):
        half = 10 - i * 0.5
        c.line(trunk_dark, (x - half, y - 4), (x + half, y - 8), 2)
    top = spine[-1]
    leaf, leaf_dark = (46, 150, 112), (22, 90, 78)
    for angle in (-170, -140, -110, -80, -50, -20, 10, 200):
        rad = math.radians(angle)
        points = []
        for step in range(11):
            t = step / 10
            reach = 66 * t
            droop = 46 * t * t
            points.append((top[0] + math.cos(rad) * reach, top[1] + math.sin(rad) * reach * 0.5 + droop))
        width = [11 * math.sin(math.pi * min(1.0, i / 10 + 0.08)) for i in range(11)]
        upper = [(x, y - width[i]) for i, (x, y) in enumerate(points)]
        lower = [(x, y + width[i] * 0.6) for i, (x, y) in reversed(list(enumerate(points)))]
        c.poly(leaf_dark, upper + lower)
        c.poly(leaf, upper + [(x, y) for x, y in reversed(points)])
    for dx in (-5, 4):
        c.circle((84, 50, 54), top[0] + dx, top[1] + 6, 6)
    return c.done()


def make_lamp() -> pygame.Surface:
    """Street lamp leaning over the road, 120x260."""
    c = _Canvas(120, 260)
    pole = (70, 72, 92)
    c.rect((40, 42, 56), 14, 246, 30, 12, radius=3)
    c.rect(pole, 24, 30, 10, 220, radius=4)
    c.lines(pole, [(29, 34), (40, 14), (70, 8), (98, 14)], 7)
    c.rect((50, 52, 66), 86, 12, 30, 10, radius=4)
    c.ellipse((255, 230, 160), 88, 18, 26, 8)
    return c.done()


# --- cockpit ------------------------------------------------------------------


def make_steering_wheel() -> pygame.Surface:
    """Detailed sports steering wheel centered in a 300x300 canvas."""
    size = 300
    c = _Canvas(size, size)
    cx = cy = size / 2.0

    # Three brushed-metal spokes (left, right, bottom).
    metal_dark = (52, 56, 72)
    metal = (96, 102, 124)
    metal_hi = (146, 154, 178)
    # Left & right horizontal spokes.
    c.poly(metal_dark, [(28, 134), (118, 138), (118, 168), (28, 166)])
    c.poly(metal, [(30, 138), (116, 142), (116, 162), (30, 160)])
    c.line(metal_hi, (34, 142), (114, 145), 2)

    c.poly(metal_dark, [(272, 134), (182, 138), (182, 168), (272, 166)])
    c.poly(metal, [(270, 138), (184, 142), (184, 162), (270, 160)])
    c.line(metal_hi, (186, 145), (266, 142), 2)

    # Bottom spoke with racing cutout.
    c.poly(metal_dark, [(128, 178), (172, 178), (166, 272), (134, 272)])
    c.poly(metal, [(133, 180), (167, 180), (162, 268), (138, 268)])
    c.poly((24, 26, 38), [(143, 206), (157, 206), (155, 250), (145, 250)])

    # Outer rim: dark leather + subtle inner highlight ring.
    c.circle((16, 18, 26), cx, cy, 142, width=28)
    c.circle((36, 38, 52), cx, cy, 139, width=20)
    c.circle((62, 66, 86), cx, cy, 135, width=6)

    # Thumb grips at 9:30 and 2:30.
    for deg in (165, 15):
        rad = math.radians(deg)
        gx = cx + math.cos(rad) * 124
        gy = cy - math.sin(rad) * 124
        c.circle((46, 50, 68), gx, gy, 13)
        c.circle((26, 28, 40), gx, gy, 13, width=2)

    # Red 12-o'clock racing center band (makes steering angle unmistakable).
    c.poly((236, 48, 72), [(142, 8), (158, 8), (156, 36), (144, 36)])
    c.poly((255, 110, 128), [(146, 10), (154, 10), (153, 24), (147, 24)])

    # Center horn boss with visible horn button icon.
    c.circle((22, 24, 34), cx, cy, 48)
    c.circle((52, 56, 78), cx, cy, 43)
    c.circle((32, 34, 50), cx, cy, 36)
    c.circle((124, 130, 158), cx, cy, 36, width=2)
    # Horn / klaxon icon inside the center button.
    horn_col = (224, 228, 242)
    c.poly(horn_col, [(132, 146), (144, 146), (158, 136), (158, 164), (144, 154), (132, 154)])
    c.circle((232, 52, 76), 130, 150, 5)
    c.lines((255, 208, 88), [(163, 143), (167, 150), (163, 157)], 2.5)
    c.lines((255, 208, 88), [(169, 139), (174, 150), (169, 161)], 2)

    # Decorative spoke bolts.
    for bx, by in ((128, 132), (172, 132), (128, 168), (172, 168), (150, 118), (150, 182)):
        c.circle((150, 156, 180), bx, by, 2.5)
        c.circle((50, 54, 70), bx, by, 1.2)

    return c.done()


def make_hand_grip() -> pygame.Surface:
    """Driver's right racing-gloved hand gripping the wheel rim, 150x150."""
    c = _Canvas(150, 150)
    glove = (198, 202, 218)
    glove_dark = (68, 72, 92)
    glove_hi = (236, 238, 248)
    accent = (228, 48, 72)
    accent_hi = (255, 116, 134)

    # Forearm / racing glove cuff extending downward-right.
    c.poly(glove_dark, [(52, 92), (104, 88), (118, 146), (56, 146)])
    c.poly((52, 56, 76), [(56, 94), (100, 90), (112, 144), (60, 144)])
    c.poly(accent, [(58, 118), (108, 114), (110, 124), (59, 128)])
    c.rect((22, 24, 36), 74, 126, 20, 8, radius=3)

    # Back of hand / palm gripping over the rim.
    c.ellipse(glove_dark, 36, 48, 78, 60)
    c.ellipse(glove, 40, 51, 70, 54)
    # Carbon knuckle armor bar.
    c.rect((30, 32, 46), 42, 54, 66, 14, radius=6)
    c.rect(accent, 46, 56, 58, 5, radius=2)
    c.rect(accent_hi, 52, 57, 46, 2, radius=1)

    # Four curled fingers wrapped tightly around the top of the wheel rim.
    fingers = (
        (42, 30, 17, 30),
        (59, 26, 17, 34),
        (76, 28, 17, 32),
        (93, 34, 15, 28),
    )
    for fx, fy, fw, fh in fingers:
        c.rect(glove_dark, fx - 1, fy - 1, fw + 2, fh + 2, radius=7)
        c.rect(glove, fx, fy, fw, fh, radius=6)
        c.rect(glove_hi, fx + 3, fy + 4, fw - 6, 8, radius=3)
        c.line(glove_dark, (fx + 3, fy + fh * 0.52), (fx + fw - 3, fy + fh * 0.52), 1.5)

    # Thumb locked across the inner rim from the left side.
    c.poly(glove_dark, [(46, 72), (24, 62), (22, 46), (40, 44), (56, 58)])
    c.poly(glove, [(46, 70), (27, 61), (26, 49), (40, 47), (54, 59)])
    c.ellipse(glove_hi, 28, 50, 12, 8)
    return c.done()


def make_hand_open() -> pygame.Surface:
    """Driver's right racing-gloved hand open and hovering off the wheel, 160x170."""
    c = _Canvas(160, 170)
    glove = (198, 202, 218)
    glove_dark = (68, 72, 92)
    glove_hi = (236, 238, 248)
    accent = (228, 48, 72)

    # Wrist cuff.
    c.poly(glove_dark, [(56, 114), (108, 114), (118, 166), (52, 166)])
    c.poly((52, 56, 76), [(60, 116), (104, 116), (112, 164), (56, 164)])
    c.poly(accent, [(58, 138), (110, 138), (112, 148), (56, 148)])

    # Open palm / back of hand.
    c.ellipse(glove_dark, 46, 62, 72, 66)
    c.ellipse(glove, 50, 65, 64, 60)
    c.rect((30, 32, 46), 54, 72, 56, 12, radius=5)
    c.rect(accent, 58, 75, 48, 4, radius=2)

    # Four spread extended fingers.
    spread = (
        [(54, 72), (44, 24), 14],
        [(72, 68), (70, 14), 15],
        [(90, 70), (96, 20), 14],
        [(106, 78), (120, 36), 13],
    )
    for base, tip, width in spread:
        dx, dy = tip[0] - base[0], tip[1] - base[1]
        length = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / length * (width / 2), dx / length * (width / 2)
        poly = [
            (base[0] - nx, base[1] - ny),
            (base[0] + nx, base[1] + ny),
            (tip[0] + nx * 0.78, tip[1] + ny * 0.78),
            (tip[0] - nx * 0.78, tip[1] - ny * 0.78),
        ]
        c.poly(glove_dark, poly)
        c.circle(glove_dark, tip[0], tip[1], width * 0.42)
        inset = 0.78
        inner = [
            (base[0] - nx * inset, base[1] - ny * inset),
            (base[0] + nx * inset, base[1] + ny * inset),
            (tip[0] + nx * 0.62, tip[1] + ny * 0.62),
            (tip[0] - nx * 0.62, tip[1] - ny * 0.62),
        ]
        c.poly(glove, inner)
        c.circle(glove, tip[0], tip[1], width * 0.34)
        c.circle(glove_hi, tip[0], tip[1] + 2, width * 0.18)

    # Open thumb extending to the left.
    c.poly(glove_dark, [(52, 108), (18, 82), (26, 68), (60, 88)])
    c.circle(glove_dark, 22, 75, 8)
    c.poly(glove, [(52, 104), (21, 81), (28, 71), (58, 90)])
    c.circle(glove, 24, 76, 6)
    c.circle(glove_hi, 25, 76, 3)
    return c.done()


# --- cache ------------------------------------------------------------------------


class SpriteBank:
    """Build sprites lazily and cache scaled copies keyed by width."""

    def __init__(self) -> None:
        self._builders: dict[str, Callable[[], pygame.Surface]] = {
            "player": lambda: make_car((226, 44, 70)),
            "player_brake": lambda: make_car((226, 44, 70), lights_on=True),
            "wheel": make_steering_wheel,
            "hand_grip": make_hand_grip,
            "hand_open": make_hand_open,
            "hand_grip_l": lambda: pygame.transform.flip(make_hand_grip(), True, False),
            "hand_open_l": lambda: pygame.transform.flip(make_hand_open(), True, False),
            "cones": make_cones,
            "barrier": make_barrier,
            "barrels": make_barrels,
            "rock": make_rock,
            "car": make_rival_car,
            "palm": make_palm,
            "lamp": make_lamp,
            "lamp_r": lambda: pygame.transform.flip(make_lamp(), True, False),
            "palm_r": lambda: pygame.transform.flip(make_palm(), True, False),
        }
        self._base: dict[str, pygame.Surface] = {}
        self._scaled: dict[tuple[str, int], pygame.Surface] = {}

    def base(self, name: str) -> pygame.Surface:
        if name not in self._base:
            builder = self._builders.get(name, make_cones)
            self._base[name] = builder()
        return self._base[name]

    def aspect(self, name: str) -> float:
        surface = self.base(name)
        return surface.get_height() / max(1, surface.get_width())

    def get(self, name: str, width: int) -> pygame.Surface:
        width = max(2, int(width) // 2 * 2)
        key = (name, width)
        cached = self._scaled.get(key)
        if cached is None:
            if len(self._scaled) > CACHE_LIMIT:
                self._scaled.clear()
            base = self.base(name)
            height = max(2, int(width * self.aspect(name)))
            if width <= base.get_width():
                cached = pygame.transform.smoothscale(base, (width, height))
            else:
                cached = pygame.transform.scale(base, (width, height))
            self._scaled[key] = cached
        return cached
