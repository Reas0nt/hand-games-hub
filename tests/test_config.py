import json
from pathlib import Path

import pytest

from hub_app.config import (
    DEFAULT_ORDER,
    MANIFEST_NAME,
    ConfigError,
    GameEntry,
    discover_games,
    load_manifest,
    parse_manifest,
)


def make_game_dir(root: Path, name: str = "alpha") -> Path:
    game_dir = root / "games" / name
    game_dir.mkdir(parents=True)
    (game_dir / "main.py").write_text("print('hi')\n", encoding="utf-8")
    return game_dir


def valid_manifest(name: str = "alpha", **overrides) -> dict:
    manifest = {
        "id": name,
        "title": "Alpha",
        "description": "Play alpha",
        "entry": "main.py",
        "thumbnail": None,
        "python": None,
        "order": 10,
    }
    manifest.update(overrides)
    return manifest


def write_game(root: Path, name: str = "alpha", **overrides) -> Path:
    game_dir = make_game_dir(root, name)
    data = valid_manifest(name, **overrides)
    (game_dir / MANIFEST_NAME).write_text(json.dumps(data), encoding="utf-8")
    return game_dir


def error_prefix(name: str = "alpha") -> str:
    return f"{name}/{MANIFEST_NAME}: "


def test_constants_match_the_contract():
    assert MANIFEST_NAME == "game.json"
    assert DEFAULT_ORDER == 100


def test_valid_manifest_builds_a_game_entry(tmp_path):
    game_dir = make_game_dir(tmp_path)
    (game_dir / "thumb.png").write_bytes(b"png")

    game = parse_manifest(
        valid_manifest(thumbnail="thumb.png", python="tools/python.exe", order=5),
        game_dir,
        tmp_path,
    )

    assert isinstance(game, GameEntry)
    assert game.id == "alpha"
    assert game.title == "Alpha"
    assert game.description == "Play alpha"
    assert game.dir == game_dir.resolve()
    assert game.entry == "main.py"
    assert game.thumbnail == game.dir / "thumb.png"
    assert game.python == tmp_path / "tools" / "python.exe"
    assert game.order == 5


def test_order_defaults_to_default_order(tmp_path):
    game_dir = make_game_dir(tmp_path)
    data = valid_manifest()
    del data["order"]

    game = parse_manifest(data, game_dir, tmp_path)

    assert game.order == DEFAULT_ORDER


def test_manifest_must_be_an_object(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest([], game_dir, tmp_path)


def test_id_must_be_a_non_empty_string(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(id=""), game_dir, tmp_path)
    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(id=7), game_dir, tmp_path)


def test_id_must_equal_the_folder_name(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(id="beta"), game_dir, tmp_path)


def test_title_must_be_a_non_empty_string(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(title="   "), game_dir, tmp_path)


def test_description_may_be_null_and_defaults_to_empty_string(tmp_path):
    game_dir = make_game_dir(tmp_path)

    assert parse_manifest(valid_manifest(description=None), game_dir, tmp_path).description == ""


def test_description_must_be_a_string_or_null(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(description=3), game_dir, tmp_path)


def test_entry_must_be_a_non_empty_string(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(entry=""), game_dir, tmp_path)


def test_entry_must_exist_as_a_file(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(entry="missing.py"), game_dir, tmp_path)

    (game_dir / "folder.py").mkdir()
    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(entry="folder.py"), game_dir, tmp_path)


def test_thumbnail_is_resolved_against_the_game_dir(tmp_path):
    game_dir = make_game_dir(tmp_path)
    (game_dir / "thumb.png").write_bytes(b"png")

    game = parse_manifest(valid_manifest(thumbnail="thumb.png"), game_dir, tmp_path)

    assert game.thumbnail == game_dir / "thumb.png"


def test_missing_thumbnail_file_becomes_none(tmp_path):
    game_dir = make_game_dir(tmp_path)

    game = parse_manifest(valid_manifest(thumbnail="missing.png"), game_dir, tmp_path)

    assert game.thumbnail is None


