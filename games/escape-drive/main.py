"""Escape Drive: hand steering plus EEG concentration speed control."""

from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path

# Bootstrap so the game also runs directly from its own folder.
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pygame

import handkit.env
from eegkit.signal import POOR_SIGNAL_LIMIT, ConcentrationFilter, calibrate
from eegkit.source import SimulatedSource, make_source
from handkit.axis import WheelController, WheelHandInput, WheelState
from handkit.gestures import (
    MIDDLE_MCP,
    HoldConfirm,
    PinchDetector,
    grip_ratio,
    pinch_ratio,
)
from handkit.tracker import HandTracker, HandFrame
from handkit.worker import TrackerThread
from hub_app.selection import SelectionTracker

from drive_logic import DriveConfig, DriveWorld
from render import CameraFeed, MenuItem, Renderer, View, eeg_status, format_time

WIDTH, HEIGHT = 960, 640
FPS = 60
CALIBRATE_HAND_S = 2.0
CALIBRATE_EEG_S = 15.0
HAND_CENTER_TOLERANCE = 0.15
LANDMARK_COUNT = 21
COUNTDOWN_S = 3.0
HIT_FLASH_S = 0.45
MESSAGE_S = 3.5
# Ignore gestures briefly on entry so a pinch held from the hub does not
# activate a menu option.
GESTURE_COOLDOWN_S = 1.5

START, CAL_HAND, CAL_EEG, SIM_TOGGLE, DEVICE, QUIT_ITEM = range(6)


def _hand_position(frame: HandFrame) -> tuple[float, float] | None:
    if not frame.landmarks or len(frame.landmarks) <= MIDDLE_MCP:
        return None
    landmark = frame.landmarks[MIDDLE_MCP]
    return (float(landmark[0]), float(landmark[1]))


def _frame_hands(frame: HandFrame) -> list[list[tuple[float, float]]]:
    if frame.hands:
        return [h for h in frame.hands if len(h) >= LANDMARK_COUNT]
    if frame.landmarks and len(frame.landmarks) >= LANDMARK_COUNT:
        return [frame.landmarks]
    return []


def _make_horn_sound() -> pygame.mixer.Sound | None:
    """Synthesize a dual-tone car klaxon (F4 + A4) without external audio files."""
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
        rate = 22050
        duration = 0.45
        t = np.linspace(0.0, duration, int(rate * duration), endpoint=False)
        # Dual-tone automotive horn with warm odd/even harmonics.
        f1, f2 = 349.23, 440.0
        wave = (
            0.45 * np.sin(2.0 * np.pi * f1 * t)
            + 0.20 * np.sin(2.0 * np.pi * (2 * f1) * t)
            + 0.12 * np.sin(2.0 * np.pi * (3 * f1) * t)
            + 0.45 * np.sin(2.0 * np.pi * f2 * t)
            + 0.20 * np.sin(2.0 * np.pi * (2 * f2) * t)
            + 0.12 * np.sin(2.0 * np.pi * (3 * f2) * t)
        )
        wave = np.tanh(wave * 1.1) * 0.35
        samples = (wave * 32767).astype(np.int16)
        init_channels = pygame.mixer.get_init()[2]
        if init_channels == 2:
            samples = np.column_stack((samples, samples))
        return pygame.sndarray.make_sound(samples)
    except Exception:
        return None


