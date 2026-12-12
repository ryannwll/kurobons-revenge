"""Entry point and main game loop for Kurobon's Revenge.

Handles window initialization, input events, entity updates, collision checks,
stage progression with victory celebration, and layered rendering onto the main
display surface.
"""

import random
import sys
import pygame

from src.bomb import Bomb
from src.enemy import Enemy
from src.hud import HUD
from src.level import Level
from src.player import Player
from src.settings import (
    BACKGROUND_COLOR,
    FPS,
    GAME_HEIGHT,
    HEIGHT,
    HUD_HEIGHT,
    TILE_FLOOR,
    TILE_SIZE,
    TITLE,
    WIDTH,
)


def spawn_enemies(level: Level, count: int = 3) -> list[Enemy]:
    """Spawn enemies on random walkable tiles away from the player's starting corner."""
    free_cells = [
        (col, row)
        for row, line in enumerate(level.grid)
        for col, tile in enumerate(line)
        if tile == TILE_FLOOR and (col + row) > 4
    ]
    chosen = random.sample(free_cells, min(count, len(free_cells)))
    return [Enemy(col, row) for col, row in chosen]


def _reset_stage_entities(
    level: Level,
    player: Player,
    bombs: list[Bomb],
    powerups: list,
    full_reset: bool = True,
) -> list[Enemy]:
    """Reset stage entities and respawn enemies for a fresh attempt or next stage."""
    bombs.clear()
    powerups.clear()

    if full_reset:
        player.reset()
        level.reset()
    else:
        level.next_stage()
        player.x = float(player.start_x)
        player.y = float(player.start_y)
        player.rect.x = player.start_x
        player.rect.y = player.start_y
        player.winning = False
        player.victory_finished = False
        player.active_emote = None
        player.moving = False
        player.idle_time = 0
        player.direction = "down"

    return spawn_enemies(level)


def main() -> None:
    """Initialize Pygame and execute the primary 60 FPS game loop."""
    pygame.init()
    is_fullscreen = False
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED)
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    hud = HUD()

    level = Level("1-1")
    player = Player(1, 1)
    bombs: list[Bomb] = []
    powerups: list = []
    enemies = spawn_enemies(level)

    running = True

    while running:
        # 1. Event Handling
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    enemies = _reset_stage_entities(
                        level, player, bombs, powerups, full_reset=True
                    )
                elif event.key == pygame.K_f:
                    is_fullscreen = not is_fullscreen
                    display_flags = (
                        pygame.FULLSCREEN | pygame.SCALED
                        if is_fullscreen
                        else pygame.RESIZABLE | pygame.SCALED
                    )
                    screen = pygame.display.set_mode((WIDTH, HEIGHT), display_flags)
                elif event.key == pygame.K_z and not player.is_busy:
                    if len(bombs) < player.max_bombs:
                        col = player.rect.centerx // TILE_SIZE
                        row = player.rect.centery // TILE_SIZE
                        if not any(b.col == col and b.row == row for b in bombs):
                            bombs.append(Bomb(col, row, player.fire_range))
                            player.idle_time = 0

        # 2. Entity & Input Updates
        level.update()
        player.handle_input(level.grid, bombs)
        player.update()

        for bomb in bombs:
            bomb.update(level, bombs, powerups)
            player.update_bomb_solidity(bombs)

        for powerup in powerups:
            powerup.update()
        powerups[:] = [pu for pu in powerups if not pu.finished]

        # 3. Power-Up Collection
        if not player.is_busy:
            for powerup in powerups[:]:
                if not powerup.destroyed and powerup.rect.collidepoint(player.rect.center):
                    powerup.apply(player)
                    print(
                        f"Power-up [{powerup.kind.upper()}]! "
                        f"Bombs: {player.max_bombs} | Fire: {player.fire_range} | Speed: {player.speed_level}"
                    )
                    powerups.remove(powerup)

        # 4. Explosion & Enemy Collisions
        player.check_explosion_collision(bombs)

        for enemy in enemies:
            enemy.update(level.grid, bombs)
            enemy.check_explosion_collision(bombs)
            if enemy.alive and not player.is_busy and player.rect.colliderect(enemy.rect):
                player.start_death()

        enemies = [e for e in enemies if e.alive]

        # 5. Death & Stage Exit Checks
        if not player.alive:
            print("Player took damage")
            enemies = _reset_stage_entities(
                level, player, bombs, powerups, full_reset=True
            )

        if player.victory_finished:
            enemies = _reset_stage_entities(
                level, player, bombs, powerups, full_reset=False
            )
        elif not player.is_busy:
            exit_rect = level.get_exit_rect()
            if exit_rect and exit_rect.collidepoint(player.rect.center):
                print(f"Level {level.stage_id} Clear! Congratulations!")
                player.start_victory()

        bombs = [b for b in bombs if not b.finished]

        # 6. Render Pipeline (Bottom-to-Top Layering)
        game_surface.fill(BACKGROUND_COLOR)
        level.draw(game_surface)
        for powerup in powerups:
            if not powerup.destroyed:
                powerup.draw(game_surface)
        for bomb in bombs:
            bomb.draw(game_surface)
        for powerup in powerups:
            if powerup.destroyed:
                powerup.draw(game_surface)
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