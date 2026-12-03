"""Pygame drawing for the hub screen.

Surfaces are never converted with convert(), so they survive a display
re-init when a game is launched and the hub window is recreated.
"""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Sequence

import numpy as np
import pygame

from hub_app.config import GameEntry

# --- palette ------------------------------------------------------------------

BG_TOP = (12, 14, 30)
BG_BOTTOM = (24, 20, 48)
PANEL_FILL = (18, 20, 40)
PANEL_BORDER = (78, 82, 128)
CARD_FILL = (24, 28, 52)
CARD_ACTIVE_FILL = (34, 38, 72)

TEXT = (242, 244, 252)
MUTED = (168, 174, 204)
DIM = (102, 108, 138)
CYAN = (84, 218, 255)
YELLOW = (255, 208, 88)
GREEN = (96, 226, 144)
RED = (255, 88, 108)
ERROR_BG = (176, 36, 52)
SKELETON = (0, 255, 204)

GAME_ACCENTS = {
    "space-invaders": (92, 186, 255),
    "flappy": (104, 224, 142),
    "escape-drive": (255, 136, 96),
}
PLACEHOLDER_COLORS = [
    (96, 145, 236),
    (226, 118, 102),
    (96, 198, 142),
    (226, 182, 88),
    (174, 118, 226),
]

HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)
THUMB_TIP, INDEX_TIP, MIDDLE_MCP = 4, 8, 9

THUMB_SIZE = (360, 240)
FONT_NAMES = "segoeui,arial,dejavusans,freesans"

HELP_WITH_HAND = "Mueve tu mano a izquierda o derecha para elegir. Pellizca y mantén para jugar."
HELP_NO_HAND = "Muestra tu mano a la cámara para elegir un juego."

_bg_cache: dict[tuple[int, int], pygame.Surface] = {}
_font_cache: dict[tuple[int, int], dict[str, pygame.font.Font]] = {}
_art_cache: dict[tuple[str, int, int], pygame.Surface] = {}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = _clamp(t, 0.0, 1.0)
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def _scale_unit(size: tuple[int, int]) -> float:
    return max(0.65, min(size[0] / 1280.0, size[1] / 720.0))


def _accent(game_id: str) -> tuple[int, int, int]:
    if game_id in GAME_ACCENTS:
        return GAME_ACCENTS[game_id]
    return PLACEHOLDER_COLORS[sum(map(ord, game_id)) % len(PLACEHOLDER_COLORS)]


def make_fonts(size: tuple[int, int] = (1280, 720)) -> dict[str, pygame.font.Font]:
    u = _scale_unit(size)

    def font(px: int, bold: bool = False) -> pygame.font.Font:
        return pygame.font.SysFont(FONT_NAMES, max(11, int(px * u)), bold=bold)

    return {
        "hero": font(50, True),
        "title": font(36, True),
        "name": font(28, True),
        "card": font(22, True),
        "body": font(19, False),
        "small": font(15, True),
        "tiny": font(13, True),
    }


def _fonts_for(size: tuple[int, int], fallback: dict[str, pygame.font.Font]) -> dict[str, pygame.font.Font]:
    cached = _font_cache.get(size)
    if cached is None:
        if len(_font_cache) > 8:
            _font_cache.clear()
        cached = make_fonts(size)
        _font_cache[size] = cached
    return cached if cached else fallback


def load_thumbnail(path: Path | None, size: tuple[int, int]) -> pygame.Surface | None:
    if path is None:
        return None
    try:
        image = pygame.image.load(str(path))
        iw, ih = image.get_size()
        if iw <= 0 or ih <= 0:
            return None
        ratio = min(size[0] / iw, size[1] / ih)
        target = (max(1, int(iw * ratio)), max(1, int(ih * ratio)))
        return pygame.transform.smoothscale(image, target)
    except (pygame.error, OSError, ValueError):
        return None


# --- drawing helpers ----------------------------------------------------------


def _background(size: tuple[int, int]) -> pygame.Surface:
    cached = _bg_cache.get(size)
    if cached is not None:
        return cached
    if len(_bg_cache) > 4:
        _bg_cache.clear()
    width, height = size
    surface = pygame.Surface(size)
    for y in range(height):
        t = y / max(1, height - 1)
        pygame.draw.line(surface, _mix(BG_TOP, BG_BOTTOM, t), (0, y), (width, y))

    # Subtle ambient stars and horizon grid lines.
    rng = random.Random(42)
    for _ in range(int(width * height / 14000)):
        sx = rng.randrange(width)
        sy = rng.randrange(int(height * 0.65))
        shade = rng.randrange(70, 170)
        surface.set_at((sx, sy), (shade, shade + 10, min(255, shade + 35)))

    _bg_cache[size] = surface
    return surface


