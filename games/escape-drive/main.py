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

import pygame

import handkit.env
from eegkit.signal import POOR_SIGNAL_LIMIT, ConcentrationFilter, calibrate
from eegkit.source import SimulatedSource, make_source
from handkit.axis import SteeringAxis
from handkit.gestures import MIDDLE_MCP, HoldConfirm, PinchDetector, pinch_ratio
from handkit.tracker import HandTracker, HandFrame
from handkit.worker import TrackerThread
from hub_app.selection import SelectionTracker

from drive_logic import DriveConfig, DriveWorld
from render import Renderer, View, eeg_status, format_time

WIDTH, HEIGHT = 960, 640
FPS = 60
CALIBRATE_HAND_S = 2.0
CALIBRATE_EEG_S = 15.0
HAND_CENTER_TOLERANCE = 0.15
LANDMARK_COUNT = 21
# Ignore gestures briefly on entry so a pinch held from the hub does not
# activate a menu option.
GESTURE_COOLDOWN_S = 1.5

START, CAL_HAND, CAL_EEG, SIM_TOGGLE, DEVICE, QUIT_ITEM = range(6)


def _hand_position(frame: HandFrame) -> tuple[float, float] | None:
    if not frame.landmarks or len(frame.landmarks) <= MIDDLE_MCP:
        return None
    landmark = frame.landmarks[MIDDLE_MCP]
    return (float(landmark[0]), float(landmark[1]))


