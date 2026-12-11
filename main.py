import sys
import pygame
import random
from src.settings import (
    WIDTH,
    HEIGHT,
    GAME_HEIGHT,
    HUD_HEIGHT,
    TILE_SIZE,
    FPS,
    BACKGROUND_COLOR,
    TITLE,
)
from src.level import Level
from src.player import Player
from src.bomb import Bomb
from src.hud import HUD
from src.enemy import Enemy

def spawn_enemies(level, count=3):
    free_cells = [
        (col, row)
        for row, line in enumerate(level.grid)
        for col, tile in enumerate(line)
        if tile == 0 and (col + row) > 4
    ]
    chosen = random.sample(free_cells, min(count, len(free_cells)))
    return [Enemy(col, row) for col, row in chosen]


def main():
    pygame.init()
    is_fullscreen = False
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED)
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    hud = HUD()

    level = Level("1-1")
    player = Player(1, 1)
    bombs = []
    powerups = []
    enemies = spawn_enemies(level)

    running = True

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    player.reset()
                    bombs.clear()
                    powerups.clear()
                    level.reset()
                    enemies = spawn_enemies(level)
                elif event.key == pygame.K_f:
                    is_fullscreen = not is_fullscreen
                    if is_fullscreen:
                        screen = pygame.display.set_mode(
                            (WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED
                        )
                    else:
                        screen = pygame.display.set_mode(
                            (WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED
                        )
                elif event.key == pygame.K_z:
                    if len(bombs) < player.max_bombs:
                        col = player.rect.centerx // TILE_SIZE
                        row = player.rect.centery // TILE_SIZE
                        if not any(b.col == col and b.row == row for b in bombs):
                            bombs.append(Bomb(col, row, player.fire_range))

        player.handle_input(level.grid, bombs)

        for bomb in bombs:
            bomb.update(level, bombs, powerups)
            player.update_bomb_solidity(bombs)

        for powerup in powerups[:]:
            if powerup.rect.collidepoint(player.rect.center):
                powerup.apply(player)
                print(
                    f"Power-up [{powerup.kind.upper()}]! "
                    f"Bombas: {player.max_bombs} | Fogo: {player.fire_range} | Vel: {player.speed_level}"
                )
                powerups.remove(powerup)

        player.check_explosion_collision(bombs)

        for enemy in enemies:
            enemy.update(level.grid, bombs)
            enemy.check_explosion_collision(bombs)
            if enemy.alive and player.rect.colliderect(enemy.rect):
                player.alive = False

        enemies = [e for e in enemies if e.alive]

        if not player.alive:
            print("Player took damage")
            player.reset()
            level.reset()
            enemies = spawn_enemies(level)
            bombs.clear()
            powerups.clear()

        exit_rect = level.get_exit_rect()
        if exit_rect and exit_rect.collidepoint(player.rect.center):
            print(f"Level {level.stage_id} Clear! Congratulations!")
            level.next_stage()
            enemies = spawn_enemies(level)
            player.x = float(player.start_x)
            player.y = float(player.start_y)
            player.rect.x = player.start_x
            player.rect.y = player.start_y
            bombs.clear()
            powerups.clear()

        bombs = [b for b in bombs if not b.finished]

        game_surface.fill(BACKGROUND_COLOR)
        level.draw(game_surface)
        for powerup in powerups:
            powerup.draw(game_surface)
        for bomb in bombs:
            bomb.draw(game_surface)
        player.draw(game_surface)
        for enemy in enemies:
            enemy.draw(game_surface)

        hud.draw(screen, level, player)
        screen.blit(game_surface, (0, HUD_HEIGHT))

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()