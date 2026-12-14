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
from src.powerup import ITEM_CATALOG, PowerUp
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
    TILE_HARD_WALL,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
    TITLE,
    WIDTH,
)
from src.stages import WORLD_1_STAGES

STAGE_TIME_LIMIT_SEC = 180
DOUBLE_TAP_WINDOW_MS = 450
DIFFICULTY_KEYS = ["normal", "hard", "hyper_hard", "hyper_hard_plus"]
OG_OPTIONS = ["OFF", "OG MODE", "OG MODE+"]
MODE_OPTIONS = ["CAMPAIGN", "ENDLESS", "ITEM TEST"]

DIR_VECTORS: dict[str, tuple[int, int]] = {
    "down": (0, 1),
    "up": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


class GameSession:
    """Armazena o estado mutável da partida entre fases (pontuação, índice e tempo)."""

    def __init__(self, rules: GameRules, mode: str = "CAMPAIGN", start_stage: int = 0) -> None:
        self.rules = rules
        self.mode = mode
        self.endless = mode == "ENDLESS"
        self.item_test = mode == "ITEM TEST"
        self.stage_index: int = start_stage
        self.endless_level: int = start_stage + 1
        self.score: int = 0
        self.time_stop_until: int = 0
        self.stage_start_ms: int = pygame.time.get_ticks()


def _populate_item_test_arena(level: Level) -> list[PowerUp]:
    """Monta uma arena aberta com todos os itens do catálogo para testes."""
    rows = len(level.grid)
    cols = len(level.grid[0])

    # Abre toda a área interna da arena para facilitar testes de movimento e alcance
    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            level.grid[r][c] = TILE_FLOOR

    # Coloca uma fileira vertical de blocos destrutíveis à direita para testar Bomba Perfurante
    wall_col = max(3, cols - 3)
    for r in range(2, rows - 2):
        level.grid[r][wall_col] = TILE_SOFT_BLOCK

    level.player_spawn = (1, 1)
    level.exit_pos = (cols - 2, rows - 2)
    level.enemy_spawns = []
    level.boss_spawns = []

    # Distribui todos os itens do catálogo nas colunas 3 a wall_col - 2
    test_powerups: list[PowerUp] = []
    item_ids = list(ITEM_CATALOG.keys())

    cur_col = 3
    cur_row = 1
    max_col = max(3, wall_col - 2)

    for item_id in item_ids:
        if cur_row >= rows - 1:
            break
        test_powerups.append(PowerUp(cur_col, cur_row, item_id=item_id))
        cur_col += 1
        if cur_col > max_col:
            cur_col = 3
            cur_row += 1

    return test_powerups


def _build_level_and_enemies(session: GameSession) -> tuple[Level, list[Enemy], list[PowerUp]]:
    """Constrói o cenário, inimigos e eventuais itens iniciais da fase."""
    if session.item_test:
        level = Level(stage=WORLD_1_STAGES[0])
        test_powerups = _populate_item_test_arena(level)
        session.stage_start_ms = pygame.time.get_ticks()
        session.time_stop_until = 0
        return level, [], test_powerups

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
    return level, enemies, []


def _load_stage_into(
    session: GameSession,
    player: Player,
    bombs: list[Bomb],
    powerups: list[PowerUp],
    full_game_over: bool = False,
) -> tuple[Level, list[Enemy]]:
    """Limpa entidades transitórias e prepara a próxima fase ou reinício da sessão."""
    bombs.clear()
    powerups.clear()
    level, enemies, initial_powerups = _build_level_and_enemies(session)
    powerups.extend(initial_powerups)
    player.set_spawn(*level.player_spawn)
    player.reset(full_game_over=full_game_over)
    return level, enemies


def _spawn_line_bombs(
    player: Player,
    level: Level,
    bombs: list[Bomb],
    rules: GameRules,
    start_col: int,
    start_row: int,
) -> None:
    """Posiciona todas as bombas disponíveis em linha reta na direção do jogador."""
    vx, vy = DIR_VECTORS.get(player.direction, (0, 1))
    col, row = start_col, start_row

    while sum(1 for b in bombs if not b.exploding) < player.max_bombs:
        if (
            0 <= row < len(level.grid)
            and 0 <= col < len(level.grid[0])
            and level.grid[row][col] == TILE_FLOOR
            and not any(
                not b.exploding
                and not getattr(b, "in_flight", False)
                and (b.col, b.row) == (col, row)
                for b in bombs
            )
        ):
            bomb = player.create_bomb(col, row, bombs)
            bomb.rules = rules
            bombs.append(bomb)
        else:
            break
        col += vx
        row += vy


def _run_title_menu(
    screen: pygame.Surface, clock: pygame.time.Clock
) -> tuple[GameRules, str, int] | None:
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
        selected_mode = MODE_OPTIONS[mode_idx]
        is_endless = selected_mode == "ENDLESS"
        is_item_test = selected_mode == "ITEM TEST"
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
                    elif cursor == 3 and not is_item_test:
                        stage_idx = (stage_idx - 1) % max_stage
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                    elif cursor == 3 and not is_item_test:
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
                        return rules, selected_mode, stage_idx
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                    elif cursor == 3 and not is_item_test:
                        stage_idx = (stage_idx + 1) % max_stage

        screen.fill(BACKGROUND_COLOR)

        title_surf = title_font.render("KUROBON'S REVENGE", True, HUD_ACCENT_COLOR)
        screen.blit(title_surf, title_surf.get_rect(center=(WIDTH // 2, 75)))

        diff_label = DIFFICULTY_PRESETS[DIFFICULTY_KEYS[diff_idx]].name
        if is_item_test:
            stage_label = "ALL ITEMS ARENA"
        elif is_endless:
            stage_label = f"LEVEL {stage_idx + 1}"
        else:
            stage_label = f"{WORLD_1_STAGES[stage_idx].code} ({WORLD_1_STAGES[stage_idx].name})"

        rows = [
            f"DIFFICULTY : < {diff_label} >",
            f"OG MODIFIER: < {OG_OPTIONS[og_idx]} >",
            f"GAME MODE  : < {selected_mode} >",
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

    # Pré-carrega os sprites de bombas e explosões para evitar engasgo na 1ª bomba
    Bomb.preload_assets()

    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    hud = HUD()

    while True:
        choice = _run_title_menu(screen, clock)
        if choice is None:
            break

        rules, selected_mode, start_stage = choice
        session = GameSession(rules=rules, mode=selected_mode, start_stage=start_stage)

        level, enemies, initial_powerups = _build_level_and_enemies(session)
        player = Player(*level.player_spawn, character="black", rules=rules)
        bombs: list[Bomb] = []
        powerups: list[PowerUp] = list(initial_powerups)

        # Controle de duplo clique em Z para o item Line Bomb
        last_bomb_tap_ms = 0
        last_bomb_cell: tuple[int, int] | None = None

        prev_ms = pygame.time.get_ticks()
        in_match = True
        while in_match:
            now = pygame.time.get_ticks()
            dt_ms = max(0, now - prev_ms)
            prev_ms = now
            time_stopped = now < session.time_stop_until

            time_left_sec: int | None = None
            if rules.has_stage_timer and not session.item_test:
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
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                    elif event.key == pygame.K_f:
                        is_fullscreen = not is_fullscreen
                        display_flags = (
                            pygame.FULLSCREEN | pygame.SCALED
                            if is_fullscreen
                            else pygame.RESIZABLE | pygame.SCALED
                        )
                        screen = pygame.display.set_mode((WIDTH, HEIGHT), display_flags)
                    elif event.key == pygame.K_z and not player.is_busy:
                        # Tenta usar a Luva Azul (arremessar ou agarrar) antes de plantar bomba
                        if not player.try_power_glove_action(bombs, level):
                            col = player.rect.centerx // TILE_SIZE
                            row = player.rect.centery // TILE_SIZE
                            active_bombs = sum(1 for b in bombs if not b.exploding)
                            bomb_here = any(
                                not b.exploding
                                and not getattr(b, "in_flight", False)
                                and (b.col, b.row) == (col, row)
                                for b in bombs
                            )

                            # Segundo clique rápido em Z dispara a Line Bomb na direção atual
                            if (
                                player.has_line_bomb
                                and bomb_here
                                and last_bomb_cell == (col, row)
                                and (now - last_bomb_tap_ms) <= DOUBLE_TAP_WINDOW_MS
                            ):
                                vx, vy = DIR_VECTORS.get(player.direction, (0, 1))
                                _spawn_line_bombs(player, level, bombs, rules, col + vx, row + vy)
                                last_bomb_tap_ms = 0
                            elif active_bombs < player.max_bombs and not bomb_here:
                                bomb = player.create_bomb(col, row, bombs)
                                bomb.rules = rules
                                bombs.append(bomb)
                                player.idle_ms = 0
                                last_bomb_tap_ms = now
                                last_bomb_cell = (col, row)
                    elif event.key == pygame.K_x and not player.is_busy and player.has_remote:
                        for bomb in bombs:
                            if (
                                bomb.remote
                                and not bomb.exploding
                                and not getattr(bomb, "in_flight", False)
                            ):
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
                            col = player.rect.centerx // TILE_SIZE
                            row = player.rect.centery // TILE_SIZE
                            _spawn_line_bombs(player, level, bombs, rules, col, row)
                    elif event.key == pygame.K_v and not player.is_busy:
                        # Luva Vermelha: soca bomba 1 tile à frente do jogador
                        player.try_boxing_glove_action(bombs, level)
                    elif event.key == pygame.K_l and not player.is_busy:
                        current_variant = player.louie.variant if player.louie is not None else None
                        player.mount_louie(get_next_louie_variant(current_variant))
                    elif event.key == pygame.K_k and player.louie is not None and not player.is_busy:
                        player.dismount_louie()

            if not in_match:
                break

            # 2. Atualização de Entidades e Física
            level.update()
            player.handle_input(level.grid, bombs, dt_ms=dt_ms, level=level)
            player.update(dt_ms=dt_ms)

            # Maldição da caveira que planta bombas automaticamente
            if (
                player.skull_curse == "auto_bomb"
                and not player.is_busy
                and sum(1 for b in bombs if not b.exploding) < player.max_bombs
            ):
                col = player.rect.centerx // TILE_SIZE
                row = player.rect.centery // TILE_SIZE
                if not any(
                    not b.exploding
                    and not getattr(b, "in_flight", False)
                    and (b.col, b.row) == (col, row)
                    for b in bombs
                ):
                    bomb = player.create_bomb(col, row, bombs)
                    bomb.rules = rules
                    bombs.append(bomb)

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
                    in_match = False
                else:
                    level, enemies = _load_stage_into(
                        session, player, bombs, powerups, full_game_over=False
                    )
                    last_bomb_tap_ms = 0
                    last_bomb_cell = None

            if in_match:
                if player.victory_finished:
                    if session.item_test:
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=False
                        )
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                    elif level.is_boss or level.stage_code == "1-6":
                        in_match = False
                    elif session.endless:
                        session.endless_level += 1
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=False
                        )
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                    else:
                        session.stage_index = (session.stage_index + 1) % len(WORLD_1_STAGES)
                        level, enemies = _load_stage_into(
                            session, player, bombs, powerups, full_game_over=False
                        )
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                elif not player.is_busy and not session.item_test:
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