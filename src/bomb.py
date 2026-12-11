import random
import pygame
from src.settings import (
    TILE_SIZE,
    BOMB_COLOR,
    BOMB_FUSE_TIME,
    EXPLOSION_COLOR,
    EXPLOSION_DURATION,
    POWERUP_DROP_CHANCE,
)
from src.powerup import PowerUp


class Bomb:
    def __init__(self, col, row, fire_range=1):
        self.col = col
        self.row = row
        self.fire_range = fire_range

        margin = 8
        size = TILE_SIZE - (margin * 2)
        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin

        self.rect = pygame.Rect(x, y, size, size)
        self.tile_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.spawn_time = pygame.time.get_ticks()

        self.solid = False
        self.exploding = False
        self.explosion_start = 0
        self.finished = False
        self.explosion_tiles = []

    def detonate(self, level, bombs, powerups):
        self.exploding = True
        self.explosion_start = pygame.time.get_ticks()
        self.explosion_tiles = [(self.col, self.row)]

        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        rows = len(level.grid)
        cols = len(level.grid[0])

        for d_col, d_row in directions:
            for step in range(1, self.fire_range + 1):
                target_col = self.col + (d_col * step)
                target_row = self.row + (d_row * step)

                if not (0 <= target_row < rows and 0 <= target_col < cols):
                    break
                if level.grid[target_row][target_col] == 1:
                    break
                if level.grid[target_row][target_col] == 2:
                    self.explosion_tiles.append((target_col, target_row))
                    level.grid[target_row][target_col] = 0

                    is_exit = (target_col, target_row) == level.exit_pos
                    if not is_exit and random.random() < POWERUP_DROP_CHANCE:
                        powerups.append(PowerUp(target_col, target_row))
                    break

                self.explosion_tiles.append((target_col, target_row))

                # 
                for item in powerups[:]:
                    if item.col == target_col and item.row == target_row:
                        powerups.remove(item)

                hit_bomb = False
                for other in bombs:
                    if other is not self and not other.exploding:
                        if other.col == target_col and other.row == target_row:
                            other.detonate(level, bombs, powerups)
                            hit_bomb = True
                            break
                if hit_bomb:
                    break

    def update(self, level, bombs, powerups):
        current_time = pygame.time.get_ticks()
        if not self.exploding:
            if current_time - self.spawn_time >= BOMB_FUSE_TIME:
                self.detonate(level, bombs, powerups)
        else:
            if current_time - self.explosion_start >= EXPLOSION_DURATION:
                self.finished = True

    def draw(self, surface):
        if not self.exploding:
            pygame.draw.ellipse(surface, BOMB_COLOR, self.rect)
        else:
            for col, row in self.explosion_tiles:
                fire_rect = pygame.Rect(
                    col * TILE_SIZE,
                    row * TILE_SIZE,
                    TILE_SIZE,
                    TILE_SIZE,
                )
                pygame.draw.rect(surface, EXPLOSION_COLOR, fire_rect)