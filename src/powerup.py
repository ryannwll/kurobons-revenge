import random
import pygame
from src.settings import TILE_SIZE, POWERUP_COLORS, POWERUP_BORDER_COLOR


class PowerUp:
    TYPES = ("bomb", "fire", "speed")

    def __init__(self, col, row, kind=None):
        self.col = col
        self.row = row
        self.kind = kind or random.choice(self.TYPES)

        padding = 8
        self.rect = pygame.Rect(
            col * TILE_SIZE + padding,
            row * TILE_SIZE + padding,
            TILE_SIZE - padding * 2,
            TILE_SIZE - padding * 2,
        )

    def apply(self, player):
        if self.kind == "bomb":
            player.max_bombs = min(9, player.max_bombs + 1)
        elif self.kind == "fire":
            player.fire_range = min(9, player.fire_range + 1)
        elif self.kind == "speed":
            player.speed_level = min(9, player.speed_level + 1)

    def draw(self, surface):
        color = POWERUP_COLORS[self.kind]
        pygame.draw.rect(surface, color, self.rect, border_radius=6)
        pygame.draw.rect(surface, POWERUP_BORDER_COLOR, self.rect, 2, border_radius=6)