class Game:
    """Owns screens, devices and the loop; delegates drawing to Renderer."""

    def __init__(self) -> None:
        pygame.init()
        if handkit.env.windowed():
            self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        else:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Escape Drive")
        self.clock = pygame.time.Clock()
        self.renderer = Renderer(self.screen)

        self.config = DriveConfig()
        self.axis = SteeringAxis()
        self.focus_filter = ConcentrationFilter()
        self.tracker = TrackerThread(
            HandTracker(handkit.env.model_path(), handkit.env.camera_index())
        )
        self.camera_ok = self.tracker.start()

        self.manual_target = 50.0
        self.source = make_source()
        self.source.start()
        self.simulated = isinstance(self.source, SimulatedSource)
        self.last_eeg_at: float | None = None

        self.screen_state = "MENU"
        self.menu = SelectionTracker(len(self._options()))
        self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S
        self.message = ""
        self.world: DriveWorld | None = None
        self.frame = HandFrame(None, None)
        self.hand: tuple[float, float] | None = None
        self.eeg_state = self.source.latest()
        self.focus = self.focus_filter.value
        self.steer = 0.0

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

    def _options(self) -> list[str]:
        mode = "on" if self.simulated else "off"
        return [
            "Start",
            "Calibrate hand",
            "Calibrate EEG",
            f"Simulated EEG: {mode}",
            "Device check",
            "Quit",
        ]

    def _to_menu(self, message: str = "") -> None:
        self.screen_state = "MENU"
        self.message = message
        self.menu.index = 0
        self.confirm.reset()
        self.pinch.update(None)
        self.gesture_ready_at = time.monotonic() + GESTURE_COOLDOWN_S

    def _start_run(self) -> None:
        self.world = DriveWorld(self.config, random.Random())
        self.screen_state = "PLAY"
        self.message = ""
        self.hand = None
        self.steer = 0.0
        self.focus = self.focus_filter.value

    def _set_manual(self, value: float | None) -> None:
        if isinstance(self.source, SimulatedSource):
            self.source.set_manual(value)
        if value is None:
            self.manual_target = 50.0
            self.message = "Simulated EEG: automatic"
        else:
            self.manual_target = max(0.0, min(100.0, value))
            self.message = f"Simulated attention: {self.manual_target:.0f}"

    def _toggle_simulated(self) -> None:
        if isinstance(self.source, SimulatedSource):
            candidate = make_source(dict(os.environ, EEG_SIM="0"))
            if isinstance(candidate, SimulatedSource):
                self.message = "Set EEG_PORT to use a device."
                return
            self.source.stop()
            self.source = candidate
            self.source.start()
            self.simulated = False
            self.message = "Device EEG enabled."
        else:
            self.source.stop()
            self.source = SimulatedSource()
            self.source.start()
            self.simulated = True
            self.message = "Simulated EEG enabled."
        self.eeg_state = self.source.latest()

    def _activate(self) -> None:
        if self.selected == START:
            self._start_run()
        elif self.selected == CAL_HAND:
            self.screen_state = "CALIBRATE_HAND"
            self.hold.reset()
            self.message = ""
        elif self.selected == CAL_EEG:
            self.screen_state = "CALIBRATE_EEG"
            self.samples = []
            self.last_sample_at = None
            self.calibration_start = time.monotonic()
            self.message = ""
        elif self.selected == SIM_TOGGLE:
            self._toggle_simulated()
        elif self.selected == DEVICE:
            self.screen_state = "DEVICE"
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

            if self.simulated and self.screen_state in ("PLAY", "CALIBRATE_EEG", "DEVICE"):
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

    def _update_menu(self, frame: HandFrame, now: float) -> None:
        if now < self.gesture_ready_at:
            self.pinch.update(None)
            self.confirm.reset()
            return
        hand = _hand_position(frame)
        before = self.menu.index
        self.menu.update_from_x(hand[0] if hand else None)
        if self.menu.index != before:
            self.confirm.reset()
        if self.confirm.update(self._pinched(frame), now):
            self._activate()

    def _update_calibrate_hand(self, frame: HandFrame, now: float) -> None:
        hand = _hand_position(frame)
        centered = hand is not None and abs(hand[0] - 0.5) <= HAND_CENTER_TOLERANCE
        if hand is not None:
            self.calibration_x = hand[0]
        if self.hold.update(centered, now):
            self.axis.calibrate(self.calibration_x)
            self._to_menu(f"Hand center calibrated at x={self.calibration_x:.2f}.")

    def _update_calibrate_eeg(self, now: float) -> None:
        state = self.source.latest()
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
                self._to_menu(f"EEG range {low:.0f}-{high:.0f} calibrated.")
            else:
                self._to_menu("No attention samples received.")

    def _update_play(self, dt: float, frame: HandFrame, keys: pygame.key.ScancodeWrapper) -> None:
        if self.world is None:
            return
        state = self.source.latest()
        self.eeg_state = state
        # The device reports about once per second: filter each reading once,
        # not once per frame, or the smoothing collapses.
        if state.updated_at != self.last_eeg_at:
            self.last_eeg_at = state.updated_at
            self.focus = self.focus_filter.update(state.attention, state.poor_signal)

        self.hand = _hand_position(frame)
        steer = self.axis.update(self.hand[0] if self.hand else None)
        if keys[pygame.K_LEFT]:
            steer = -1.0
        elif keys[pygame.K_RIGHT]:
            steer = 1.0
        self.steer = steer

        self.world.step(dt, steer, self.focus)
        if self.world.over:
            self.screen_state = "RESULTS"

    def _update(self, dt: float, frame: HandFrame, keys: pygame.key.ScancodeWrapper) -> None:
        now = time.monotonic()
        if self.screen_state == "DEVICE":
            self.hand = _hand_position(frame)
        if self.screen_state == "MENU":
            self._update_menu(frame, now)
        elif self.screen_state == "CALIBRATE_HAND":
            self._update_calibrate_hand(frame, now)
        elif self.screen_state == "CALIBRATE_EEG":
            self._update_calibrate_eeg(now)
        elif self.screen_state == "PLAY":
            self._update_play(dt, frame, keys)

    def _draw_menu(self) -> None:
        self.renderer.draw_panel(
            "ESCAPE DRIVE",
            self._options(),
            selected=self.selected,
            footer="Arrows + Enter or hand x + pinch-hold. Esc quits.",
        )

    def _draw_calibration(self) -> None:
        now = time.monotonic()
        if self.screen_state == "CALIBRATE_HAND":
            lines = [
                "Hold your hand at the centre of the camera.",
                f"Progress: {int(self.hold.progress(now) * 100):03d}%",
            ]
            progress = self.hold.progress(now)
        else:
            progress = (now - self.calibration_start) / CALIBRATE_EEG_S
            lines = [
                "Collecting attention samples for EEG calibration...",
                f"Progress: {int(min(1.0, progress) * 100):03d}%",
                f"Samples: {len(self.samples)}",
            ]
        self.renderer.draw_panel(
            "CALIBRATION",
            lines,
            progress=progress,
            footer="Esc returns to the menu.",
        )

    def _draw_play(self) -> None:
        if self.world is None:
            return
        view = View(
            distance=self.world.distance,
            draw_distance=self.config.draw_distance,
            player_x=self.world.player_x,
            speed=self.world.speed,
            focus=self.focus,
            steer=self.steer,
            state=self.world.speed_controller.state,
            eeg_status=eeg_status(self.eeg_state, POOR_SIGNAL_LIMIT),
            chaser_gap=self.world.chaser_gap,
            chaser_max_gap=self.config.chaser_start_gap * 1.5,
            lives=self.world.lives,
            score=self.world.score,
            time_s=self.world.time_s,
            obstacles=self.world.obstacles,
            rgb=self.frame.rgb,
            hand=self.hand,
            camera_available=self.camera_ok,
            message=self.message,
        )
        self.renderer.draw_game(view)

    def _draw_results(self) -> None:
        if self.world is None:
            return
        reason = "The storm caught you." if self.world.reason == "caught" else "No lives left."
        lines = [
            reason,
            f"Score: {self.world.score}",
            f"Time: {format_time(self.world.time_s)}",
            f"Distance: {self.world.distance:.1f}",
            f"Hits: {self.world.hits}",
        ]
        self.renderer.draw_panel("RESULTS", lines, footer="Enter returns to the menu.")

    def _draw_device(self) -> None:
        state = self.source.latest()
        attention = "-" if state.attention is None else f"{state.attention:.0f}"
        poor = "-" if state.poor_signal is None else str(state.poor_signal)
        lines = [
            f"EEG: {eeg_status(state, POOR_SIGNAL_LIMIT)}",
            f"Connected: {'yes' if state.connected else 'no'}",
            f"Attention: {attention}",
            f"Poor signal: {poor}",
            f"Camera: {'ok' if self.camera_ok else 'unavailable'}",
            f"Hand: {'seen' if self.hand else 'not seen'}",
        ]
        self.renderer.draw_panel("DEVICE CHECK", lines, footer="Enter returns to the menu.")

    def _draw(self) -> None:
        if self.screen_state == "MENU":
            self._draw_menu()
        elif self.screen_state in ("CALIBRATE_HAND", "CALIBRATE_EEG"):
            self._draw_calibration()
        elif self.screen_state == "PLAY":
            self._draw_play()
        elif self.screen_state == "RESULTS":
            self._draw_results()
        elif self.screen_state == "DEVICE":
            self._draw_device()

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
