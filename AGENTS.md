# AGENTS.md

## Purpose

A webcam hub that selects hand-controlled games and runs each one as a child process. Games are drop-in folders under `games/`, registered by their own `game.json`.

## Folder map

| Path | Role |
| --- | --- |
| `hub.py` | Process entry point; calls `hub_app.app.main()`. |
| `hub_app/app.py` | Pygame hub loop, selection, launch and camera recovery. |
| `hub_app/ui.py` | Pygame drawing; not pure. |
| `hub_app/config.py` | Pure manifest validation and game discovery. |
| `hub_app/launcher.py` | Pure child-process runner and failure summary. |
| `hub_app/selection.py` | Pure x-to-index mapping with hysteresis. |
| `handkit/env.py` | Pure env helpers shared by the hub and games. |
| `handkit/gestures.py` | Pure landmark math, pinch detection and hold-to-confirm. |
| `handkit/tracker.py` | Shared camera capture and MediaPipe Tasks detection; not pure. |
| `games/<id>/game.json` | Per-game manifest; `id` must equal the folder name. |
| `games/_template/` | Copyable game template, skipped by discovery. |
| `models/hand_landmarker.task` | Single shared hand model copy. |
| `tests/` | Pytest suite. |
| `.claude/skills/` | Project skills listed below. |
| `run.bat`, `run.sh`, `requirements.txt`, `pytest.ini` | Launchers, pinned dependencies, test config. |

## Architecture rules

- Pure modules: `handkit/env.py`, `handkit/gestures.py`, `hub_app/config.py`, `hub_app/launcher.py`, `hub_app/selection.py`. Pure means stdlib only: no pygame, numpy, OpenCV or MediaPipe imports, and all inputs (paths, env mappings, parsed data) are explicit arguments so tests need no camera or display. Keep testable logic in these modules.
- `handkit/` is the only place for camera and MediaPipe code shared by games. A standalone vendored game may keep its own detector, but must read the model path from `HANDKIT_MODEL_PATH` (default `models/hand_landmarker.task`) and the camera index from `HUB_CAMERA_INDEX` (default 0).
- The camera is exclusive: the hub closes its `HandTracker` before launching a game and reopens it after the game exits. Never keep two trackers open in the hub process.
- Games run as child processes through `hub_app.launcher.run_game`, with `cwd` set to the game folder and the env built by `handkit.env.child_env`. That env prepends the repo root to `PYTHONPATH` and passes `HANDKIT_MODEL_PATH` and `HUB_CAMERA_INDEX` to the child.
- Discovery reads every `games/<id>/game.json`, skips folders starting with `_` or `.`, skips folders without a manifest, validates manifests, and sorts by `(order, id)`. `entry` and `thumbnail` resolve against the game folder; `python` resolves against the hub root. A missing thumbnail file becomes `None`.
- Exit code `0` means normal termination. A non-zero exit makes the hub show the last non-empty stderr line in an error banner.

## Commands

Create the environment:

- Windows: `py -3.12 -m venv .venv` then `.venv\Scripts\python -m pip install -r requirements.txt`
- Linux: `python3.12 -m venv .venv` then `.venv/bin/python -m pip install -r requirements.txt`

Run the hub:

- Windows: `run.bat` or `.venv\Scripts\python hub.py`
- Linux: `./run.sh` or `.venv/bin/python hub.py`

Run the tests:

- Windows: `.venv\Scripts\python -m pytest -q`
- Linux: `.venv/bin/python -m pytest -q`

`pytest.ini` sets `pythonpath = .` and `testpaths = tests`.

## Skills

- [`add-game`](.claude/skills/add-game/SKILL.md): create a game from `games/_template/` and make it discoverable.
- [`port-game`](.claude/skills/port-game/SKILL.md): vendor an external game and migrate its MediaPipe setup.
- [`handkit`](.claude/skills/handkit/SKILL.md): API and invariants of the shared kit.
- [`hub-testing`](.claude/skills/hub-testing/SKILL.md): run the suite and add regression tests.

## Conventions

- Use Conventional Commits. Never add AI attribution or `Co-Authored-By` lines to commits.
- Write code, comments, tests and `AGENTS.md` in English. `README.md` is in Spanish, neutral and professional.
- For pure modules, write a failing test first, then implement the change, then refactor with the suite green.
- Vendored games keep their original code style; change only what the hub integration requires.
