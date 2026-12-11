import pygame
from src.settings import TILE_SIZE, BOMB_COLOR, BOMB_FUSE_TIME, BOMB_RANGE, EXPLOSION_COLOR, EXPLOSION_DURATION

#
class Bomb:
    def __init__(self, col, row, fire_range=1):
        self.col = col
        self.row = row
        self.fire_range = fire_range
        #
        margin = 8
        size = TILE_SIZE - (margin * 2)
        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin
        self.rect = pygame.Rect(x, y, size, size)
        self.spawn_time = pygame.time.get_ticks()

        #
        self.rect = pygame.Rect(x, y, size, size)
        self.tile_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.spawn_time = pygame.time.get_ticks()

        self.solid = False
        self.exploding = False
        self.explosion_start = 0
        self.finished = False
        self.explosion_tiles = []

    def detonate(self, level_grid, bombs):
        self.exploding = True
        self.explosion_start = pygame.time.get_ticks()
        self.explosion_tiles = [(self.col, self.row)]

        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        rows = len(level_grid)
        cols = len(level_grid[0])

        for d_col, d_row in directions:
            for step in range(1, self.fire_range + 1):
                target_col = self.col + (d_col * step)
                target_row = self.row + (d_row * step)

                if not (0 <= target_row < rows and 0 <=  target_col < cols):
                    break
                if level_grid[target_row][target_col] == 1:
                    break
                if level_grid[target_row][target_col] == 2:
                    self.explosion_tiles.append((target_col, target_row))
                    level_grid[target_row][target_col] = 0
                    break

                self.explosion_tiles.append((target_col, target_row))
                
                hit_bomb = False
                for other in bombs:
                    if other is not self and not other.exploding:
                        if other.col == target_col and other.row == target_row:
                            other.detonate(level_grid, bombs)
                            hit_bomb = True
                            break
                if hit_bomb:
                    break

        #
    def update(self, level_grid, bombs):
        current_time = pygame.time.get_ticks()
        if not self.exploding:
            if current_time - self.spawn_time >= BOMB_FUSE_TIME:
                self.detonate(level_grid, bombs)
        else:
            if current_time - self.spawn_time >= EXPLOSION_DURATION:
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



