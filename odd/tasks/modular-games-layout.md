# Feature: modular games layout

Objective: make adding games a "drop a folder" operation: shared `handkit/` package, per-game `game.json` auto-discovery, a copyable template, dead-code cleanup, modular project skills, README.md and AGENTS.md.
Branch: `feat/modular-games-layout` · Delivery: `ask-on-risk` · Test runner: `.venv\Scripts\python -m pytest -q` (pytest 9.2.0, `pytest.ini` sets `pythonpath = .`).
Writers: opencode CLI (`opencode run -m opencode/big-pickle --auto`), parent designs, owns git, reviews and runs checks.

## Specs

S1. Shared kit `handkit/` at repo root (parent moves files with `git mv` before writers start):
- `handkit/gestures.py` = former `hub_app/gestures.py`, unchanged content.
- `handkit/tracker.py` = former `hub_app/tracker.py`; its import becomes `from handkit.gestures import Landmark`.
- `handkit/__init__.py`: one-line docstring "Shared hand-tracking kit for the hub and its games."
- NEW `handkit/env.py`, pure (stdlib only, no pygame/cv2/mediapipe), exact public API:
  - `MODEL_ENV = "HANDKIT_MODEL_PATH"`, `CAMERA_ENV = "HUB_CAMERA_INDEX"`, `WINDOWED_ENV = "HUB_WINDOWED"`
  - `REPO_ROOT = Path(__file__).resolve().parent.parent`
  - `DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "hand_landmarker.task"`
  - `model_path(environ: Mapping[str, str] | None = None) -> Path` — value of `MODEL_ENV` when set and non-blank, else `DEFAULT_MODEL_PATH`. `environ=None` means `os.environ`.
  - `camera_index(environ=None) -> int` — `int(value)` of `CAMERA_ENV`; missing, blank or invalid -> `0`.
  - `windowed(environ=None) -> bool` — `True` only when `WINDOWED_ENV` equals `"1"`.
  - `child_env(base: Mapping[str, str], hub_root: Path, model: Path, camera: int) -> dict[str, str]` — returns a NEW dict (never mutates `base`): copy of `base`, `PYTHONPATH` = `str(hub_root)` prepended with `os.pathsep` to any existing non-empty `PYTHONPATH` (or just `str(hub_root)`), `MODEL_ENV = str(model)`, `CAMERA_ENV = str(camera)`.
- `hub_app/app.py` imports gestures/tracker from `handkit`, replaces its `camera_index_from_env()` with `handkit.env.camera_index()`, its `HUB_WINDOWED` check with `handkit.env.windowed()`, and `model_path` with `handkit.env.model_path()`.

S2. Per-game manifest + discovery (replaces root `games.json`, which is deleted):
- Each game folder `games/<folder>/` holds `game.json`:
  `{"id": "<folder>", "title": "...", "description": "...", "entry": "main.py", "thumbnail": "thumb.png" | null, "python": null, "order": 100}`
- `hub_app/config.py` (stays pure) exposes:
  - `MANIFEST_NAME = "game.json"`, `DEFAULT_ORDER = 100`
  - `GameEntry` gains a last field `order: int = 100` (keep existing fields and order).
  - `parse_manifest(data: Any, game_dir: Path, hub_root: Path) -> GameEntry` — validation rules: `data` must be an object; `id`, `title`, `entry` non-empty strings; `id` MUST equal `game_dir.name`; `description`, `thumbnail`, `python` string or null; `entry` must exist as a file in `game_dir`; `thumbnail` resolved against `game_dir`, missing file -> `None`; `python` resolved against `hub_root`; `order` optional int (reject `bool` and non-int). Every `ConfigError` message starts with `"<folder>/game.json: "`.
  - `load_manifest(path: Path, hub_root: Path) -> GameEntry` — read + `json.loads`; `OSError`/`JSONDecodeError` -> `ConfigError` with the same prefix.
  - `discover_games(games_dir: Path, hub_root: Path) -> list[GameEntry]` — scan direct subfolders of `games_dir`; skip names starting with `_` or `.`; skip folders without `game.json`; any invalid manifest raises `ConfigError`; missing `games_dir` or zero games -> `ConfigError`; result sorted by `(order, id)`.
  - `parse_games` and `load_games` are removed.
