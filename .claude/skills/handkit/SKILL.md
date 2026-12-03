---
name: handkit
description: "Trigger: handkit API, hand tracker, landmark indices, pinch detection, env contract, child_env. Use the shared hand-tracking kit from the hub or a game."
metadata:
  author: "hand-games-hub"
  version: "1.0"
---

# handkit

Use when writing or changing code that reads the camera, detects hands, or shares hub configuration with a game.

## Modules

| Module | Contents |
| --- | --- |
| `handkit/env.py` | Pure env helpers: `model_path`, `camera_index`, `windowed`, `child_env`. |
| `handkit/gestures.py` | Pure landmark math: `Landmark = tuple[float, float]`, indices `WRIST=0`, `THUMB_TIP=4`, `INDEX_TIP=8`, `MIDDLE_MCP=9`, plus `pinch_ratio`, `PinchDetector`, `HoldConfirm`. |
| `handkit/tracker.py` | `HandTracker` and `HandFrame`: webcam capture and MediaPipe Tasks detection. |
| `handkit/axis.py` | Pure `SteeringAxis`: hand x -> smoothed value in [-1, 1] with calibrated center and dead zone; `update(None)` decays to 0. |
| `handkit/worker.py` | `TrackerThread(tracker)`: `start() -> bool`, `latest() -> HandFrame`, idempotent `stop()`. Use it in games so camera reads never block the frame loop. |

`handkit/__init__.py` is a docstring-only package marker. Shared pure logic also lives in `hub_app/config.py`, `hub_app/launcher.py` and `hub_app/selection.py`; see `AGENTS.md`.

## Invariants

- Pure modules import only the standard library: no pygame, numpy, OpenCV or MediaPipe.
- Landmarks are normalized `(x, y)` tuples indexed as in the 21-point MediaPipe hand model; the frame is mirrored before detection.
- `HandTracker.open()` returns `False` on camera or model failure and `read()` returns `HandFrame(None, None)`; neither raises. Call `close()` in `finally`.
- `_next_timestamp_ms()` yields strictly increasing values: `max(last + 1, monotonic_ms)`.
- Env contract: `HANDKIT_MODEL_PATH` overrides the model only when non-blank (default `models/hand_landmarker.task`); `HUB_CAMERA_INDEX` is an int or `0`; `HUB_WINDOWED=1` selects a windowed hub. `child_env()` copies the base mapping, prepends the repo root to `PYTHONPATH`, and sets the model and camera variables without mutating the input.

## Runtime

Hub launch rules (camera exclusivity, child `cwd`, exit codes) live in `add-game`. Tests for these modules live in `hub-testing`.
