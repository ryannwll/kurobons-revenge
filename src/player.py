import pygame
from src.settings import TILE_SIZE, PLAYER_COLOR, PLAYER_SPEED

#
class Player:
    def __init__(self, col, row):
        margin = 4
        size = TILE_SIZE - (margin * 2)

        #
        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin

        #
        self.start_x = x
        self.start_y = y

        #
        self.rect = pygame.Rect(x, y, size, size)
        self.speed = PLAYER_SPEED

#
    def move(self, dx, dy, LEVEL_GRID):
        #
        self.rect.x += dx
        if self.check_collision(LEVEL_GRID):
            self.rect.x -= dx

        #
        self.rect.y += dy
        if self.check_collision(LEVEL_GRID):
            self.rect.y -= dy

#
    def check_collision(self, LEVEL_GRID):
        for row_index, row in enumerate(LEVEL_GRID):
            for col_index, tile in enumerate(row):
                if tile == 1:
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE,
                        row_index * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(wall_rect):
                        return True
        return False
#
    def reset(self):
        self.rect.x = self.start_x
        self.rect.y = self.start_y
#
    def handle_input(self, LEVEL_GRID):
        keys = pygame.key.get_pressed()
        dx = 0
        dy = 0

        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            dx = -self.speed
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            dx = self.speed

        if keys[pygame.K_UP] or keys[pygame.K_w]:
            dy = -self.speed
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            dy = self.speed

        if dx != 0 or dy != 0:
            self.move(dx, dy, LEVEL_GRID)

    def draw(self, surface):
        pygame.draw.rect(surface, PLAYER_COLOR, self.rect)