- `hub_app/app.py` calls `discover_games(hub_root / "games", hub_root)`.
- Manifests: `games/space-invaders/game.json` (title "Space Invaders", description "Move your hand to steer the ship. Pinch to shoot.", entry "SpaceInvadersHandControl.py", thumbnail "Recursos/SpaceShip.png", order 10) and `games/flappy/game.json` (title "Flappy Hand", description "Raise and lower your hand to fly.", entry "flappy_cam.py", thumbnail null, order 20).

S3. Launcher passes the kit contract to games:
- `hub_app/launcher.py`: `run_game(game, default_python, env: Mapping[str, str] | None = None)` forwards `env` to `subprocess.run` (None keeps inheriting). Stays pure.
- `hub_app/app.py` `launch_game` builds `child_env(os.environ, hub_root, model_path, camera_index)` and passes it.

S4. Minimal migration of existing games (no gameplay changes):
- `games/space-invaders/SpaceInvadersHandControl.py`: model path = `HANDKIT_MODEL_PATH` env, else `<repo>/models/hand_landmarker.task` computed from `__file__`; `cv2.VideoCapture(0)` uses `HUB_CAMERA_INDEX` (default 0, invalid -> 0). Stdlib only, no `handkit` import (must run standalone too).
- `games/flappy/flappy_cam.py`: same model path rule (keep the download fallback, writing to that shared path and creating its folder); `CAMERA_INDEX` from `HUB_CAMERA_INDEX` (default 0, invalid -> 0); keep the existing fallback-to-0 branch.

S5. Cleanup (parent, `git rm`): `games/space-invaders/Game.py`, `games/space-invaders/MiniGameEngine/`, `games/space-invaders/Recursos/Untitled-1.py`, `games/space-invaders/Recursos/Fondo.png`, `games/space-invaders/Recursos/Explosion-*.png`, `games/space-invaders/hand_landmarker.task`, `games/flappy/hand_landmarker.task`, `games/flappy/haarcascade_frontalface_default.xml`, root `games.json`. Single model copy stays at `models/hand_landmarker.task`.

S6. Template `games/_template/` (skipped by discovery because of `_`):
- `game.json` with `"id": "my-game"` and the S2 fields, `entry: "main.py"`, `thumbnail: null`, `order: 100`.
- `main.py`: minimal runnable pygame-ce game that uses `handkit` (bootstrap `sys.path.insert(0, <repo root from __file__>)` so it also runs standalone): fullscreen unless `handkit.env.windowed()`; `HandTracker(handkit.env.model_path(), handkit.env.camera_index())`; draws a circle at the index fingertip (landmark 8), changes color while `PinchDetector` reports a pinch; Esc or window close exits with code 0; `tracker.close()` and `pygame.quit()` in `finally`.
- `README.md` (English, short): copy steps — copy folder to `games/<new-id>`, set `id` to the folder name, edit `title/description/entry/thumbnail/order`, run tests.

S7. Tests (test-first where a rule exists):
- `tests/test_env.py`: every rule of S1 `env.py` (defaults, overrides, blank/invalid values, `child_env` prepend with/without existing `PYTHONPATH`, base not mutated).
- `tests/test_config.py` rewritten for S2: valid manifest, each validation rule, skip `_`/`.` folders, skip folders without manifest, invalid JSON, missing games dir, zero games, sort by `(order, id)`, error prefix.
- `tests/test_repo_games.py`: discovering the real `games/` returns ids `["space-invaders", "flappy"]`; copying `games/_template` to a tmp `games/my-game` is discovered as valid.
- `tests/test_launcher.py`: `run_game` forwards `env` to the child (child prints an env var), plus existing tests still pass.
- `tests/test_gestures.py` imports from `handkit.gestures`.

