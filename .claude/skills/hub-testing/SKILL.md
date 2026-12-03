---
name: hub-testing
description: "Trigger: run tests, pytest, test-first, add a regression test, pure module coverage. Run and extend the hub's pytest suite for pure modules and game discovery."
metadata:
  author: "hand-games-hub"
  version: "1.0"
---

# Hub testing

Use when running the suite or adding a regression test.

## Commands

- Windows: `.venv\Scripts\python -m pytest -q`
- Linux: `.venv/bin/python -m pytest -q`

`pytest.ini` sets `pythonpath = .` and `testpaths = tests`.

## Rule

Keep logic in pure modules — `handkit/env.py`, `handkit/gestures.py`, `hub_app/config.py`, `hub_app/launcher.py`, `hub_app/selection.py` — so tests need no camera, display, pygame, OpenCV or MediaPipe. When a rule is added or changed, write one failing test first, then implement it; keep previously existing behavior pinned with a test for each touched command or option.

## Test map

| File | Pins |
| --- | --- |
| `tests/test_env.py` | Env names, defaults, overrides, blank/invalid values, `child_env` prepending and non-mutation. |
| `tests/test_config.py` | Manifest validation rules, error prefixes, discovery, `_`/`.` skips, sorting by `(order, id)`. |
| `tests/test_repo_games.py` | Real games discovered as `space-invaders`, `flappy`; template copy discovered. |
| `tests/test_launcher.py` | Command, python override, failure summary, env forwarding, exit codes. |
| `tests/test_gestures.py` | Pinch ratio, hysteresis, hold-to-confirm; imports from `handkit.gestures`. |
| `tests/test_selection.py` | X-to-index mapping and selection hysteresis. |
| `tests/test_axis.py`, `tests/test_tracker_thread.py` | Steering axis rules; camera thread lifecycle with a fake tracker. |
| `tests/test_thinkgear.py`, `tests/test_eeg_signal.py`, `tests/test_eeg_source.py` | ThinkGear parsing, calibration/filter, simulated and serial sources (fake opener, no device). |
| `tests/test_escape_drive_logic.py` | Escape Drive speed bands, brake hold, spawning, collisions, chaser. |

## Scope

Load `add-game` or `port-game` for the change itself; add tests here only for shared logic that changed.
