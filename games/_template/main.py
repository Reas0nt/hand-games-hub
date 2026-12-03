"""Minimal hand-controlled game template for the hub.

Copy this folder to games/<new-id> and set game.json's id to that name.
"""

import sys
from pathlib import Path

# Bootstrap so the template also runs directly from its own folder.
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

import pygame

import handkit.env
from handkit.gestures import INDEX_TIP, PinchDetector, pinch_ratio
from handkit.tracker import HandTracker

WIDTH, HEIGHT = 800, 600
FPS = 60
BLACK = (15, 18, 24)
GREEN = (80, 220, 120)
PURPLE = (200, 120, 255)
WHITE = (255, 255, 255)


def main() -> int:
    pygame.init()
    if handkit.env.windowed():
        screen = pygame.display.set_mode((WIDTH, HEIGHT))
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.display.set_caption("Hand Game Template")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 28)
    width, height = screen.get_size()

    tracker = HandTracker(handkit.env.model_path(), handkit.env.camera_index())
    pinch = PinchDetector()
    try:
        if not tracker.open():
            # A non-zero exit makes the hub show this line as an error banner.
            print("Could not open the camera or the hand model.", file=sys.stderr)
            return 1

        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (
                    event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                ):
                    running = False

            frame = tracker.read()
            pinched = False
            position = None
            if frame.landmarks:
                pinched = pinch.update(pinch_ratio(frame.landmarks))
                # Landmarks are normalized to [0, 1].
                tip = frame.landmarks[INDEX_TIP]
                position = (int(tip[0] * width), int(tip[1] * height))
            else:
                # Reset hysteresis when no hand is visible.
                pinch.update(None)

            screen.fill(BLACK)
            if position is not None:
                color = PURPLE if pinched else GREEN
                pygame.draw.circle(screen, color, position, 24)
            label = font.render("Move your hand; pinch to change color. Esc to exit.", True, WHITE)
            screen.blit(label, (20, 20))
            pygame.display.flip()
            clock.tick(FPS)
    finally:
        tracker.close()
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
