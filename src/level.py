import random
import pygame
from src.settings import TILE_SIZE, WALL_COLOR, GRID_COLOR, SOFT_BLOCK_COLOR, EXIT_COLOR

# Matriz 13 colunas x 11 linhas (1 = Parede fixa, 0 = Chão livre, 2 = Blocos Quebraveis)
LEVEL_1_1 = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 2, 0, 2, 0, 2, 0, 2, 0, 0, 1],
    [1, 0, 1, 0, 1, 2, 1, 0, 1, 0, 1, 0, 1],
    [1, 2, 0, 2, 0, 0, 2, 0, 2, 0, 0, 2, 1],
    [1, 0, 1, 2, 1, 0, 1, 0, 1, 2, 1, 0, 1],
    [1, 0, 2, 0, 2, 0, 0, 2, 0, 2, 0, 0, 1],
    [1, 0, 1, 0, 1, 2, 1, 0, 1, 0, 1, 0, 1],
    [1, 2, 0, 2, 0, 0, 2, 0, 0, 2, 0, 2, 1],
    [1, 0, 1, 0, 1, 0, 1, 2, 1, 0, 1, 0, 1],
    [1, 0, 0, 2, 0, 2, 0, 0, 2, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
]
LEVEL_1_2 = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 2, 2, 2, 2, 2, 0, 0, 0, 1],
    [1, 0, 1, 2, 1, 0, 1, 0, 1, 2, 1, 0, 1],
    [1, 2, 2, 2, 0, 2, 2, 2, 0, 2, 2, 2, 1],
    [1, 2, 1, 0, 1, 2, 1, 2, 1, 0, 1, 2, 1],
    [1, 0, 2, 2, 2, 0, 0, 0, 2, 2, 2, 0, 1],
    [1, 2, 1, 0, 1, 2, 1, 2, 1, 0, 1, 2, 1],
    [1, 2, 2, 2, 0, 2, 2, 2, 0, 2, 2, 2, 1],
    [1, 0, 1, 2, 1, 0, 1, 0, 1, 2, 1, 0, 1],
    [1, 0, 0, 0, 2, 2, 2, 2, 2, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
]

STAGE_ORDER = ["1-1", "1-2"]

LEVELS = {
    "1-1": LEVEL_1_1,
    "1-2": LEVEL_1_2,
}


#
class Level:
    def __init__(self, stage_id="1-1"):
        self.load_stage(stage_id)

    def load_stage(self, stage_id):
        self.stage_id = stage_id
        self.reset()

    def next_stage(self):
        current_index = STAGE_ORDER.index(self.stage_id)
        next_index = (current_index + 1) % len(STAGE_ORDER)
        self.load_stage(STAGE_ORDER[next_index])

    def reset(self):
        base_map = LEVELS[self.stage_id]
        self.grid = [row[:] for row in base_map]

        soft_blocks = [
            (col_idx, row_idx)
            for row_idx, row in enumerate(self.grid)
            for col_idx, tile in enumerate(row)
            if tile == 2
        ]
        self.exit_pos = random.choice(soft_blocks) if soft_blocks else None

    def get_exit_rect(self):
        if not self.exit_pos:
            return None
        col, row = self.exit_pos
        if self.grid[row][col] == 0:
            return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        return None

    def draw(self, surface):
        exit_rect = self.get_exit_rect()
        if exit_rect:
            pygame.draw.rect(surface, EXIT_COLOR, exit_rect)

        for row_index, row in enumerate(self.grid):
            for col_index, tile in enumerate(row):
                x = col_index * TILE_SIZE
                y = row_index * TILE_SIZE
                rect = pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)

                if tile == 1:
                    pygame.draw.rect(surface, WALL_COLOR, rect)
                    pygame.draw.rect(surface, GRID_COLOR, rect, 1)
                elif tile == 2:
                    pygame.draw.rect(surface, SOFT_BLOCK_COLOR, rect)
                    pygame.draw.rect(surface, GRID_COLOR, rect, 2)
    
    def draw(self, surface):
        for row_index, row in enumerate(self.grid):
            for col_index, tile in enumerate(row):
                x = col_index * TILE_SIZE
                y = row_index * TILE_SIZE
                rect = pygame.Rect (x, y, TILE_SIZE, TILE_SIZE)

                #
                if tile == 1:
                    pygame.draw.rect(surface, WALL_COLOR, rect)
                pygame.draw.rect(surface, GRID_COLOR, rect, 1)
                if tile == 2:
                    pygame.draw.rect(surface, SOFT_BLOCK_COLOR, rect)
                pygame.draw.rect(surface, GRID_COLOR, rect, 2)
            else:
                pygame.draw.rect(surface, GRID_COLOR, rect, 1)

        exit_rect = self.get_exit_rect()
        if exit_rect:
            pygame.draw.rect(surface, EXIT_COLOR, exit_rect)
