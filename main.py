"""Ponto de entrada, menu de seleção e loop principal de Kurobon's Revenge."""

import sys
import pygame

from src.bomb import Bomb
from src.difficulty import DIFFICULTY_PRESETS, GameRules, apply_og_mode
from src.enemy import Enemy
from src.hud import HUD
from src.level import Level
from src.louies import get_next_louie_variant
from src.player import Player
from src.settings import (
    BACKGROUND_COLOR,
    ENEMY_SPEED,
    FPS,
    GAME_HEIGHT,
    HEIGHT,
    HUD_ACCENT_COLOR,
    HUD_HEIGHT,
    HUD_TEXT_COLOR,
    TILE_FLOOR,
    TILE_SIZE,
    TITLE,
    WIDTH,
)
from src.stages import WORLD_1_STAGES

STAGE_TIME_LIMIT_SEC = 180
DIFFICULTY_KEYS = ["normal", "hard", "hyper_hard", "hyper_hard_plus"]
OG_OPTIONS = ["OFF", "OG MODE", "OG MODE+"]
MODE_OPTIONS = ["CAMPAIGN", "ENDLESS"]


class GameSession:
    """Armazena o estado mutável da partida entre fases (pontuação, índice e tempo)."""

    def __init__(self, rules: GameRules, endless: bool = False, start_stage: int = 0) -> None:
        self.rules = rules
        self.endless = endless
        self.stage_index: int = start_stage
        self.endless_level: int = start_stage + 1
        self.score: int = 0
        self.time_stop_until: int = 0
        self.stage_start_ms: int = pygame.time.get_ticks()


def _build_level_and_enemies(session: GameSession) -> tuple[Level, list[Enemy]]:
    """Constrói o cenário e instancia os inimigos com o multiplicador da dificuldade."""
    if session.endless:
        level = Level(endless_level=session.endless_level)
    else:
        stage = WORLD_1_STAGES[session.stage_index % len(WORLD_1_STAGES)]
        level = Level(stage=stage)

    enemy_speed = ENEMY_SPEED * session.rules.enemy_speed_multiplier
    enemies: list[Enemy] = []
    for col, row in level.enemy_spawns:
        enemies.append(Enemy(col, row, speed=enemy_speed))
    for col, row in level.boss_spawns:
        boss = Enemy(col, row, speed=enemy_speed)
        boss.is_boss = True
        enemies.append(boss)

    session.stage_start_ms = pygame.time.get_ticks()
    session.time_stop_until = 0
    return level, enemies


def _load_stage_into(
    session: GameSession,
    player: Player,
    bombs: list[Bomb],
    powerups: list,
    full_game_over: bool = False,
) -> tuple[Level, list[Enemy]]:
    """Limpa entidades transitórias e prepara a próxima fase ou reinício da sessão."""
    bombs.clear()
    powerups.clear()
    level, enemies = _build_level_and_enemies(session)
    player.set_spawn(*level.player_spawn)
    player.reset(full_game_over=full_game_over)
    return level, enemies