S8. Modular project skills in `.claude/skills/<name>/SKILL.md` (frontmatter `name`, `description` with trigger), English, concise, each self-contained:
- `add-game`: add a new game from `games/_template` (manifest rules, handkit usage, camera exclusivity, exit code 0, thumbnail, tests).
- `port-game`: vendor an external hand-controlled game (copy into `games/<id>`, migrate legacy `mp.solutions` to MediaPipe Tasks `mediapipe==1.2.3`, read model/camera from env per S4, relative data files, credit row in README).
- `handkit`: API and invariants of `handkit/` (tracker never raises, monotonic timestamps, 21-landmark indices, pure modules, env contract).
- `hub-testing`: how to run tests, pure-module rule, what each test file pins, test-first.
- `.atl/skill-registry.md` gains a "Project skills" table with those four paths.

S9. Docs:
- `README.md` (keep Spanish, neutral/professional): new folder layout tree, "Agregar un juego" via template + `game.json`, env vars incl. `HANDKIT_MODEL_PATH`, tests, credits kept.
- NEW `AGENTS.md` (English): project map, architecture rules (pure modules, handkit contract, camera exclusivity, games run as child processes with cwd = game folder), commands, skills index, conventions (Conventional Commits, no AI attribution).

## Tasks

| ID | Specs | Route | Status | Commit |
|----|-------|-------|--------|--------|
| T0 | S1 (moves), S5 | inline (parent git) | done | 5089988 (moves), 91851e6 (cleanup) |
| T1 | S1, S2, S3, S7 | delegated: opencode big-pickle (writer reason: user request) | done | 5089988 |
| T2 | S4, S6 | delegated: opencode big-pickle, parallel to T1, disjoint surface | done | 16bf18a (S4), f33d461 (S6) |
| T3 | S8, S9 | delegated: opencode big-pickle, after T1+T2 | done | see last commit on branch |

## Log

L1 (2026-12-03, user): "dale, rastreá HandTracker, y actualiza bien lo que es distribuicion de carpetas, para seguir añadiendo juegos, ya que tenemos pensando poner más. hace skills modulares, y modifica el readme.md y el agents.md de este proyecto para saber que tal, piensa con opus y delega escrirtura a modelos de opencode cli"
L2 (2026-12-03, user choice): "Kit + migrar + limpiar (Recomendado)" — shared handkit/, game.json per game with auto-discovery, template, minimal migration of both games (model path and camera index via hub env vars), delete dead code/assets and extra model copies.
L3 (2026-12-03, evidence): HandTracker used only by hub_app/app.py; games build their own detector; 3 copies of hand_landmarker.task; flappy CAMERA_INDEX=1 hardcoded, space-invaders camera 0 hardcoded; `haarcascade_frontalface_default.xml` not referenced by any code. AGENTS.md did not exist. No .venv existed; created with uv per README.
L4 (decision): flappy default camera becomes 0 (hub default) instead of 1; the hub always passes HUB_CAMERA_INDEX.
L5 (evidence): baseline 42 passed -> 73 passed after T1/T2 (`pytest -q --basetemp <scratch>`; default basetemp hits a Windows permission error on cleanup, unrelated). Child process started with `child_env` from games/flappy imports handkit and sees the model (True) and camera index. Games parse; not launched (need camera + fullscreen). Parent fix on template: camera failure exits 1 to stderr so the hub shows a banner.
L6 (process): first commit attempt mixed staged T0 deletions into the refactor commit; local unpushed commits were redone with `git reset --soft main` into 4 correct work units.
L7 (risk): RDD assess (base main, committed-only, untracked excluded) = medium, under_budget, review_due false (reason: games.json configuration change). Risk: item 6 for 16bf18a (game camera/model lines have no automated test) — mitigated by diff review + env smoke; manual run with a camera pending for the user.
L8 (T3 review): docs checked against code. Parent removed an invented `license: Apache-2.0` frontmatter line from the four skills (repo has no license). Writer merged the project skills into the main registry table with absolute paths instead of a separate `## Project skills` section; accepted (`.atl/` is local and untracked). Final suite: 73 passed.
L9 (2026-12-03, user, manual run): "todo bien, funciono bien la camara" — hub launched both games, each loaded the shared model via HANDKIT_MODEL_PATH, camera recovered after each game, exit 0. Risk item 6 from L7 closed by manual verification.
