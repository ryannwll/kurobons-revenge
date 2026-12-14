"""Entidade de inimigo autônomo e navegação em grade para Kurobon's Revenge."""

import random
import pygame

from src.settings import ENEMY_COLOR, ENEMY_SPEED, SOLID_TILES, TILE_SIZE

ENEMY_MARGIN = 4
INTERSECTION_TURN_CHANCE = 0.03


class Enemy:
    """Inimigo que patrulha corredores livres da arena evitando paredes e bombas."""

    DIRECTIONS: list[tuple[int, int]] = [(0, -1), (0, 1), (-1, 0), (1, 0)]

    def __init__(
        self,
        col: int,
        row: int,
        speed: float = ENEMY_SPEED,
        color: tuple[int, int, int] = ENEMY_COLOR,
    ) -> None:
        size = TILE_SIZE - (ENEMY_MARGIN * 2)
        x = (col * TILE_SIZE) + ENEMY_MARGIN
        y = (row * TILE_SIZE) + ENEMY_MARGIN

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, size, size)

        self.speed = speed
        self.color = color
        self.alive = True
        self.is_boss = False
        self.dir_x, self.dir_y = random.choice(self.DIRECTIONS)

    def _is_tile_free(
        self, col: int, row: int, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Verifica se a célula está nos limites e livre de paredes ou bombas no chão."""
        rows = len(level_grid)
        cols = len(level_grid[0])
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if level_grid[row][col] in SOLID_TILES:
            return False
        for bomb in bombs:
            if (
                not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and bomb.col == col
                and bomb.row == row
            ):
                return False
        return True

    def _choose_new_direction(self, level_grid: list[list[int]], bombs: list) -> None:
        """Escolhe uma direção cardinal válida evitando inversão imediata de 180 graus."""
        col = self.rect.centerx // TILE_SIZE
        row = self.rect.centery // TILE_SIZE

        valid_dirs = [
            (dx, dy)
            for dx, dy in self.DIRECTIONS
            if self._is_tile_free(col + dx, row + dy, level_grid, bombs)
        ]

        if not valid_dirs:
            self.dir_x, self.dir_y = 0, 0
            return

        opposite = (-self.dir_x, -self.dir_y)
        non_reverse = [d for d in valid_dirs if d != opposite]
        choices = non_reverse if non_reverse else valid_dirs

        self.dir_x, self.dir_y = random.choice(choices)

    def _check_collision(self, level_grid: list[list[int]], bombs: list) -> bool:
        """Retorna True se a caixa de colisão tocar parede sólida ou bomba no chão."""
        for row_index, row in enumerate(level_grid):
            for col_index, tile in enumerate(row):
                if tile in SOLID_TILES:
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE,
                        row_index * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(wall_rect):
                        return True

        for bomb in bombs:
            if (
                not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and self.rect.colliderect(bomb.tile_rect)
            ):
                return True

        return False

    def _move_axis(
        self, axis: str, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Avança o inimigo em um eixo e sorteia nova rota caso ocorra colisão."""
        if axis == "x":
            delta = self.dir_x * self.speed
            self.x += delta
            self.rect.x = round(self.x)
            if self._check_collision(level_grid, bombs):
                self.x -= delta
                self.rect.x = round(self.x)
                self._choose_new_direction(level_grid, bombs)
                return True
        else:
            delta = self.dir_y * self.speed
            self.y += delta
            self.rect.y = round(self.y)
            if self._check_collision(level_grid, bombs):
                self.y -= delta
                self.rect.y = round(self.y)
                self._choose_new_direction(level_grid, bombs)
                return True
        return False

    def update(self, level_grid: list[list[int]], bombs: list) -> None:
        """Atualiza a patrulha do inimigo e eventuais mudanças de direção em cruzamentos."""
        if not self.alive:
            return

        if self.dir_x == 0 and self.dir_y == 0:
            self._choose_new_direction(level_grid, bombs)
            return

        aligned_x = abs((self.x - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        aligned_y = abs((self.y - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        if aligned_x and aligned_y and random.random() < INTERSECTION_TURN_CHANCE:
            self._choose_new_direction(level_grid, bombs)

        if self._move_axis("x", level_grid, bombs):
            return
        self._move_axis("y", level_grid, bombs)

    def check_explosion_collision(self, bombs: list) -> None:
        """Marca o inimigo como derrotado caso toque em alguma célula de explosão ativa."""
        if not self.alive:
            return

        for bomb in bombs:
            if bomb.exploding:
                for col, row in bomb.explosion_tiles:
                    fire_rect = pygame.Rect(
                        col * TILE_SIZE,
                        row * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(fire_rect):
                        self.alive = False
                        return

    def draw(self, surface: pygame.Surface) -> None:
        """Desenha a representação visual do inimigo na superfície do jogo."""
        if self.alive:
            pygame.draw.rect(surface, self.color, self.rect, border_radius=12)