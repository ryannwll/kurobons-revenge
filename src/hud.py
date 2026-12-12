"""Top Heads-Up Display (HUD) renderer for Kurobon's Revenge.

Renders the status bar pinned above the game grid, showing the active stage
identifier and current upgrade levels for bomb capacity, blast radius, and speed.
"""

import pygame

from src.settings import (
    HUD_ACCENT_COLOR,
    HUD_BG_COLOR,
    HUD_HEIGHT,
    HUD_TEXT_COLOR,
    WIDTH,
)

# Visual constants for the top HUD bar
HUD_FONT_FAMILY = "consolas"
HUD_FONT_SIZE = 15
HUD_BORDER_THICKNESS = 2
MAX_STAT_DISPLAY = 9


class HUD:
    """Renders the top status bar with stage progress and player stat counters."""

    def __init__(self) -> None:
        """Initialize the monospace HUD font and static background bar geometry."""
        self.font = pygame.font.SysFont(HUD_FONT_FAMILY, HUD_FONT_SIZE, bold=True)
        self.bar_rect = pygame.Rect(0, 0, WIDTH, HUD_HEIGHT)

    def _format_status_text(self, level, player) -> str:
        """Build the formatted status string from current level and player stats."""
        return (
            f"STAGE {level.stage_id}  |  "
            f"BOMB: {player.max_bombs}/{MAX_STAT_DISPLAY}  |  "
            f"FIRE: {player.fire_range}/{MAX_STAT_DISPLAY}  |  "
            f"SPD: {player.speed_level}/{MAX_STAT_DISPLAY}"
        )

    def draw(self, surface: pygame.Surface, level, player) -> None:
        """Draw the HUD background bar, accent divider, and centered status text.

        Args:
            surface: Target display surface where the HUD is blitted at (0, 0).
            level: Active Level instance providing the current ``stage_id``.
            player: Active Player instance providing current upgrade counters.
        """
        pygame.draw.rect(surface, HUD_BG_COLOR, self.bar_rect)
        pygame.draw.line(
            surface,
            HUD_ACCENT_COLOR,
            (0, HUD_HEIGHT - HUD_BORDER_THICKNESS),
            (WIDTH, HUD_HEIGHT - HUD_BORDER_THICKNESS),
            HUD_BORDER_THICKNESS,
        )

        hud_text = self._format_status_text(level, player)
        text_surface = self.font.render(hud_text, True, HUD_TEXT_COLOR)
        text_rect = text_surface.get_rect(center=(WIDTH // 2, HUD_HEIGHT // 2))
        surface.blit(text_surface, text_rect)