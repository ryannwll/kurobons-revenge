import random
import pygame
from src.settings import TILE_SIZE, ENEMY_COLOR, ENEMY_SPEED


class Enemy:
    DIRECTIONS = [(0, -1), (0, 1), (-1, 0), (1, 0)]

    def __init__(self, col, row, speed=ENEMY_SPEED, color=ENEMY_COLOR):
        margin = 4
        size = TILE_SIZE - (margin * 2)

        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, size, size)

        self.speed = speed
        self.color = color
        self.alive = True
        self.dir_x, self.dir_y = random.choice(self.DIRECTIONS)

    def _is_tile_free(self, col, row, level_grid, bombs):
        rows = len(level_grid)
        cols = len(level_grid[0])
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if level_grid[row][col] in (1, 2):
            return False
        for bomb in bombs:
            if not bomb.exploding and bomb.col == col and bomb.row == row:
                return False
        return True

    def _choose_new_direction(self, level_grid, bombs):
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

        # 
        opposite = (-self.dir_x, -self.dir_y)
        non_reverse = [d for d in valid_dirs if d != opposite]
        choices = non_reverse if non_reverse else valid_dirs

        self.dir_x, self.dir_y = random.choice(choices)

    def _check_collision(self, level_grid, bombs):
        for row_index, row in enumerate(level_grid):
            for col_index, tile in enumerate(row):
                if tile in (1, 2):
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE,
                        row_index * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(wall_rect):
                        return True

        for bomb in bombs:
            if not bomb.exploding and self.rect.colliderect(bomb.tile_rect):
                return True

        return False

    def update(self, level_grid, bombs):
        if not self.alive:
            return

        if self.dir_x == 0 and self.dir_y == 0:
            self._choose_new_direction(level_grid, bombs)
            return

        # 
        margin = 4
        aligned_x = abs((self.x - margin) % TILE_SIZE) < self.speed
        aligned_y = abs((self.y - margin) % TILE_SIZE) < self.speed
        if aligned_x and aligned_y and random.random() < 0.03:
            self._choose_new_direction(level_grid, bombs)

        # 
        self.x += self.dir_x * self.speed
        self.rect.x = round(self.x)
        if self._check_collision(level_grid, bombs):
            self.x -= self.dir_x * self.speed
            self.rect.x = round(self.x)
            self._choose_new_direction(level_grid, bombs)
            return

        # 
        self.y += self.dir_y * self.speed
        self.rect.y = round(self.y)
        if self._check_collision(level_grid, bombs):
            self.y -= self.dir_y * self.speed
            self.rect.y = round(self.y)
            self._choose_new_direction(level_grid, bombs)

    def check_explosion_collision(self, bombs):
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

    def draw(self, surface):
        if self.alive:
            pygame.draw.rect(surface, self.color, self.rect, border_radius=12)