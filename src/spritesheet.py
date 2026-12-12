"""Helpers para recortar sprites de sheets (pixel art) no pygame.

Os mesmos dois recortes que o player.py usa, prontos pra reaproveitar com
outros personagens, inimigos, etc.

    from src.spritesheet import SpriteSheet

    sheet = SpriteSheet("assets/sprites/kurobon_sheet.png", cell=32, scale=3)
    idle = sheet.cell(0, 0)                       # coluna 0, linha 0 da grade 32x32
    ring = sheet.trim(134, 202, 153, 222, row=6)  # retangulo exato (fora da grade)
"""

import pygame


class SpriteSheet:
    def __init__(self, path: str, cell: int = 32, scale: int = 3,
                 pad_x: int = 8, src_w: int = 24) -> None:
        self.image = pygame.image.load(path).convert_alpha()
        self.cell = cell        # tamanho da celula da grade (frame)
        self.scale = scale      # escala INTEIRA = pixel art sem borrar
        self.pad_x = pad_x      # onde o boneco cai dentro do frame (centraliza)
        self.src_w = src_w      # parte util da celula (boneco ocupa so ~16px)
        self.out = cell * scale

    def _finish(self, frame: pygame.Surface, flip_x: bool) -> pygame.Surface:
        frame = pygame.transform.scale(frame, (self.out, self.out))
        return pygame.transform.flip(frame, True, False) if flip_x else frame

    def cell_frame(self, col: int, row: int, flip_x: bool = False) -> pygame.Surface:
        """Frame da GRADE: celula (col,row) de cell x cell, boneco centralizado."""
        src = pygame.Rect(col * self.cell, row * self.cell, self.src_w, self.cell)
        if src.right > self.image.get_width() or src.bottom > self.image.get_height():
            return pygame.Surface((self.out, self.out), pygame.SRCALPHA)
        frame = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
        frame.blit(self.image, (self.pad_x, 0), src)
        return self._finish(frame, flip_x)

    def trim(self, x0: int, y0: int, x1: int, y1: int, row: int | None = None,
             flip_x: bool = False) -> pygame.Surface:
        """Frame FORA da grade: retangulo exato (x0,y0,x1,y1), centralizado.

        row=None -> a base do sprite encosta no chao do frame.
        row=N    -> mantem a altura original da linha N (bom pra aneis/efeitos).
        """
        region = pygame.Rect(x0, y0, x1 - x0, y1 - y0)
        frame = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
        dest_y = self.cell - region.h if row is None else y0 - row * self.cell
        frame.blit(self.image, (self.cell // 2 - region.w // 2, dest_y), region)
        return self._finish(frame, flip_x)