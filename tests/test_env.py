import os
from pathlib import Path

from handkit.env import (
    CAMERA_ENV,
    DEFAULT_MODEL_PATH,
    MODEL_ENV,
    REPO_ROOT,
    WINDOWED_ENV,
    camera_index,
    child_env,
    model_path,
    windowed,
)


def test_env_var_names_match_the_contract():
    assert MODEL_ENV == "HANDKIT_MODEL_PATH"
    assert CAMERA_ENV == "HUB_CAMERA_INDEX"
    assert WINDOWED_ENV == "HUB_WINDOWED"


def test_repo_root_is_the_package_parent_and_default_model_lives_under_it():
    assert REPO_ROOT == Path(__file__).resolve().parent.parent
    assert DEFAULT_MODEL_PATH == REPO_ROOT / "models" / "hand_landmarker.task"


def test_model_path_defaults_to_the_repo_model():
    assert model_path({}) == DEFAULT_MODEL_PATH
    assert model_path() == DEFAULT_MODEL_PATH


def test_model_path_uses_non_blank_override():
    assert model_path({MODEL_ENV: "custom/model.task"}) == Path("custom/model.task")


def test_model_path_ignores_blank_override():
    assert model_path({MODEL_ENV: ""}) == DEFAULT_MODEL_PATH
    assert model_path({MODEL_ENV: "   "}) == DEFAULT_MODEL_PATH


def test_camera_index_defaults_to_zero():
    assert camera_index({}) == 0
    assert camera_index() == 0


def test_camera_index_parses_an_integer():
    assert camera_index({CAMERA_ENV: "2"}) == 2
    assert camera_index({CAMERA_ENV: "-1"}) == -1


def test_camera_index_falls_back_to_zero_on_blank_or_invalid_values():
    assert camera_index({CAMERA_ENV: ""}) == 0
    assert camera_index({CAMERA_ENV: "   "}) == 0
    assert camera_index({CAMERA_ENV: "abc"}) == 0
    assert camera_index({CAMERA_ENV: "1.5"}) == 0


def test_windowed_is_true_only_for_one():
    assert windowed({WINDOWED_ENV: "1"}) is True
    assert windowed({WINDOWED_ENV: "true"}) is False
    assert windowed({WINDOWED_ENV: "0"}) is False
    assert windowed({}) is False
    assert windowed() is False


def test_child_env_builds_pythonpath_model_and_camera():
    base = {"PATH": "/bin", "PYTHONPATH": "existing"}
    hub_root = Path("/repo")

    result = child_env(base, hub_root, Path("/repo/models/hand.task"), 2)

    assert result["PATH"] == "/bin"
    assert result["PYTHONPATH"] == str(hub_root) + os.pathsep + "existing"
    assert result[MODEL_ENV] == str(Path("/repo/models/hand.task"))
    assert result[CAMERA_ENV] == "2"


def test_child_env_sets_pythonpath_when_missing_or_empty():
    hub_root = Path("/repo")

    assert child_env({}, hub_root, Path("m"), 0)["PYTHONPATH"] == str(hub_root)
    assert child_env({"PYTHONPATH": ""}, hub_root, Path("m"), 0)["PYTHONPATH"] == str(hub_root)


def test_child_env_does_not_mutate_base():
    base = {"PYTHONPATH": "existing"}

    child_env(base, Path("/repo"), Path("m"), 1)

    assert base == {"PYTHONPATH": "existing"}
