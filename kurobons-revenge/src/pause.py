"""Tela e animação de pause (Pause Lady) para Kurobon's Revenge."""

from __future__ import annotations

import os
import pygame

from src.settings import HEIGHT, WIDTH


class PauseOverlay:
    """Controla a descida da Pause Lady, a exibição de 'PAUSE' e a piscada periódica."""

    _BLINK_INTERVAL_FRAMES = 75   # ~1,25s a 60 FPS entre piscadas
    _BLINK_DURATION_FRAMES = 14   # ~0,23s com os olhos fechados
    _ENTER_SPEED_PX = 14.0        # velocidade de descida do topo até o centro

    # Posição EXATA dos olhos dentro do sprite "paused" (pixels originais, antes da escala).
    # Medida no pause.png: o recorte dos olhos (14x9) encaixa em x=20, y=14.
    _EYES_X = 20
    _EYES_Y = 14
    # Ajuste fino extra, se quiser mover a piscada (em pixels originais)
    _EYE_OFFSET_X = 0
    _EYE_OFFSET_Y = 0

    def __init__(self, scale: int = 2) -> None:
        self.scale = max(1, scale)
        self.paused = False
        self.state = "idle"  # "idle" | "entering" | "paused"
        self.anim_tick = 0
        self.blink_timer = 0
        self.current_y = 0.0
        self.target_y = float(HEIGHT // 2)

        self.sprite_entering: pygame.Surface | None = None
        self.sprite_paused: pygame.Surface | None = None
        self.sprite_eyes_closed: pygame.Surface | None = None
        self.eyes_pos_in_paused: tuple[int, int] = (0, 0)
        self._fallback_label: pygame.Surface | None = None

        self._load_assets()

    def _load_assets(self) -> None:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates = [
            os.path.join(here, "assets", "sprites", "pause.png"),
            os.path.join(here, "assets", "pause.png"),
            os.path.join(here, "pause.png"),
        ]
        path = next((p for p in candidates if os.path.isfile(p)), None)
        if not path:
            print("[PauseOverlay] AVISO: pause.png não encontrado em:", candidates)
            return

        sheet = pygame.image.load(path).convert_alpha()
        blocks = self._extract_horizontal_blocks(sheet)
        print(f"[PauseOverlay] Blocos recortados de pause.png: {len(blocks)}")

        # Ordem na sheet: 0 = descendo, 1 = parada com placa, 2 = olhos abertos, 3 = olhos fechados
        if len(blocks) >= 2:
            self.sprite_entering = self._scale_surface(blocks[0])
            self.sprite_paused = self._scale_surface(blocks[1])

        if len(blocks) >= 4:
            raw_paused = blocks[1]
            raw_eyes_closed = blocks[3]

            # NÃO redimensiona o recorte dos olhos: ele já tem o tamanho certo (14x9)
            self.sprite_eyes_closed = self._scale_surface(raw_eyes_closed)

            eyes_x = self._EYES_X + self._EYE_OFFSET_X
            eyes_y = self._EYES_Y + self._EYE_OFFSET_Y
            # Garante que fique dentro do sprite
            eyes_x = max(0, min(raw_paused.get_width() - raw_eyes_closed.get_width(), eyes_x))
            eyes_y = max(0, min(raw_paused.get_height() - raw_eyes_closed.get_height(), eyes_y))

            self.eyes_pos_in_paused = (eyes_x * self.scale, eyes_y * self.scale)

    def _scale_surface(self, surf: pygame.Surface) -> pygame.Surface:
        w, h = surf.get_size()
        return pygame.transform.scale(surf, (w * self.scale, h * self.scale))

    @staticmethod
    def _extract_horizontal_blocks(sheet: pygame.Surface) -> list[pygame.Surface]:
        """Separa os sprites da sheet detectando colunas com pixels opacos."""
        w, h = sheet.get_size()
        col_has_pixel = [False] * w
        for x in range(w):
            for y in range(h):
                if sheet.get_at((x, y)).a > 0:
                    col_has_pixel[x] = True
                    break

        ranges: list[tuple[int, int]] = []
        in_block = False
        start_x = 0
        for x, active in enumerate(col_has_pixel):
            if active and not in_block:
                in_block = True
                start_x = x
            elif not active and in_block:
                in_block = False
                ranges.append((start_x, x - 1))
        if in_block:
            ranges.append((start_x, w - 1))

        blocks: list[pygame.Surface] = []
        for x0, x1 in ranges:
            top = h
            bottom = 0
            for x in range(x0, x1 + 1):
                for y in range(h):
                    if sheet.get_at((x, y)).a > 0:
                        if y < top:
                            top = y
                        if y > bottom:
                            bottom = y
            if bottom >= top:
                rect = pygame.Rect(x0, top, x1 - x0 + 1, bottom - top + 1)
                blocks.append(sheet.subsurface(rect).copy())
        return blocks

    def toggle(self) -> None:
        if self.paused:
            self.resume()
        else:
            self.pause()

    def pause(self) -> None:
        self.paused = True
        self.state = "entering"
        self.anim_tick = 0
        self.blink_timer = 0
        self.target_y = float(HEIGHT // 2)
        sprite_h = (
            self.sprite_entering.get_height()
            if self.sprite_entering is not None
            else 96
        )
        self.current_y = -float(sprite_h // 2)

    def resume(self) -> None:
        self.paused = False
        self.state = "idle"
        self.anim_tick = 0
        self.blink_timer = 0

    def update(self) -> None:
        if not self.paused:
            return

        self.anim_tick += 1
        if self.state == "entering":
            self.current_y += self._ENTER_SPEED_PX
            if self.current_y >= self.target_y:
                self.current_y = self.target_y
                self.state = "paused"
                self.blink_timer = 0
        elif self.state == "paused":
            self.blink_timer += 1
            if self.blink_timer >= self._BLINK_INTERVAL_FRAMES + self._BLINK_DURATION_FRAMES:
                self.blink_timer = 0

    def draw(self, surface: pygame.Surface) -> None:
        if not self.paused:
            return

        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 125))
        surface.blit(veil, (0, 0))

        center_x = WIDTH // 2
        center_y = round(self.current_y)

        if self.state == "entering" and self.sprite_entering is not None:
            rect = self.sprite_entering.get_rect(center=(center_x, center_y))
            surface.blit(self.sprite_entering, rect.topleft)
            return

        if self.sprite_paused is not None:
            rect = self.sprite_paused.get_rect(center=(center_x, center_y))
            surface.blit(self.sprite_paused, rect.topleft)

            is_blinking = (
                self.state == "paused"
                and self.blink_timer >= self._BLINK_INTERVAL_FRAMES
            )
            if is_blinking and self.sprite_eyes_closed is not None:
                eye_x = rect.left + self.eyes_pos_in_paused[0]
                eye_y = rect.top + self.eyes_pos_in_paused[1]
                surface.blit(self.sprite_eyes_closed, (eye_x, eye_y))
        else:
            # Fallback: cria a fonte uma vez só (SysFont a cada frame é pesado)
            if self._fallback_label is None:
                font = pygame.font.SysFont("consolas", 32, bold=True)
                self._fallback_label = font.render("PAUSE", True, (255, 225, 70))
            surface.blit(
                self._fallback_label,
                self._fallback_label.get_rect(center=(center_x, center_y)),
            )