# Game template

Copy this folder to `games/<new-id>` (for example `games/my-game`) and set the
manifest's `id` to that folder name.

1. Copy `games/_template/` to `games/<new-id>`.
2. In `game.json`, set `id` to the folder name and edit `title`,
   `description`, `entry`, `thumbnail` and `order`.
3. Implement `main.py` with `handkit` (see the example). The hub starts each
   game from its own folder, so keep data files relative to it.
4. Run the tests: `.venv\Scripts\python -m pytest -q`.

`thumbnail` is optional: point it at an image inside the game folder, or set it
to `null` when you do not have one.
