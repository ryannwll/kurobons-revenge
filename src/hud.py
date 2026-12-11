import pygame
from src.settings import (
    WIDTH,
    HUD_HEIGHT,
    HUD_BG_COLOR,
    HUD_TEXT_COLOR,
    HUD_ACCENT_COLOR,
)


class HUD:
    def __init__(self):
        self.font = pygame.font.SysFont("consolas", 15, bold=True)

    def draw(self, surface, level, player):
        bar_rect = pygame.Rect(0, 0, WIDTH, HUD_HEIGHT)
        pygame.draw.rect(surface, HUD_BG_COLOR, bar_rect)
        pygame.draw.line(
            surface,
            HUD_ACCENT_COLOR,
            (0, HUD_HEIGHT - 2),
            (WIDTH, HUD_HEIGHT - 2),
            2,
        )

        hud_text = (
            f"STAGE {level.stage_id}  |  "
            f"BOMB: {player.max_bombs}/9  |  "
            f"FIRE: {player.fire_range}/9  |  "
            f"SPD: {player.speed_level}/9"
        )
        text_surface = self.font.render(hud_text, True, HUD_TEXT_COLOR)
        text_rect = text_surface.get_rect(center=(WIDTH // 2, HUD_HEIGHT // 2))
        surface.blit(text_surface, text_rect)