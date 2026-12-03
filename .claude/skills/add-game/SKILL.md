---
name: add-game
description: "Trigger: add a new game, drop-in game, game folder, game.json manifest. Add a hand-controlled game to games/ from the template and register it for hub auto-discovery."
metadata:
  author: "hand-games-hub"
  version: "1.0"
---

# Add a game

Use this when creating a new game in this repository from `games/_template/`. For an external game, use `port-game` instead.

## Steps

1. Copy `games/_template/` to `games/<id>/`. Use a lowercase, hyphenated folder name.
2. Edit `games/<id>/game.json`. `id` MUST equal the folder name; `title` and `entry` are non-empty strings; `entry` MUST name a file inside that folder.
3. Set `description`, `thumbnail`, `python` and `order`. A missing thumbnail file resolves to `None`; `python` resolves against the repo root; `order` is an integer (default `100`). Games are listed by `(order, id)`.
4. The hub scans direct subfolders of `games/`, ignores names starting with `_` or `.`, skips folders without `game.json`, and reads no root `games.json`. An invalid manifest is an error.
5. Use `handkit` for the tracker, landmarks and env values; load the `handkit` skill for its API. Keep data files relative to the game folder: the hub starts each game with that folder as `cwd`.
6. Exit with code `0` on normal termination. A non-zero exit makes the hub show the last non-empty stderr line in an error banner.

## Camera rule

The camera is exclusive. The hub closes its `HandTracker` before launching the child game and reopens it after the child exits. Never hold a second tracker open in the hub process.

## Checks

- Discovery finds the new id, as pinned in `tests/test_repo_games.py`.
- Start the game from the hub: the card appears, the game runs, and returning restores the hub (see `hub-testing` for the test runner).