def _run_title_menu(
    screen: pygame.Surface, clock: pygame.time.Clock
) -> tuple[GameRules, bool, int] | None:
    """Renderiza o menu inicial para escolher dificuldade, OG Mode, modo e fase."""
    title_font = pygame.font.SysFont("consolas", 26, bold=True)
    item_font = pygame.font.SysFont("consolas", 18, bold=True)
    hint_font = pygame.font.SysFont("consolas", 14)

    cursor = 0
    diff_idx = 0
    og_idx = 0
    mode_idx = 0
    stage_idx = 0

    while True:
        is_endless = mode_idx == 1
        max_stage = 20 if is_endless else len(WORLD_1_STAGES)
        stage_idx %= max_stage

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    cursor = (cursor - 1) % 5
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    cursor = (cursor + 1) % 5
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    if cursor == 0:
                        diff_idx = (diff_idx - 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx - 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx - 1) % len(MODE_OPTIONS)
                    elif cursor == 3:
                        stage_idx = (stage_idx - 1) % max_stage
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                    elif cursor == 3:
                        stage_idx = (stage_idx + 1) % max_stage
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_z):
                    if cursor == 4:
                        base_rules = DIFFICULTY_PRESETS[DIFFICULTY_KEYS[diff_idx]]
                        if og_idx == 1:
                            rules = apply_og_mode(base_rules, plus=False)
                        elif og_idx == 2:
                            rules = apply_og_mode(base_rules, plus=True)
                        else:
                            rules = base_rules
                        return rules, is_endless, stage_idx
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                    elif cursor == 3:
                        stage_idx = (stage_idx + 1) % max_stage

        screen.fill(BACKGROUND_COLOR)

        title_surf = title_font.render("KUROBON'S REVENGE", True, HUD_ACCENT_COLOR)
        screen.blit(title_surf, title_surf.get_rect(center=(WIDTH // 2, 75)))

        diff_label = DIFFICULTY_PRESETS[DIFFICULTY_KEYS[diff_idx]].name
        stage_label = (
            f"LEVEL {stage_idx + 1}"
            if is_endless
            else f"{WORLD_1_STAGES[stage_idx].code} ({WORLD_1_STAGES[stage_idx].name})"
        )

        rows = [
            f"DIFFICULTY : < {diff_label} >",
            f"OG MODIFIER: < {OG_OPTIONS[og_idx]} >",
            f"GAME MODE  : < {MODE_OPTIONS[mode_idx]} >",
            f"STAGE      : < {stage_label} >",
            "[ START GAME ]",
        ]

        for i, label in enumerate(rows):
            selected = i == cursor
            prefix = "> " if selected else "  "
            color = (255, 220, 80) if selected else HUD_TEXT_COLOR
            surf = item_font.render(prefix + label, True, color)
            screen.blit(surf, surf.get_rect(center=(WIDTH // 2, 185 + i * 52)))

        hint_surf = hint_font.render(
            "SETAS: Navegar/Alterar  |  Z/ENTER: Confirmar  |  ESC no jogo: Menu",
            True,
            (150, 150, 165),
        )
        screen.blit(hint_surf, hint_surf.get_rect(center=(WIDTH // 2, HEIGHT - 35)))

        pygame.display.flip()
        clock.tick(FPS)


def main() -> None:
    """Inicializa o Pygame e executa o menu e o loop principal travado a 60 FPS."""
    pygame.init()
    is_fullscreen = False
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED)
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    hud = HUD()

    while True:
        choice = _run_title_menu(screen, clock)
        if choice is None:
            break

        rules, is_endless, start_stage = choice
        session = GameSession(rules=rules, endless=is_endless, start_stage=start_stage)

        level, enemies = _build_level_and_enemies(session)
        player = Player(*level.player_spawn, character="black", rules=rules)
        bombs: list[Bomb] = []
        powerups: list = []

        prev_ms = pygame.time.get_ticks()
        in_match = True
        while in_match:
            now = pygame.time.get_ticks()
            dt_ms = max(0, now - prev_ms)
            prev_ms = now
            time_stopped = now < session.time_stop_until

            time_left_sec: int | None = None
            if rules.has_stage_timer:
                if time_stopped:
                    session.stage_start_ms += dt_ms
                elapsed_sec = (now - session.stage_start_ms) // 1000
                time_left_sec = max(0, STAGE_TIME_LIMIT_SEC - elapsed_sec)
                if time_left_sec == 0 and not player.is_busy:
                    player.take_damage()

            # 1. Tratamento de Eventos e Controles
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        in_match = False
                    elif event.key == pygame.K_r:
                        session.stage_index = start_stage
                        session.endless_level = start_stage + 1
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=True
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
                            if not any(
                                not getattr(b, "airborne", False) and b.col == col and b.row == row
                                for b in bombs
                            ):
                                bombs.append(
                                    Bomb(
                                        col,
                                        row,
                                        player.effective_fire_range,
                                        remote=player.has_remote,
                                        rules=rules,
                                    )
                                )
                                player.idle_ms = 0
                    elif event.key == pygame.K_x and not player.is_busy and player.has_remote:
                        for bomb in bombs:
                            if bomb.remote and not bomb.exploding and not bomb.airborne:
                                bomb.detonate(level, bombs, powerups)
                                break
                    elif event.key == pygame.K_c and player.louie is not None and not player.is_busy:
                        action = player.louie.trigger_ability(
                            player.direction,
                            player=player,
                            level_grid=level.grid,
                            bombs=bombs,
                            level=level,
                        )
                        if action == "line_bomb":
                            dir_map = {
                                "down": (0, 1),
                                "up": (0, -1),
                                "left": (-1, 0),
                                "right": (1, 0),
                            }
                            vx, vy = dir_map.get(player.direction, (0, 1))
                            col = player.rect.centerx // TILE_SIZE
                            row = player.rect.centery // TILE_SIZE
                            while len(bombs) < player.max_bombs:
                                if (
                                    0 <= row < len(level.grid)
                                    and 0 <= col < len(level.grid[0])
                                    and level.grid[row][col] == TILE_FLOOR
                                    and not any(
                                        not getattr(b, "airborne", False)
                                        and b.col == col
                                        and b.row == row
                                        for b in bombs
                                    )
                                ):
                                    bombs.append(
                                        Bomb(
                                            col,
                                            row,
                                            player.effective_fire_range,
                                            remote=player.has_remote,
                                            rules=rules,
                                        )
                                    )
                                else:
                                    break
                                col += vx
                                row += vy
                    elif event.key == pygame.K_l and not player.is_busy:
                        current_variant = player.louie.variant if player.louie is not None else None
                        player.mount_louie(get_next_louie_variant(current_variant))
                    elif event.key == pygame.K_v and player.louie is not None and not player.is_busy:
                        player.dismount_louie()

            if not in_match:
                break

            # 2. Atualização de Entidades e Física
            level.update()
            player.handle_input(level.grid, bombs, dt_ms=dt_ms, level=level)
            player.update(dt_ms=dt_ms)

            if (
                player.skull_curse == "auto_bomb"
                and not player.is_busy
                and len(bombs) < player.max_bombs
            ):
                col = player.rect.centerx // TILE_SIZE
                row = player.rect.centery // TILE_SIZE
                if not any(
                    not getattr(b, "airborne", False) and b.col == col and b.row == row
                    for b in bombs
                ):
                    bombs.append(
                        Bomb(
                            col,
                            row,
                            player.effective_fire_range,
                            remote=player.has_remote,
                            rules=rules,
                        )
                    )

            for bomb in bombs:
                bomb.update(level, bombs, powerups, enemies, dt_ms=dt_ms)
            player.update_bomb_solidity(bombs)

            # 3. Coleta de Power-Ups
            if not player.is_busy:
                for powerup in powerups[:]:
                    if not powerup.destroyed and powerup.rect.collidepoint(player.rect.center):
                        powerup.apply_to(player, session)
                        powerups.remove(powerup)

            # 4. Colisões com Explosões e Inimigos
            player.check_explosion_collision(bombs)

            for enemy in enemies:
                if not time_stopped:
                    enemy.update(level.grid, bombs)
                enemy.check_explosion_collision(bombs)
                if enemy.alive and not player.is_busy and player.rect.colliderect(enemy.rect):
                    player.take_damage()

            enemies = [e for e in enemies if e.alive]

            # 5. Verificação de Derrota e Conclusão de Fase
            if not player.alive:
                if rules.reset_run_on_death or player.lives <= 0:
                    # Game Over: retorna diretamente para o menu principal
                    in_match = False
                else:
                    level, enemies = _load_stage_into(
                        session, player, bombs, powerups, full_game_over=False
                    )

            if in_match:
                if player.victory_finished:
                    if level.is_boss or level.stage_code == "1-6":
                        # Vitória contra o Boss da 1-6: retorna ao menu principal
                        in_match = False
                    elif session.endless:
                        session.endless_level += 1
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=False
                        )
                    else:
                        session.stage_index = (session.stage_index + 1) % len(WORLD_1_STAGES)
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=False
                        )
                elif not player.is_busy:
                    if level.is_boss:
                        boss_alive = any(getattr(e, "is_boss", False) and e.alive for e in enemies)
                        if not boss_alive:
                            player.start_victory()
                    else:
                        exit_rect = level.get_exit_rect()
                        if exit_rect and exit_rect.collidepoint(player.rect.center):
                            player.start_victory()

            if not in_match:
                break

            bombs = [b for b in bombs if not b.finished]

            # 6. Renderização com Câmera para Arenas Maiores que 13x11
            map_w = level.cols * TILE_SIZE
            map_h = level.rows * TILE_SIZE
            world_surface = pygame.Surface((map_w, map_h))
            world_surface.fill(BACKGROUND_COLOR)

            level.draw(world_surface)
            for powerup in powerups:
                if not powerup.destroyed:
                    powerup.draw(world_surface)
            for bomb in bombs:
                bomb.draw(world_surface)
            for powerup in powerups:
                if powerup.destroyed:
                    powerup.draw(world_surface)
            player.draw(world_surface)
            for enemy in enemies:
                enemy.draw(world_surface)

            cam_x = max(0, min(player.rect.centerx - WIDTH // 2, map_w - WIDTH))
            cam_y = max(0, min(player.rect.centery - GAME_HEIGHT // 2, map_h - GAME_HEIGHT))
            game_surface.blit(world_surface, (-cam_x, -cam_y))

            hud.draw(screen, level, player, time_left_sec)
            screen.blit(game_surface, (0, HUD_HEIGHT))

            pygame.display.flip()
            clock.tick(FPS)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()