def test_thumbnail_must_be_a_string_or_null(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(thumbnail=1), game_dir, tmp_path)


def test_python_is_resolved_against_the_hub_root(tmp_path):
    game_dir = make_game_dir(tmp_path)

    game = parse_manifest(valid_manifest(python=".venv/bin/python"), game_dir, tmp_path)

    assert game.python == tmp_path / ".venv" / "bin" / "python"
    assert parse_manifest(valid_manifest(python=None), game_dir, tmp_path).python is None


def test_python_must_be_a_string_or_null(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(python=[]), game_dir, tmp_path)


def test_order_rejects_bool_and_non_int(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(order=True), game_dir, tmp_path)
    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(order="10"), game_dir, tmp_path)
    with pytest.raises(ConfigError, match=r"alpha/game\.json: "):
        parse_manifest(valid_manifest(order=1.5), game_dir, tmp_path)


def test_validation_errors_use_the_folder_game_json_prefix(tmp_path):
    game_dir = make_game_dir(tmp_path)

    with pytest.raises(ConfigError) as excinfo:
        parse_manifest(valid_manifest(id="beta"), game_dir, tmp_path)

    assert str(excinfo.value).startswith(error_prefix())


def test_load_manifest_reads_and_validates_the_file(tmp_path):
    game_dir = write_game(tmp_path)

    game = load_manifest(game_dir / MANIFEST_NAME, tmp_path)

    assert game.id == "alpha"


def test_load_manifest_invalid_json_raises_with_prefix(tmp_path):
    game_dir = make_game_dir(tmp_path)
    (game_dir / MANIFEST_NAME).write_text("{not json", encoding="utf-8")

    with pytest.raises(ConfigError) as excinfo:
        load_manifest(game_dir / MANIFEST_NAME, tmp_path)

    assert str(excinfo.value).startswith(error_prefix())


def test_load_manifest_missing_file_raises_with_prefix(tmp_path):
    with pytest.raises(ConfigError) as excinfo:
        load_manifest(tmp_path / "ghost" / MANIFEST_NAME, tmp_path)

    assert str(excinfo.value).startswith(error_prefix("ghost"))


def test_discover_games_sorts_by_order_then_id(tmp_path):
    write_game(tmp_path, "beta", order=20)
    write_game(tmp_path, "zeta", order=5)
    write_game(tmp_path, "alpha", order=5)

    games = discover_games(tmp_path / "games", tmp_path)

    assert [game.id for game in games] == ["alpha", "zeta", "beta"]


def test_discover_games_skips_underscore_and_dot_folders(tmp_path):
    write_game(tmp_path, "alpha", order=10)
    write_game(tmp_path, "_template", order=1)
    write_game(tmp_path, ".hidden", order=1)

    games = discover_games(tmp_path / "games", tmp_path)

    assert [game.id for game in games] == ["alpha"]


def test_discover_games_skips_folders_without_manifest(tmp_path):
    write_game(tmp_path, "alpha")
    (tmp_path / "games" / "empty").mkdir()

    games = discover_games(tmp_path / "games", tmp_path)

    assert [game.id for game in games] == ["alpha"]


def test_discover_games_raises_on_an_invalid_manifest(tmp_path):
    write_game(tmp_path, "alpha")
    write_game(tmp_path, "bad", entry="missing.py")

    with pytest.raises(ConfigError, match=r"bad/game\.json: "):
        discover_games(tmp_path / "games", tmp_path)


def test_discover_games_missing_dir_raises(tmp_path):
    with pytest.raises(ConfigError):
        discover_games(tmp_path / "games", tmp_path)


def test_discover_games_zero_games_raises(tmp_path):
    (tmp_path / "games").mkdir()

    with pytest.raises(ConfigError):
        discover_games(tmp_path / "games", tmp_path)
