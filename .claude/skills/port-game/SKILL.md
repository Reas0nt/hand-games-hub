---
name: port-game
description: "Trigger: port a game, vendor an external game, migrate mp.solutions, bring in a hand-controlled game. Move an external hand game into games/<id> with the shared MediaPipe Tasks setup."
metadata:
  author: "hand-games-hub"
  version: "1.0"
---

# Port an external game

Use this when adding a game written outside this repository. For a game started from the template, use `add-game`.

## Steps

1. Copy only the source and data files the game needs into `games/<id>/`. Keep referenced assets in their original relative layout, or rewrite the paths relative to the game folder.
2. Add `game.json` with `id` equal to the folder name and `entry` pointing at the startup script. Follow the manifest and runtime rules in `add-game`.
3. Replace legacy `mp.solutions` / `mp.solutions.hands` code with the MediaPipe Tasks API. The repo pins `mediapipe==1.2.3`: create a `HandLandmarker` with `RunningMode.VIDEO`, `num_hands=1`, and strictly increasing timestamps.
4. Read the model path from `HANDKIT_MODEL_PATH`, falling back to `models/hand_landmarker.task`, and the camera index from `HUB_CAMERA_INDEX`, falling back to `0` (including invalid values). Use stdlib `os.environ` when the game must run standalone; use `handkit.env` when it already imports `handkit` (see `handkit`).
5. Keep the single shared model copy. Do not add another `hand_landmarker.task` inside the game folder; keep any download fallback writing to `models/hand_landmarker.task`.
6. Preserve the original gameplay and code style of the vendored game. Make normal termination exit with code `0`; reserve non-zero exits for real startup failures.
7. Add a credits row to `README.md` with the original repository.
8. Run the suite as described in `hub-testing` and start the game from the hub.