class Game:
    """Owns screens, devices and the loop; delegates drawing to Renderer."""

    def __init__(self) -> None:
        pygame.init()
        if handkit.env.windowed():
            self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        else:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Escape en Ruta")
        self.clock = pygame.time.Clock()
        self.renderer = Renderer(self.screen)

        self.config = DriveConfig()
        self.wheel = WheelController()
        self.focus_filter = ConcentrationFilter()
        self.tracker = TrackerThread(
            HandTracker(handkit.env.model_path(), handkit.env.camera_index(), num_hands=2)
        )
        self.camera_ok = self.tracker.start()
        self._horn_sound = _make_horn_sound()
        self._horn_channel: pygame.mixer.Channel | None = None

        self.manual_target = 50.0
        self.source = make_source()
        self.source.start()
        self.simulated = isinstance(self.source, SimulatedSource)
        self.last_eeg_at: float | None = None

        self.screen_state = "MENU"
        self.menu = SelectionTracker(len(self._options()))
        self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S
        self.message = ""
        self.message_until = 0.0
        self.world: DriveWorld | None = None
        self.frame = HandFrame(None, None)
        self.hand: tuple[float, float] | None = None
        self.eeg_state = self.source.latest()
        self.focus = self.focus_filter.value
        self.steer = 0.0
        self.wheel_state = WheelState(0.0, 0, False, None, None)
        self.horn_active = False
        self.countdown_end = 0.0
        self.hit_until = 0.0
        self.seen_hits = 0
        self.best_score = 0
        self.new_record = False

        self.pinch = PinchDetector()
        self.confirm = HoldConfirm()
        self.hold = HoldConfirm(CALIBRATE_HAND_S)
        self.samples: list[float] = []
        self.calibration_start = 0.0
        self.last_sample_at: float | None = None
        self.calibration_x = 0.5

    @property
    def selected(self) -> int:
        return self.menu.index

    def _options(self) -> list[MenuItem]:
        return [
            MenuItem("Jugar", "Empieza la carrera: escapa de la tormenta.", "play"),
            MenuItem("Calibrar mano", "Define dónde está tu mano cuando el volante va recto.", "hand"),
            MenuItem("Calibrar EEG", "Mide tu rango de concentración durante 15 segundos.", "eeg"),
            MenuItem(
                f"EEG simulado: {'sí' if self.simulated else 'no'}",
                "Alterna entre el sensor real y la simulación.",
                "toggle_on" if self.simulated else "toggle_off",
            ),
            MenuItem("Revisar equipo", "Comprueba cámara, mano y sensor EEG.", "check"),
            MenuItem("Salir", "Vuelve al selector de juegos.", "exit"),
        ]

    def _say(self, message: str) -> None:
        self.message = message
        self.message_until = time.monotonic() + MESSAGE_S

    def _feed(self) -> CameraFeed:
        return CameraFeed(
            rgb=self.frame.rgb,
            landmarks=self.frame.landmarks,
            hands=_frame_hands(self.frame),
            hand=self.hand,
            available=self.camera_ok,
        )

    def _set_horn_audio(self, active: bool) -> None:
        if self._horn_sound is None:
            return
        try:
            if active:
                if self._horn_channel is None or not self._horn_channel.get_busy():
                    self._horn_channel = self._horn_sound.play(loops=-1)
            elif self._horn_channel is not None and self._horn_channel.get_busy():
                self._horn_channel.fadeout(60)
        except pygame.error:
            pass

    def _to_menu(self, message: str = "") -> None:
        self._set_horn_audio(False)
        self.horn_active = False
        self.screen_state = "MENU"
        if message:
            self._say(message)
        self.menu.index = 0
        self.confirm.reset()
        self.pinch.update(None)
        self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S

    def _start_run(self) -> None:
        self.world = DriveWorld(self.config, random.Random())
        self.screen_state = "COUNTDOWN"
        self.countdown_end = time.monotonic() + COUNTDOWN_S
        self.message = ""
        self.hand = None
        self.steer = 0.0
        self.wheel.reset()
        self.wheel_state = WheelState(0.0, 0, False, None, None)
        self.horn_active = False
        self._set_horn_audio(False)
        self.seen_hits = 0
        self.hit_until = 0.0
        self.new_record = False
        self.focus = self.focus_filter.value

    def _set_manual(self, value: float | None) -> None:
        if isinstance(self.source, SimulatedSource):
            self.source.set_manual(value)
        if value is None:
            self.manual_target = 50.0
            self._say("EEG simulado: automático")
        else:
            self.manual_target = max(0.0, min(100.0, value))
            self._say(f"Atención simulada: {self.manual_target:.0f}")

    def _toggle_simulated(self) -> None:
        if isinstance(self.source, SimulatedSource):
            candidate = make_source(dict(os.environ, EEG_SIM="0"))
            if isinstance(candidate, SimulatedSource):
                self._say("Configura EEG_PORT para usar el sensor real.")
                return
            self.source.stop()
            self.source = candidate
            self.source.start()
            self.simulated = False
            self._say("Sensor EEG real activado.")
        else:
            self.source.stop()
            self.source = SimulatedSource()
            self.source.start()
            self.simulated = True
            self._say("EEG simulado activado.")
        self.eeg_state = self.source.latest()

    def _enter(self, state: str) -> None:
        self.screen_state = state
        self.confirm.reset()
        self.pinch.update(None)
        self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S

    def _activate(self) -> None:
        if self.selected == START:
            self._start_run()
        elif self.selected == CAL_HAND:
            self._enter("CALIBRATE_HAND")
            self.hold.reset()
        elif self.selected == CAL_EEG:
            self._enter("CALIBRATE_EEG")
            self.samples = []
            self.last_sample_at = None
            self.calibration_start = time.monotonic()
        elif self.selected == SIM_TOGGLE:
            self._toggle_simulated()
            self.confirm.reset()
            self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S
        elif self.selected == DEVICE:
            self._enter("DEVICE")
        elif self.selected == QUIT_ITEM:
            self.screen_state = "QUIT"

    def _events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.screen_state = "QUIT"
                return
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                if self.screen_state == "MENU":
                    self.screen_state = "QUIT"
                else:
                    self._to_menu()
                return

            if self.screen_state == "MENU":
                if event.key in (pygame.K_UP, pygame.K_LEFT):
                    self.menu.step(-1)
                elif event.key in (pygame.K_DOWN, pygame.K_RIGHT):
                    self.menu.step(1)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._activate()
                continue

            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.screen_state in (
                "RESULTS",
                "DEVICE",
            ):
                self._to_menu()
                continue

            if self.simulated and self.screen_state in ("PLAY", "COUNTDOWN", "CALIBRATE_EEG", "DEVICE"):
                if event.key == pygame.K_UP:
                    self._set_manual(self.manual_target + 10.0)
                elif event.key == pygame.K_DOWN:
                    self._set_manual(self.manual_target - 10.0)
                elif event.key == pygame.K_0:
                    self._set_manual(None)

    def _pinched(self, frame: HandFrame) -> bool:
        if not frame.landmarks or len(frame.landmarks) < LANDMARK_COUNT:
            return self.pinch.update(None)
        return self.pinch.update(pinch_ratio(frame.landmarks))

    def _gesture_confirmed(self, frame: HandFrame, now: float) -> bool:
        if now < self.gesture_ready_at:
            self.pinch.update(None)
            self.confirm.reset()
            return False
        return self.confirm.update(self._pinched(frame), now)

    def _update_menu(self, frame: HandFrame, now: float) -> None:
        if now < self.gesture_ready_at:
            self.pinch.update(None)
            self.confirm.reset()
            return
        before = self.menu.index
        self.menu.update_from_x(self.hand[0] if self.hand else None)
        if self.menu.index != before:
            self.confirm.reset()
        if self.confirm.update(self._pinched(frame), now):
            self._activate()

    def _update_calibrate_hand(self, now: float) -> None:
        hand = self.hand
        centered = hand is not None and abs(hand[0] - 0.5) <= HAND_CENTER_TOLERANCE
        if hand is not None:
            self.calibration_x = hand[0]
        if self.hold.update(centered, now):
            self.wheel.calibrate(self.calibration_x)
            self._to_menu("Mano calibrada: ese es tu volante recto.")

    def _update_calibrate_eeg(self, now: float) -> None:
        state = self.source.latest()
        self.eeg_state = state
        if (
            state.attention is not None
            and state.poor_signal is not None
            and state.poor_signal < POOR_SIGNAL_LIMIT
            and state.updated_at != self.last_sample_at
        ):
            self.samples.append(float(state.attention))
            self.last_sample_at = state.updated_at
        if now - self.calibration_start >= CALIBRATE_EEG_S:
            if self.samples:
                low, high = calibrate(self.samples)
                self.focus_filter.set_range(low, high)
                self._to_menu(f"EEG calibrado: rango {low:.0f}-{high:.0f}.")
            else:
                self._to_menu("No llegaron muestras de atención del EEG.")

    def _read_focus(self) -> None:
        state = self.source.latest()
        self.eeg_state = state
        # The device reports about once per second: filter each reading once,
        # not once per frame, or the smoothing collapses.
        if state.updated_at != self.last_eeg_at:
            self.last_eeg_at = state.updated_at
            self.focus = self.focus_filter.update(state.attention, state.poor_signal)

    def _read_steer(self, frame: HandFrame, keys: pygame.key.ScancodeWrapper) -> None:
        inputs = [
            WheelHandInput(
                x=float(lms[MIDDLE_MCP][0]),
                y=float(lms[MIDDLE_MCP][1]),
                grip_ratio=grip_ratio(lms),
            )
            for lms in _frame_hands(frame)
        ]
        state = self.wheel.update(inputs)
        steer = state.steer
        horn = state.horn
        if keys[pygame.K_LEFT]:
            steer = -1.0
        elif keys[pygame.K_RIGHT]:
            steer = 1.0
        if keys[pygame.K_h] or keys[pygame.K_SPACE]:
            horn = True
        self.wheel_state = state
        self.steer = steer
        self.horn_active = horn
        self._set_horn_audio(horn)

    def _update_play(self, dt: float, now: float, frame: HandFrame, keys: pygame.key.ScancodeWrapper) -> None:
        if self.world is None:
            return
        self._read_focus()
        self._read_steer(frame, keys)
        self.world.step(dt, self.steer, self.focus)
        if self.world.hits > self.seen_hits:
            self.seen_hits = self.world.hits
            self.hit_until = now + HIT_FLASH_S
            if self.world.lives > 0:
                plural = "vida" if self.world.lives == 1 else "vidas"
                self._say(f"¡Choque! Te queda{'' if self.world.lives == 1 else 'n'} {self.world.lives} {plural}")
        if self.world.over:
            self._set_horn_audio(False)
            self.horn_active = False
            self.new_record = self.world.score > self.best_score
            self.best_score = max(self.best_score, self.world.score)
            self._enter("RESULTS")

    def _update(self, dt: float, frame: HandFrame, keys: pygame.key.ScancodeWrapper) -> None:
        now = time.monotonic()
        self.hand = _hand_position(frame)
        if self.screen_state == "MENU":
            self._update_menu(frame, now)
        elif self.screen_state == "CALIBRATE_HAND":
            self._update_calibrate_hand(now)
        elif self.screen_state == "CALIBRATE_EEG":
            self._update_calibrate_eeg(now)
        elif self.screen_state == "COUNTDOWN":
            self._read_focus()
            self._read_steer(frame, keys)
            if now >= self.countdown_end:
                self.screen_state = "PLAY"
        elif self.screen_state == "PLAY":
            self._update_play(dt, now, frame, keys)
        elif self.screen_state in ("RESULTS", "DEVICE"):
            if self._gesture_confirmed(frame, now):
                self._to_menu()

    def _confirm_progress(self, now: float) -> float:
        if now < self.gesture_ready_at:
            return 0.0
        return self.confirm.progress(now)

    def _draw_menu(self, now: float) -> None:
        hand_slot = None
        if self.hand is not None:
            span = self.menu.hi - self.menu.lo
            hand_slot = (self.hand[0] - self.menu.lo) / span
        self.renderer.draw_menu(
            self._options(),
            self.selected,
            self._feed(),
            confirm=self._confirm_progress(now),
            hand_slot=hand_slot,
            columns=(self.menu.lo, self.menu.hi),
            message=self.message if now < self.message_until else "",
        )

    def _draw_play(self, now: float) -> None:
        if self.world is None:
            return
        config = self.config
        view = View(
            distance=self.world.distance,
            draw_distance=config.draw_distance,
            player_x=self.world.player_x,
            speed=self.world.speed,
            max_speed=config.max_speed,
            focus=self.focus,
            steer=self.steer,
            wheel_state=self.wheel_state,
            horn=self.horn_active,
            state=self.world.speed_controller.state,
            eeg_status=eeg_status(self.eeg_state, POOR_SIGNAL_LIMIT),
            chaser_gap=self.world.chaser_gap,
            chaser_max_gap=config.chaser_start_gap * 1.5,
            lives=self.world.lives,
            max_lives=config.lives,
            score=self.world.score,
            time_s=self.world.time_s,
            obstacles=self.world.obstacles,
            camera=self._feed(),
            steer_zone=(self.wheel.center, self.wheel.half_range, self.wheel.dead_zone),
            focus_marks=(config.brake_focus, config.low_focus, config.high_focus),
            invulnerable=self.world.invulnerable_s > 0.0,
            hit_flash=max(0.0, (self.hit_until - now) / HIT_FLASH_S),
            countdown=max(0.0, self.countdown_end - now) if self.screen_state == "COUNTDOWN" else None,
            simulated_hint=self.simulated,
            message=self.message if now < self.message_until else "",
        )
        self.renderer.draw_game(view)

    def _draw_results(self, now: float) -> None:
        if self.world is None:
            return
        stats = [
            ("PUNTOS", str(self.world.score)),
            ("TIEMPO", format_time(self.world.time_s)),
            ("DISTANCIA", f"{self.world.distance:.0f} m"),
            ("CHOQUES", str(self.world.hits)),
        ]
        self.renderer.draw_results(
            self.world.reason == "caught",
            stats,
            self.new_record,
            self._feed(),
            self._confirm_progress(now),
        )

    def _draw_device(self, now: float) -> None:
        state = self.source.latest()
        status = eeg_status(state, POOR_SIGNAL_LIMIT)
        signal_ok = status in ("SIM", "CONNECTED")
        attention = "-" if state.attention is None else f"{state.attention:.0f}"
        poor = "-" if state.poor_signal is None else str(state.poor_signal)
        rows = [
            ("Cámara", "OK" if self.camera_ok else "No disponible", self.camera_ok),
            ("Mano", "Detectada" if self.hand else "No visible", bool(self.hand) if self.camera_ok else None),
            ("Sensor EEG", {"SIM": "Simulado", "CONNECTED": "Conectado", "NO SIGNAL": "Sin señal", "DISCONNECTED": "Desconectado"}.get(status, status), signal_ok),
            ("Atención", attention, None if state.attention is None else True),
            ("Calidad de señal", "buena" if state.poor_signal == 0 else f"ruido {poor}", None if state.poor_signal is None else state.poor_signal < POOR_SIGNAL_LIMIT),
            ("Centro del volante", f"x = {self.wheel.center:.2f}", None),
        ]
        self.renderer.draw_device(rows, self._feed(), self._confirm_progress(now))

    def _draw(self) -> None:
        now = time.monotonic()
        if self.screen_state == "MENU":
            self._draw_menu(now)
        elif self.screen_state == "CALIBRATE_HAND":
            hand = self.hand
            inside = hand is not None and abs(hand[0] - 0.5) <= HAND_CENTER_TOLERANCE
            self.renderer.draw_calibrate_hand(self._feed(), HAND_CENTER_TOLERANCE, self.hold.progress(now), inside)
        elif self.screen_state == "CALIBRATE_EEG":
            elapsed = now - self.calibration_start
            state = self.eeg_state
            self.renderer.draw_calibrate_eeg(
                min(1.0, elapsed / CALIBRATE_EEG_S),
                CALIBRATE_EEG_S - elapsed,
                len(self.samples),
                state.attention,
                eeg_status(state, POOR_SIGNAL_LIMIT),
            )
        elif self.screen_state in ("PLAY", "COUNTDOWN"):
            self._draw_play(now)
        elif self.screen_state == "RESULTS":
            self._draw_results(now)
        elif self.screen_state == "DEVICE":
            self._draw_device(now)

    def run(self) -> int:
        try:
            while self.screen_state != "QUIT":
                dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                self._events()
                if self.screen_state == "QUIT":
                    break
                self.frame = self.tracker.latest()
                self._update(dt, self.frame, pygame.key.get_pressed())
                self._draw()
            return 0
        finally:
            self.tracker.stop()
            self.source.stop()
            pygame.quit()


def main() -> int:
    return Game().run()


if __name__ == "__main__":
    sys.exit(main())
