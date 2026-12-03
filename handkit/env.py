"""Environment helpers shared by the hub and its games.

Pure module: stdlib only, no pygame, OpenCV or MediaPipe imports.
"""

import os
from pathlib import Path
from typing import Mapping

MODEL_ENV = "HANDKIT_MODEL_PATH"
CAMERA_ENV = "HUB_CAMERA_INDEX"
WINDOWED_ENV = "HUB_WINDOWED"

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "hand_landmarker.task"


def _environ(environ: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if environ is None else environ


def model_path(environ: Mapping[str, str] | None = None) -> Path:
    value = _environ(environ).get(MODEL_ENV)
    if value and value.strip():
        return Path(value)
    return DEFAULT_MODEL_PATH


def camera_index(environ: Mapping[str, str] | None = None) -> int:
    try:
        return int(_environ(environ).get(CAMERA_ENV, ""))
    except (TypeError, ValueError):
        return 0


def windowed(environ: Mapping[str, str] | None = None) -> bool:
    return _environ(environ).get(WINDOWED_ENV) == "1"


def child_env(
    base: Mapping[str, str],
    hub_root: Path,
    model: Path,
    camera: int,
) -> dict[str, str]:
    env = dict(base)
    hub_root_text = str(hub_root)
    existing_path = env.get("PYTHONPATH")
    if existing_path:
        env["PYTHONPATH"] = hub_root_text + os.pathsep + existing_path
    else:
        env["PYTHONPATH"] = hub_root_text
    env[MODEL_ENV] = str(model)
    env[CAMERA_ENV] = str(camera)
    return env
