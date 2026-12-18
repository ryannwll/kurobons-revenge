"""Renderizador da barra superior de informações (HUD) de Kurobon's Revenge."""

import pygame

from src.settings import (
    HUD_ACCENT_COLOR,
    HUD_BG_COLOR,
    HUD_HEIGHT,
    HUD_TEXT_COLOR,
    WIDTH,
)

HUD_FONT_FAMILY = "consolas"
HUD_FONT_SIZE = 14
HUD_BORDER_THICKNESS = 2
MAX_STAT_DISPLAY = 9


class HUD:
    """Desenha a barra superior com código da fase, vidas, coração, atributos e tempo."""

    def __init__(self) -> None:
        self.font = pygame.font.SysFont(HUD_FONT_FAMILY, HUD_FONT_SIZE, bold=True)
        self.bar_rect = pygame.Rect(0, 0, WIDTH, HUD_HEIGHT)

    def _format_status_text(self, level, player, time_left_sec: int | None = None) -> str:
        """Formata a linha de texto exibida na barra superior."""
        rules = getattr(player, "rules", None)
        stat_max = rules.stat_cap if rules is not None else MAX_STAT_DISPLAY
        heart_tag = " [♥]" if getattr(player, "has_heart", False) else ""
        skull_tag = " [SKULL]" if getattr(player, "skull_curse", None) else ""
        time_tag = f"  |  T:{time_left_sec:03d}" if time_left_sec is not None else ""
        return (
            f"{level.stage_code} | "
            f"LIFE:{player.lives}{heart_tag} | "
            f"B:{player.max_bombs}/{stat_max} "
            f"F:{player.effective_fire_range}/{stat_max} "
            f"S:{player.speed_level}/{stat_max}"
            f"{skull_tag}{time_tag}"
        )

    def draw(
        self,
        surface: pygame.Surface,
        level,
        player,
        time_left_sec: int | None = None,
    ) -> None:
        """Renderiza o fundo, a borda inferior e os dados atuais da partida no HUD."""
        pygame.draw.rect(surface, HUD_BG_COLOR, self.bar_rect)
        pygame.draw.line(
            surface,
            HUD_ACCENT_COLOR,
            (0, HUD_HEIGHT - HUD_BORDER_THICKNESS),
            (WIDTH, HUD_HEIGHT - HUD_BORDER_THICKNESS),
            HUD_BORDER_THICKNESS,
        )

        hud_text = self._format_status_text(level, player, time_left_sec)
        text_surface = self.font.render(hud_text, True, HUD_TEXT_COLOR)
        text_rect = text_surface.get_rect(center=(WIDTH // 2, HUD_HEIGHT // 2))
        surface.blit(text_surface, text_rect)