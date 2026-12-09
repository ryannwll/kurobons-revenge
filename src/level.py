import pygame
from src.settings import TILE_SIZE, WALL_COLOR, GRID_COLOR

# Matriz 13 colunas x 11 linhas (1 = Parede fixa, 0 = Chão livre)
LEVEL_MAP = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
]

#
class Level:
    def __init__(self):
        self.grid = LEVEL_MAP
    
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