def _draw_panel(
    screen: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, int, int] = PANEL_FILL,
    alpha: int = 220,
    border: tuple[int, int, int] | None = PANEL_BORDER,
    radius: int = 16,
    border_width: int = 2,
) -> None:
    surface = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(surface, (*fill, alpha), surface.get_rect(), border_radius=radius)
    screen.blit(surface, rect.topleft)
    if border is not None:
        pygame.draw.rect(screen, border, rect, border_width, border_radius=radius)


def _draw_overlay(
    screen: pygame.Surface, color: tuple[int, int, int], alpha: int, rect: pygame.Rect
) -> None:
    surface = pygame.Surface(rect.size, pygame.SRCALPHA)
    surface.fill((*color, max(0, min(255, alpha))))
    screen.blit(surface, rect.topleft)


def _draw_text(
    screen: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    color: tuple[int, int, int],
    pos: tuple[float, float],
    anchor: str = "topleft",
    shadow: bool = True,
) -> pygame.Rect:
    surface = font.render(text, True, color)
    rect = surface.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        back = font.render(text, True, (4, 6, 14))
        screen.blit(back, rect.move(2, 2))
    screen.blit(surface, rect)
    return rect


def _wrap_text(font: pygame.font.Font, text: str, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and font.size(candidate)[0] > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _draw_pill(
    screen: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    color: tuple[int, int, int],
    pos: tuple[float, float],
    anchor: str = "topleft",
    u: float = 1.0,
) -> pygame.Rect:
    surface = font.render(text, True, color)
    pad_x, pad_y = max(6, int(11 * u)), max(3, int(4 * u))
    rect = pygame.Rect(0, 0, surface.get_width() + 2 * pad_x, surface.get_height() + 2 * pad_y)
    setattr(rect, anchor, (int(pos[0]), int(pos[1])))
    _draw_panel(
        screen,
        rect,
        fill=(12, 14, 28),
        alpha=230,
        border=color,
        radius=rect.height // 2,
        border_width=max(1, int(2 * u)),
    )
    screen.blit(surface, surface.get_rect(center=rect.center))
    return rect


def _draw_bar(
    screen: pygame.Surface,
    rect: pygame.Rect,
    progress: float,
    color: tuple[int, int, int],
    track: tuple[int, int, int] = (48, 52, 82),
) -> None:
    radius = max(2, rect.height // 2)
    pygame.draw.rect(screen, track, rect, border_radius=radius)
    fill_w = int(rect.width * _clamp(progress, 0.0, 1.0))
    if fill_w > 0:
        fill = pygame.Rect(rect.x, rect.y, max(fill_w, rect.height), rect.height)
        fill.width = min(fill.width, rect.width)
        pygame.draw.rect(screen, color, fill, border_radius=radius)


def _draw_progress_ring(
    screen: pygame.Surface,
    center: tuple[float, float],
    radius: float,
    thickness: float,
    progress: float,
    color: tuple[int, int, int],
) -> None:
    if progress <= 0.0:
        return
    start_deg = 90.0
    end_deg = 90.0 - 360.0 * _clamp(progress, 0.0, 1.0)
    steps = max(6, int(abs(end_deg - start_deg) / 6))
    r_out, r_in = radius, max(1.0, radius - thickness)
    outer, inner = [], []
    for i in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
        outer.append((center[0] + math.cos(a) * r_out, center[1] - math.sin(a) * r_out))
        inner.append((center[0] + math.cos(a) * r_in, center[1] - math.sin(a) * r_in))
    pygame.draw.polygon(screen, color, outer + inner[::-1])


def _draw_icon(
    screen: pygame.Surface,
    name: str,
    center: tuple[float, float],
    size: float,
    color: tuple[int, int, int],
) -> None:
    x, y = int(center[0]), int(center[1])
    s = size
    line = max(2, int(s * 0.1))
    if name == "hand":
        palm = pygame.Rect(0, 0, int(0.54 * s), int(0.46 * s))
        palm.midtop = (x, int(y - 0.04 * s))
        pygame.draw.rect(screen, color, palm, border_radius=int(0.15 * s))
        for i, h in enumerate((0.40, 0.48, 0.46, 0.36)):
            fx = palm.x + int((i + 0.5) * palm.width / 4)
            pygame.draw.line(screen, color, (fx, palm.y + 2), (fx, int(palm.y - h * s * 0.78)), max(2, int(s * 0.11)))
        pygame.draw.line(screen, color, (palm.x + 2, palm.centery), (int(palm.x - 0.2 * s), int(palm.y)), max(2, int(s * 0.11)))
    elif name == "pinch":
        pygame.draw.arc(screen, color, (x - 0.42 * s, y - 0.46 * s, 0.66 * s, 0.84 * s), 0.2, 2.6, line)
        pygame.draw.arc(screen, color, (x - 0.22 * s, y - 0.08 * s, 0.66 * s, 0.56 * s), 3.4, 5.9, line)
        pygame.draw.circle(screen, YELLOW, (int(x + 0.2 * s), y), max(3, int(0.11 * s)))
    elif name == "keys":
        key_w, key_h = int(0.38 * s), int(0.32 * s)
        for dx, dy in ((-0.26, 0.18), (0.26, 0.18), (0.0, -0.22)):
            r = pygame.Rect(0, 0, key_w, key_h)
            r.center = (int(x + dx * s), int(y + dy * s))
            pygame.draw.rect(screen, color, r, line, border_radius=max(2, int(0.08 * s)))


# --- cover artwork ------------------------------------------------------------


def _make_cover_art(game: GameEntry, size: tuple[int, int]) -> pygame.Surface:
    key = (game.id, size[0], size[1])
    cached = _art_cache.get(key)
    if cached is not None:
        return cached
    if len(_art_cache) > 48:
        _art_cache.clear()

    w, h = size
    surface = pygame.Surface((w, h), pygame.SRCALPHA)
    accent = _accent(game.id)

    if game.id == "space-invaders":
        for y in range(h):
            pygame.draw.line(surface, _mix((10, 12, 34), (24, 34, 72), y / max(1, h)), (0, y), (w, y))
        rng = random.Random(101)
        for _ in range(42):
            sx, sy = rng.randrange(w), rng.randrange(h)
            c = rng.randrange(130, 255)
            pygame.draw.circle(surface, (c, c, 255), (sx, sy), 1 if c < 210 else 2)
        # Subtle retro invaders in the background.
        for row, col_color in enumerate(((120, 220, 255), (180, 130, 255))):
            for col in range(4):
                ix = int(w * (0.20 + col * 0.20))
                iy = int(h * (0.20 + row * 0.18))
                bw = max(6, int(w * 0.07))
                bh = max(4, int(h * 0.06))
                pygame.draw.rect(surface, (*col_color, 130), (ix - bw // 2, iy - bh // 2, bw, bh), border_radius=3)
                pygame.draw.rect(surface, (16, 20, 44), (ix - bw // 4, iy - bh // 6, max(2, bw // 6), max(2, bh // 3)))
                pygame.draw.rect(surface, (16, 20, 44), (ix + bw // 8, iy - bh // 6, max(2, bw // 6), max(2, bh // 3)))
        # Laser bolts.
        pygame.draw.line(surface, CYAN, (w // 2, int(h * 0.56)), (w // 2, int(h * 0.34)), max(2, w // 90))
    elif game.id == "flappy":
        for y in range(h):
            pygame.draw.line(surface, _mix((44, 152, 224), (146, 218, 248), y / max(1, h)), (0, y), (w, y))
        # Soft clouds.
        for cx, cy, r in ((0.2, 0.25, 0.09), (0.28, 0.23, 0.11), (0.76, 0.22, 0.10), (0.84, 0.25, 0.08)):
            pygame.draw.circle(surface, (238, 246, 255), (int(w * cx), int(h * cy)), int(h * r))
        # Green pipes.
        pw = int(w * 0.14)
        for px, gap_y in ((int(w * 0.66), int(h * 0.46)), (int(w * 0.22), int(h * 0.56))):
            gap = int(h * 0.34)
            top_h = max(10, gap_y - gap // 2)
            bot_y = gap_y + gap // 2
            for rx, ry, rw, rh in ((px, 0, pw, top_h), (px, bot_y, pw, h - bot_y)):
                pygame.draw.rect(surface, (42, 168, 86), (rx, ry, rw, rh))
                pygame.draw.rect(surface, (86, 216, 122), (rx + 4, ry, max(4, rw // 4), rh))
                pygame.draw.rect(surface, (24, 108, 56), (rx, ry, rw, rh), 2)
            cap_h = max(8, int(h * 0.08))
            for cy in (top_h - cap_h, bot_y):
                pygame.draw.rect(surface, (52, 186, 96), (px - 5, cy, pw + 10, cap_h), border_radius=3)
                pygame.draw.rect(surface, (24, 108, 56), (px - 5, cy, pw + 10, cap_h), 2, border_radius=3)
        # Ground strip.
        gh = int(h * 0.14)
        pygame.draw.rect(surface, (86, 182, 74), (0, h - gh, w, max(5, gh // 3)))
        pygame.draw.rect(surface, (214, 188, 124), (0, h - gh + max(5, gh // 3), w, gh))
        # Bird.
        bx, by, br = int(w * 0.44), int(h * 0.46), max(10, int(h * 0.11))
        pygame.draw.circle(surface, (255, 210, 62), (bx, by), br)
        pygame.draw.circle(surface, (206, 138, 22), (bx, by), br, 2)
        pygame.draw.ellipse(surface, (255, 240, 170), (bx - br, by - br // 6, int(br * 1.1), int(br * 0.7)))
        pygame.draw.circle(surface, (255, 255, 255), (bx + br // 3, by - br // 4), max(4, br // 3))
        pygame.draw.circle(surface, (24, 24, 34), (bx + br // 2, by - br // 4), max(2, br // 6))
        pygame.draw.polygon(surface, (244, 114, 48), [(bx + br - 2, by - 2), (bx + int(br * 1.6), by + 2), (bx + br - 2, by + 7)])
    elif game.id == "escape-drive":
        horizon = int(h * 0.48)
        for y in range(horizon):
            t = y / max(1, horizon)
            color = _mix((20, 14, 52), (104, 36, 108), t / 0.55) if t < 0.55 else _mix((104, 36, 108), (248, 124, 96), (t - 0.55) / 0.45)
            pygame.draw.line(surface, color, (0, y), (w, y))
        sun_r = int(h * 0.22)
        sun_c = (w // 2, horizon)
        for dy in range(-sun_r, 1):
            t = (dy + sun_r) / max(1, sun_r)
            if t > 0.55 and int(t * 24) % 3 == 0:
                continue
            half = int(math.sqrt(max(0, sun_r * sun_r - dy * dy)))
            pygame.draw.line(surface, _mix((255, 232, 132), (255, 92, 136), t), (sun_c[0] - half, sun_c[1] + dy), (sun_c[0] + half, sun_c[1] + dy))
        # Ground & perspective road.
        pygame.draw.rect(surface, (46, 28, 70), (0, horizon, w, h - horizon))
        road = [(int(w * 0.46), horizon), (int(w * 0.54), horizon), (int(w * 0.88), h), (int(w * 0.12), h)]
        rumble = [(int(w * 0.44), horizon), (int(w * 0.56), horizon), (int(w * 0.94), h), (int(w * 0.06), h)]
        pygame.draw.polygon(surface, (224, 62, 92), rumble)
        pygame.draw.polygon(surface, (52, 50, 70), road)
        for dash in range(4):
            t0 = (dash + 0.1) / 4.2
            t1 = (dash + 0.6) / 4.2
            y0 = int(horizon + (h - horizon) * t0 * t0)
            y1 = int(horizon + (h - horizon) * t1 * t1)
            pygame.draw.line(surface, YELLOW, (w // 2, y0), (w // 2, y1), max(2, int(4 * t1)))
        # Mini rear-view red sports car.
        cw, ch = int(w * 0.34), int(h * 0.24)
        cx, cy = w // 2, int(h * 0.78)
        pygame.draw.ellipse(surface, (0, 0, 0, 110), (cx - cw // 2 - 4, cy + ch // 2 - 6, cw + 8, 12))
        pygame.draw.polygon(surface, (186, 32, 56), [(cx - int(cw * 0.34), cy - ch // 2), (cx + int(cw * 0.34), cy - ch // 2), (cx + int(cw * 0.44), cy - ch // 10), (cx - int(cw * 0.44), cy - ch // 10)])
        pygame.draw.polygon(surface, (30, 40, 70), [(cx - int(cw * 0.28), cy - int(ch * 0.42)), (cx + int(cw * 0.28), cy - int(ch * 0.42)), (cx + int(cw * 0.36), cy - ch // 8), (cx - int(cw * 0.36), cy - ch // 8)])
        pygame.draw.rect(surface, (228, 44, 72), (cx - cw // 2, cy - ch // 8, cw, int(ch * 0.54)), border_radius=5)
        pygame.draw.rect(surface, (255, 86, 92), (cx - int(cw * 0.44), cy, int(cw * 0.24), max(4, ch // 5)), border_radius=2)
        pygame.draw.rect(surface, (255, 86, 92), (cx + int(cw * 0.20), cy, int(cw * 0.24), max(4, ch // 5)), border_radius=2)
        pygame.draw.rect(surface, (245, 245, 250), (cx - 4, cy - ch // 8, 3, int(ch * 0.54)))
        pygame.draw.rect(surface, (245, 245, 250), (cx + 2, cy - ch // 8, 3, int(ch * 0.54)))
    else:
        dark = _mix(accent, (14, 16, 30), 0.72)
        for y in range(h):
            pygame.draw.line(surface, _mix(accent, dark, y / max(1, h)), (0, y), (w, y))
        font = pygame.font.SysFont(FONT_NAMES, max(24, int(h * 0.42)), bold=True)
        letter = font.render(game.title[:1].upper(), True, TEXT)
        surface.blit(letter, letter.get_rect(center=(w // 2, h // 2)))

    # Rounded mask by copying corners cleanly via SRCALPHA shape.
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=max(8, min(w, h) // 16))
    surface.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

    _art_cache[key] = surface
    return surface


def _draw_card(
    screen: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    game: GameEntry,
    thumb: pygame.Surface | None,
    rect: pygame.Rect,
    highlighted: bool,
    hold_progress: float,
    u: float,
) -> None:
    accent = _accent(game.id)
    radius = max(10, int(16 * u))

    # Drop shadow.
    shadow_rect = rect.move(0, max(4, int((10 if highlighted else 5) * u)))
    _draw_panel(screen, shadow_rect, fill=(4, 6, 14), alpha=120 if highlighted else 80, border=None, radius=radius)

    # Outer glow when selected.
    if highlighted:
        glow = rect.inflate(max(6, int(10 * u)), max(6, int(10 * u)))
        _draw_panel(screen, glow, fill=accent, alpha=45, border=None, radius=radius + 4)

    _draw_panel(
        screen,
        rect,
        fill=CARD_ACTIVE_FILL if highlighted else CARD_FILL,
        alpha=240 if highlighted else 205,
        border=YELLOW if hold_progress > 0.0 and highlighted else (accent if highlighted else PANEL_BORDER),
        radius=radius,
        border_width=max(2, int((3 if highlighted else 2) * u)),
    )

    pad = max(8, int(12 * u))
    footer_h = max(46, int(58 * u))
    art_rect = pygame.Rect(rect.x + pad, rect.y + pad, rect.width - 2 * pad, rect.height - footer_h - pad)
    if art_rect.width > 10 and art_rect.height > 10:
        art = _make_cover_art(game, art_rect.size)
        screen.blit(art, art_rect.topleft)
        if thumb is not None:
            tw, th = thumb.get_size()
            fit_scale = min((art_rect.width * 0.62) / max(1, tw), (art_rect.height * 0.62) / max(1, th))
            scaled = pygame.transform.smoothscale(thumb, (max(1, int(tw * fit_scale)), max(1, int(th * fit_scale))))
            screen.blit(scaled, scaled.get_rect(center=(art_rect.centerx, art_rect.centery + int(art_rect.height * 0.08))))
        pygame.draw.rect(screen, (*accent, 140) if highlighted else PANEL_BORDER, art_rect, 1, border_radius=max(6, min(art_rect.size) // 16))

    # Active badge in top-right corner of the artwork.
    if highlighted:
        badge = "MANTÉN PELLIZCO" if hold_progress > 0.0 else "LISTO"
        badge_color = YELLOW if hold_progress > 0.0 else accent
        _draw_pill(screen, fonts["tiny"], badge, badge_color, (art_rect.right - int(6 * u), art_rect.y + int(6 * u)), "topright", u)

    # Game title inside the bottom band of the card.
    title_y = art_rect.bottom + (footer_h - (int(12 * u) if highlighted and hold_progress > 0.0 else 0)) // 2
    lines = _wrap_text(fonts["card"], game.title, rect.width - 2 * pad)
    if len(lines) == 1:
        _draw_text(screen, fonts["card"], lines[0], YELLOW if highlighted else TEXT, (rect.centerx, title_y), "center", shadow=False)
    else:
        line_h = fonts["card"].get_linesize()
        start_y = title_y - line_h // 2
        for i, line in enumerate(lines[:2]):
            _draw_text(screen, fonts["card"], line, YELLOW if highlighted else TEXT, (rect.centerx, start_y + i * line_h), "center", shadow=False)

    # Confirm progress bar on the active card.
    if highlighted and hold_progress > 0.0:
        bar = pygame.Rect(rect.x + pad, rect.bottom - max(10, int(12 * u)), rect.width - 2 * pad, max(5, int(7 * u)))
        _draw_bar(screen, bar, hold_progress, YELLOW)


def _draw_camera_panel(
    screen: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    rect: pygame.Rect,
    preview_rgb: np.ndarray | None,
    landmarks: Sequence[tuple[float, float]] | None,
    hand_visible: bool,
    camera_available: bool,
    count: int,
    selected: int,
    selection_bounds: tuple[float, float],
    hold_progress: float,
    u: float,
) -> None:
    _draw_panel(screen, rect, alpha=225, radius=max(10, int(14 * u)))
    pad = max(8, int(10 * u))
    _draw_text(screen, fonts["small"], "CÁMARA", MUTED, (rect.x + pad + 2, rect.y + max(6, int(9 * u))), shadow=False)

    if not camera_available:
        pill_text, pill_color = "SIN CÁMARA", RED
    elif hand_visible:
        pill_text, pill_color = "DETECTADA", GREEN
    else:
        pill_text, pill_color = "NO VISIBLE", YELLOW
    _draw_pill(screen, fonts["tiny"], pill_text, pill_color, (rect.right - pad, rect.y + max(5, int(6 * u))), "topright", u)

    header_h = max(28, int(34 * u))
    avail_w = rect.width - 2 * pad
    avail_h = rect.height - header_h - pad
    cam_w = min(avail_w, int(avail_h * 4 / 3))
    cam_h = max(40, int(cam_w * 0.75))
    cam_rect = pygame.Rect(0, 0, cam_w, cam_h)
    cam_rect.center = (rect.centerx, rect.y + header_h + avail_h // 2)

    pygame.draw.rect(screen, (8, 10, 20), cam_rect)
    if preview_rgb is not None:
        try:
            surface = pygame.surfarray.make_surface(preview_rgb.swapaxes(0, 1))
            screen.blit(pygame.transform.smoothscale(surface, cam_rect.size), cam_rect.topleft)
        except (AttributeError, ValueError, pygame.error):
            pass

    def x_px(val: float) -> int:
        return cam_rect.x + int(_clamp(val, 0.0, 1.0) * cam_rect.width)

    # Selection column overlays so hand-to-game mapping is obvious.
    if count > 0:
        lo, hi = selection_bounds
        for i in range(count):
            x0 = x_px(lo + (hi - lo) * i / count)
            x1 = x_px(lo + (hi - lo) * (i + 1) / count)
            if i == selected:
                _draw_overlay(screen, YELLOW if hold_progress > 0.0 else CYAN, 55, pygame.Rect(x0, cam_rect.y, max(1, x1 - x0), cam_rect.height))
            pygame.draw.line(screen, (220, 224, 244), (x0, cam_rect.y), (x0, cam_rect.bottom), 1)
        pygame.draw.line(screen, (220, 224, 244), (x_px(hi), cam_rect.y), (x_px(hi), cam_rect.bottom), 1)

    # Hand skeleton + pinch line + confirm ring.
    if landmarks and len(landmarks) >= 21:
        points = [
            (cam_rect.x + int(_clamp(lx, 0.0, 1.0) * cam_rect.width), cam_rect.y + int(_clamp(ly, 0.0, 1.0) * cam_rect.height))
            for lx, ly in landmarks
        ]
        for a, b in HAND_CONNECTIONS:
            pygame.draw.line(screen, SKELETON, points[a], points[b], max(1, int(2 * u)))
        for pt in points:
            pygame.draw.circle(screen, TEXT, pt, max(2, int(2.5 * u)))
        pygame.draw.line(screen, YELLOW, points[THUMB_TIP], points[INDEX_TIP], max(2, int(2 * u)))
        center = points[MIDDLE_MCP]
        r = max(8, int(12 * u))
        pygame.draw.circle(screen, CYAN, center, r, max(2, int(2.5 * u)))
        if hold_progress > 0.0:
            _draw_progress_ring(screen, center, r + max(5, int(7 * u)), max(3, int(4 * u)), hold_progress, YELLOW)

    if not camera_available and preview_rgb is None:
        _draw_overlay(screen, (0, 0, 0), 150, cam_rect)
        _draw_text(screen, fonts["small"], "Sin cámara", YELLOW, (cam_rect.centerx, cam_rect.centery - int(10 * u)), "center")
        _draw_text(screen, fonts["tiny"], "Usa flechas y Enter", MUTED, (cam_rect.centerx, cam_rect.centery + int(12 * u)), "center")
    elif preview_rgb is None:
        _draw_text(screen, fonts["small"], "Iniciando cámara...", MUTED, cam_rect.center, "center")

    pygame.draw.rect(screen, PANEL_BORDER, cam_rect, max(1, int(2 * u)))


def _draw_info_panel(
    screen: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    rect: pygame.Rect,
    game: GameEntry | None,
    hold_progress: float,
    hand_visible: bool,
    u: float,
) -> None:
    _draw_panel(screen, rect, alpha=220, radius=max(10, int(14 * u)))
    pad = max(14, int(20 * u))
    accent = _accent(game.id) if game else CYAN

    if game is not None:
        _draw_text(screen, fonts["tiny"], "JUEGO SELECCIONADO", accent, (rect.x + pad, rect.y + pad - int(2 * u)), shadow=False)
        _draw_text(screen, fonts["title"], game.title, TEXT, (rect.x + pad, rect.y + pad + int(18 * u)))
        desc = game.description or "Pulsa Enter o pellizca para comenzar."
        desc_y = rect.y + pad + int(62 * u)
        for line in _wrap_text(fonts["body"], desc, rect.width - 2 * pad)[:2]:
            _draw_text(screen, fonts["body"], line, MUTED, (rect.x + pad, desc_y), shadow=False)
            desc_y += fonts["body"].get_linesize()

        if hold_progress > 0.0:
            bar_w = min(int(360 * u), rect.width - 2 * pad)
            bar_rect = pygame.Rect(rect.x + pad, desc_y + int(8 * u), bar_w, max(8, int(10 * u)))
            _draw_bar(screen, bar_rect, hold_progress, YELLOW)
            _draw_text(screen, fonts["tiny"], "INICIANDO...", YELLOW, (bar_rect.right + int(12 * u), bar_rect.centery), "midleft", shadow=False)

    # Divider + concise control legend at the bottom of the panel.
    div_y = rect.bottom - max(52, int(60 * u))
    pygame.draw.line(screen, (52, 56, 92), (rect.x + pad, div_y), (rect.right - pad, div_y), 1)

    controls = [
        ("hand", "Mano ← →", "Elegir juego", CYAN if hand_visible else MUTED),
        ("pinch", "Pellizcar", "Mantén para jugar", YELLOW if hold_progress > 0.0 else CYAN),
        ("keys", "Teclado", "← → · Enter · F5 · Esc", MUTED),
    ]
    col_w = (rect.width - 2 * pad) // len(controls)
    icon_s = max(24, int(30 * u))
    row_cy = div_y + (rect.bottom - div_y) // 2
    for i, (icon, label, sub, color) in enumerate(controls):
        cx = rect.x + pad + i * col_w
        _draw_icon(screen, icon, (cx + icon_s // 2, row_cy), icon_s, color)
        tx = cx + icon_s + max(8, int(10 * u))
        _draw_text(screen, fonts["small"], label, TEXT, (tx, row_cy - int(9 * u)), "midleft", shadow=False)
        _draw_text(screen, fonts["tiny"], sub, MUTED, (tx, row_cy + int(10 * u)), "midleft", shadow=False)


# --- public API ---------------------------------------------------------------


def draw_hub(
    screen: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    games: list[GameEntry],
    thumbs: list[pygame.Surface | None],
    selected: int,
    hold_progress: float,
    hand_visible: bool,
    preview_rgb: np.ndarray | None,
    error_text: str | None,
    landmarks: Sequence[tuple[float, float]] | None = None,
    selection_bounds: tuple[float, float] = (0.15, 0.85),
    camera_available: bool = True,
) -> None:
    size = screen.get_size()
    width, height = size
    u = _scale_unit(size)
    f = _fonts_for(size, fonts)

    screen.blit(_background(size), (0, 0))

    # Subtle radial glow behind the selected game.
    if games:
        accent = _accent(games[selected].id)
        glow_r = int(min(width, height) * 0.42)
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            pygame.draw.circle(glow, (*accent, 5), (glow_r, glow_r), int(glow_r * i / 6))
        screen.blit(glow, (width // 2 - glow_r, int(height * 0.40) - glow_r))

    # Header.
    _draw_pill(screen, f["tiny"], "CENTRO DE JUEGOS", CYAN, (width // 2, int(height * 0.03)), "midtop", u)
    _draw_text(screen, f["hero"], "ELIGE UN JUEGO", TEXT, (width // 2, int(height * 0.105)), "center")
    status_line = HELP_WITH_HAND if hand_visible else HELP_NO_HAND
    _draw_text(screen, f["body"], status_line, MUTED if hand_visible else YELLOW, (width // 2, int(height * 0.162)), "center")

    # Card strip.
    count = len(games)
    margin_x = int(width * 0.045)
    strip_w = width - 2 * margin_x
    card_center_y = int(height * 0.395)
    if count > 0:
        gap = max(14, int(24 * u))
        base_w = min(int((strip_w - gap * (count - 1)) / max(count, 1) * 0.88), int(330 * u))
        base_h = int(base_w * 0.76)
        total_w = count * base_w + (count - 1) * gap
        start_x = (width - total_w) // 2

        for index, game in enumerate(games):
            is_selected = index == selected
            scale = 1.09 if is_selected else 0.96
            w, h = int(base_w * scale), int(base_h * scale)
            cx = start_x + index * (base_w + gap) + base_w // 2
            cy = card_center_y - (int(8 * u) if is_selected else 0)
            rect = pygame.Rect(0, 0, w, h)
            rect.center = (cx, cy)
            thumb = thumbs[index] if index < len(thumbs) else None
            _draw_card(screen, f, game, thumb, rect, is_selected, hold_progress, u)

        # Hand position indicator directly beneath the card strip.
        if landmarks and len(landmarks) > MIDDLE_MCP:
            lo, hi = selection_bounds
            slot_ratio = _clamp((landmarks[MIDDLE_MCP][0] - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
            hx = start_x + int(slot_ratio * total_w)
            hy = card_center_y + int(base_h * 0.59)
            tri = max(6, int(8 * u))
            pygame.draw.polygon(screen, CYAN, [(hx, hy - tri), (hx - tri, hy + tri // 2), (hx + tri, hy + tri // 2)])
            _draw_text(screen, f["tiny"], "TU MANO", CYAN, (hx, hy + tri // 2 + 2), "midtop")

    # Bottom row: game details/controls on the left, live camera feedback on the right.
    bottom_margin = int(height * 0.03)
    bottom_top = int(height * 0.675)
    panel_h = height - bottom_top - bottom_margin
    cam_panel_w = min(int(width * 0.28), int((panel_h - int(40 * u)) * 4 / 3) + int(24 * u))
    cam_panel_w = max(cam_panel_w, int(230 * u))
    gap_bottom = max(14, int(18 * u))
    cam_rect = pygame.Rect(width - margin_x - cam_panel_w, bottom_top, cam_panel_w, panel_h)
    info_rect = pygame.Rect(margin_x, bottom_top, cam_rect.x - margin_x - gap_bottom, panel_h)

    selected_game = games[selected] if games else None
    _draw_info_panel(screen, f, info_rect, selected_game, hold_progress, hand_visible, u)
    _draw_camera_panel(
        screen,
        f,
        cam_rect,
        preview_rgb,
        landmarks,
        hand_visible,
        camera_available,
        count,
        selected,
        selection_bounds,
        hold_progress,
        u,
    )

    # Error / warning banner at top-right or top-center (non-intrusive pill).
    if error_text:
        surface = f["small"].render(error_text, True, TEXT)
        pad_x, pad_y = max(14, int(18 * u)), max(8, int(10 * u))
        bg = pygame.Rect(0, 0, surface.get_width() + 2 * pad_x, surface.get_height() + 2 * pad_y)
        bg.topright = (width - margin_x, int(height * 0.03))
        _draw_panel(screen, bg, fill=ERROR_BG, alpha=235, border=(255, 160, 170), radius=bg.height // 2)
        screen.blit(surface, surface.get_rect(center=bg.center))


def draw_message(
    screen: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    text: str,
    subtitle: str = "Un momento por favor...",
) -> None:
    size = screen.get_size()
    width, height = size
    u = _scale_unit(size)
    f = _fonts_for(size, fonts)

    screen.blit(_background(size), (0, 0))
    title_surf = f["title"].render(text, True, TEXT)
    sub_surf = f["body"].render(subtitle, True, MUTED)
    box_w = max(title_surf.get_width(), sub_surf.get_width()) + int(96 * u)
    box_h = int(140 * u)
    rect = pygame.Rect(0, 0, min(box_w, int(width * 0.85)), box_h)
    rect.center = (width // 2, height // 2)
    _draw_panel(screen, rect, fill=CARD_ACTIVE_FILL, alpha=235, border=CYAN, radius=max(14, int(20 * u)))
    _draw_text(screen, f["title"], text, TEXT, (rect.centerx, rect.centery - int(16 * u)), "center")
    _draw_text(screen, f["body"], subtitle, MUTED, (rect.centerx, rect.centery + int(26 * u)), "center", shadow=False)
