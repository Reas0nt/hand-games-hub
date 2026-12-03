import shutil
from pathlib import Path

import pytest

from hub_app.config import discover_games

REPO_ROOT = Path(__file__).resolve().parent.parent
GAMES_DIR = REPO_ROOT / "games"
TEMPLATE_DIR = GAMES_DIR / "_template"


def test_repository_games_are_discovered_by_folder():
    games = discover_games(GAMES_DIR, REPO_ROOT)

    assert [game.id for game in games] == ["space-invaders", "flappy", "escape-drive"]


@pytest.mark.skipif(not TEMPLATE_DIR.is_dir(), reason="template not present")
def test_template_can_be_copied_into_a_new_game(tmp_path):
    games_dir = tmp_path / "games"
    games_dir.mkdir()
    shutil.copytree(TEMPLATE_DIR, games_dir / "my-game")

    games = discover_games(games_dir, tmp_path)

    assert [game.id for game in games] == ["my-game"]
    assert games[0].entry == "main.py"
