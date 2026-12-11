import pygame
from src.settings import TILE_SIZE, PLAYER_COLOR, PLAYER_SPEED, INITIAL_BOMBS, INITIAL_FIRE, INITIAL_SPEED

#
class Player:
    def __init__(self, col, row):
        margin = 4
        size = TILE_SIZE - (margin * 2)

        #
        self.max_bombs = INITIAL_BOMBS
        self.fire_range = INITIAL_FIRE
        self.speed_level = INITIAL_SPEED

        #
        self.bomb_pass = False

        #
        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin

        #
        self.start_x = x
        self.start_y = y
        #
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, size, size)

        #
        self.rect = pygame.Rect(x, y, size, size)
        self.max_bombs = INITIAL_BOMBS
        self.fire_range = INITIAL_FIRE
        self.speed_level = INITIAL_SPEED
        self.alive = True

    @property
    def speed(self):
        return 2.5 + (self.speed_level - 1) * 0.45

#
    def move(self, dx, dy, level_grid, bombs):
        if not self.alive:
            return

    # float horizontal movement - fix bug
        self.x += dx
        self.rect.x = round(self.x)
        if self.check_collision(level_grid, bombs):
            self.x -= dx
            self.rect.x = round(self.x)

    # float vertical movement - fix bug 
        self.y += dy
        self.rect.y = round(self.y)
        if self.check_collision(level_grid, bombs):
            self.y -= dy
            self.rect.y = round(self.y)

    #
    def update_bomb_solidity(self, bombs):
        for bomb in bombs:
            if not bomb.solid and not bomb.exploding:
                if not self.rect.colliderect(bomb.tile_rect):
                    bomb.solid = True        

#
    def check_collision(self, level_grid, bombs):
        for row_index, row in enumerate(level_grid):
            for col_index, tile in enumerate(row):
                if tile in (1,2):
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE,
                        row_index * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(wall_rect):
                        return True
                    if not self.bomb_pass:
                        for bomb in bombs:
                            if bomb.solid and not bomb.exploding:
                                if self.rect.colliderect(bomb.tile_rect):
                                    return True

                        
        return False
    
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
                    if  self.rect.colliderect(fire_rect):
                        self.alive = False
                        return
                    
#
    def reset(self):
        self.x = float(self.start_x)
        self.y = float(self.start_y)
        self.rect.x = self.start_x
        self.rect.y = self.start_y
        self.alive = True
        self.bomb_pass = False
        self.max_bombs = INITIAL_BOMBS
        self.fire_range = INITIAL_FIRE
        self.speed_level = INITIAL_SPEED
        
#
    def handle_input(self, level_grid, bombs):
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
            self.move(dx, dy, level_grid, bombs)

    def draw(self, surface):
        pygame.draw.rect(surface, PLAYER_COLOR, self.rect)