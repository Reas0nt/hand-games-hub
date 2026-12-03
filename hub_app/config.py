"""Load and validate per-game manifests (games/<folder>/game.json).

Pure module: no pygame, OpenCV or MediaPipe imports.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MANIFEST_NAME = "game.json"
DEFAULT_ORDER = 100


class ConfigError(Exception):
    """Raised when a game manifest is missing, malformed or points at missing files."""


@dataclass(frozen=True)
class GameEntry:
    id: str
    title: str
    description: str
    dir: Path
    entry: str
    thumbnail: Path | None
    python: Path | None
    order: int = DEFAULT_ORDER


def _prefix(game_dir: Path) -> str:
    return f"{game_dir.name}/{MANIFEST_NAME}: "


def _require_str(data: dict[str, Any], key: str, game_dir: Path) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{_prefix(game_dir)}'{key}' must be a non-empty string")
    return value


def _optional_str(data: dict[str, Any], key: str, game_dir: Path) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{_prefix(game_dir)}'{key}' must be a string or null")
    return value


def parse_manifest(data: Any, game_dir: Path, hub_root: Path) -> GameEntry:
    """Validate one parsed game.json object and build its GameEntry."""
    game_dir = Path(game_dir).resolve()
    if not isinstance(data, dict):
        raise ConfigError(f"{_prefix(game_dir)}manifest must be a JSON object")

    game_id = _require_str(data, "id", game_dir)
    if game_id != game_dir.name:
        raise ConfigError(
            f"{_prefix(game_dir)}'id' must equal the folder name '{game_dir.name}'"
        )

    title = _require_str(data, "title", game_dir)
    description = _optional_str(data, "description", game_dir) or ""
    entry_name = _require_str(data, "entry", game_dir)

    entry_file = game_dir / entry_name
    if not entry_file.is_file():
        raise ConfigError(f"{_prefix(game_dir)}entry file not found: {entry_file}")

    thumbnail_name = _optional_str(data, "thumbnail", game_dir)
    thumbnail: Path | None = None
    if thumbnail_name:
        candidate = game_dir / thumbnail_name
        if candidate.is_file():
            thumbnail = candidate

    python_name = _optional_str(data, "python", game_dir)
    python: Path | None = None
    if python_name:
        python = hub_root / python_name

    order = data.get("order", DEFAULT_ORDER)
    if isinstance(order, bool) or not isinstance(order, int):
        raise ConfigError(f"{_prefix(game_dir)}'order' must be an integer")

    return GameEntry(
        id=game_id,
        title=title,
        description=description,
        dir=game_dir,
        entry=entry_name,
        thumbnail=thumbnail,
        python=python,
        order=order,
    )


def load_manifest(path: Path, hub_root: Path) -> GameEntry:
    """Read, parse and validate one game.json file."""
    path = Path(path)
    prefix = f"{path.parent.name}/{MANIFEST_NAME}: "

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{prefix}cannot read {path}: {exc}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{prefix}invalid JSON in {path}: {exc}") from exc

    return parse_manifest(data, path.parent, hub_root)


def discover_games(games_dir: Path, hub_root: Path) -> list[GameEntry]:
    """Discover and validate every direct subfolder of games_dir that has a manifest."""
    games_dir = Path(games_dir)
    if not games_dir.is_dir():
        raise ConfigError(f"Games directory not found: {games_dir}")

    games: list[GameEntry] = []
    for child in games_dir.iterdir():
        if not child.is_dir():
            continue
        if child.name.startswith(("_", ".")):
            continue
        manifest = child / MANIFEST_NAME
        if not manifest.is_file():
            continue
        games.append(load_manifest(manifest, hub_root))

    if not games:
        raise ConfigError(f"No games found in {games_dir}")

    games.sort(key=lambda game: (game.order, game.id))
    return games
