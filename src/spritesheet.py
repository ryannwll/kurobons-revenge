"""Utilitário para recorte de sprites em grade fixa ou região exata (pixel art)."""

import pygame


class SpriteSheet:
    """Carrega uma spritesheet PNG e extrai quadros escalados sem suavização."""

    def __init__(
        self,
        path: str,
        cell: int = 32,
        scale: int = 3,
        pad_x: int = 8,
        src_w: int = 24,
    ) -> None:
        self.image = pygame.image.load(path).convert_alpha()
        self.cell = cell
        self.scale = scale
        self.pad_x = pad_x
        self.src_w = src_w
        self.out = cell * scale

    def _finish(self, frame: pygame.Surface, flip_x: bool) -> pygame.Surface:
        """Escala o quadro para o tamanho final e aplica espelhamento horizontal se pedido."""
        frame = pygame.transform.scale(frame, (self.out, self.out))
        return pygame.transform.flip(frame, True, False) if flip_x else frame

    def cell_frame(self, col: int, row: int, flip_x: bool = False) -> pygame.Surface:
        """Recorta uma célula (col, row) da grade e centraliza o personagem horizontalmente."""
        src = pygame.Rect(col * self.cell, row * self.cell, self.src_w, self.cell)
        if src.right > self.image.get_width() or src.bottom > self.image.get_height():
            return pygame.Surface((self.out, self.out), pygame.SRCALPHA)
        frame = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
        frame.blit(self.image, (self.pad_x, 0), src)
        return self._finish(frame, flip_x)

    def trim(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        row: int | None = None,
        flip_x: bool = False,
    ) -> pygame.Surface:
        """Recorta um retângulo arbitrário (x0, y0, x1, y1) fora da grade padrão."""
        region = pygame.Rect(x0, y0, x1 - x0, y1 - y0)
        frame = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
        dest_y = self.cell - region.h if row is None else y0 - row * self.cell
        frame.blit(self.image, (self.cell // 2 - region.w // 2, dest_y), region)
        return self._finish(frame, flip_x)