"""Modo Lab / Sandbox para testes rápidos de fases, stats, pet e partes de boss."""

from __future__ import annotations

import sys
import pygame

from src.bomb import Bomb
from src.bosses import (
    BOSS_SPRITE_SIZE,
    BlackBomberBoss,
    DragonBoss,
    create_stage_boss,
    is_boss_stage,
)
from src.difficulty import DIFFICULTY_PRESETS, GameRules, apply_og_mode
from src.enemy import Enemy, EnemyProjectile, build_stage_enemies
from src.hud import HUD
from src.level import Level
from src.louies import get_next_louie_variant
from src.pause import PauseOverlay
from src.player import Player
from src.powerup import PowerUp
from src.settings import (
    BACKGROUND_COLOR,
    ENEMY_SPEED,
    FPS,
    GAME_HEIGHT,
    HEIGHT,
    HUD_HEIGHT,
    HUD_TEXT_COLOR,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
    WIDTH,
)
from src.stages import WORLD_1_STAGES

STAGE_TIME_LIMIT_SEC = 360
BOSS_TIME_LIMIT_SEC = 480
DOUBLE_TAP_WINDOW_MS = 450

FIGHT_SKIP_OPTIONS = [
    "NORMAL",
    "PART 1: DRAGON",
    "PART 1: DRAGON RAGE",
    "PART 2: KUROBON",
    "PART 2: KUROBON RAGE",
]

DIR_VECTORS: dict[str, tuple[int, int]] = {
    "down": (0, 1),
    "up": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}

BossEntity = DragonBoss | BlackBomberBoss


def _count_player_active_bombs(bombs: list[Bomb], player: Player) -> int:
    """Conta apenas bombas ativas pertencentes ao jogador."""
    return sum(
        1
        for b in bombs
        if not b.exploding
        and not b.finished
        and getattr(b, "owner", player) is player
    )


def _create_player_bomb(
    player: Player,
    col: int,
    row: int,
    bombs: list[Bomb],
    rules: GameRules,
) -> Bomb:
    """Cria bomba do jogador vinculando o dono e as regras da partida."""
    bomb = player.create_bomb(col, row, bombs)
    bomb.owner = player
    bomb.rules = rules
    return bomb


def _apply_lab_loadout(player: Player, cfg: dict) -> None:
    """Aplica stats, itens especiais e pet configurados no Lab usando os atributos exatos de Player."""
    player.max_bombs = max(1, int(cfg["bombs"]))
    player.fire_range = max(1, int(cfg["fire"]))
    player.speed_level = max(1, int(cfg["speed"]))

    player.bomb_pass = bool(cfg["bomb_pass"])
    player.wall_pass = bool(cfg["wall_pass"])
    player.has_remote = bool(cfg["remote"])
    player.has_piercing = bool(cfg["piercing"])
    player.has_power_bomb = bool(cfg["power_bomb"])
    player.has_jelly_bomb = bool(cfg["jelly"])
    player.has_line_bomb = bool(cfg["line_bomb"])
    player.can_kick = bool(cfg["kick"])
    player.has_power_glove = bool(cfg["power_glove"])
    player.has_boxing_glove = bool(cfg["boxing_glove"])
    player.has_heart = bool(cfg["heart"])

    if cfg["pet_enabled"]:
        variant = cfg["pet_variant"] or get_next_louie_variant(None)
        player.mount_louie(variant)
    else:
        if player.louie is not None:
            player.dismount_louie()


def _prepare_boss_skip_state(boss: BossEntity | None, arena_rect: pygame.Rect, skip_mode: str) -> None:
    """Posiciona o boss direto na parte escolhida (Parte 1 ou Parte 2 / Rage) sem quebrar outros chefes."""
    if boss is None or skip_mode == "NORMAL":
        return

    max_hp = max(1, int(getattr(boss, "max_hp", getattr(boss, "hp", 100))))
    kuro_threshold = max(1, max_hp // 2)
    kuro_rage_hits = max(kuro_threshold + 1, max_hp - 3)

    for attr, val in (
        ("battle_started", True),
        ("intro_rumbling", False),
        ("screen_blackout", False),
        ("intro_alpha", 255),
        ("hurt_frames", 0),
        ("phase_state", "active"),
        ("transition_timer", 0),
        ("fog_alpha", 0),
        ("defeat_silhouette_alpha", 0),
        ("tired_frames", 0),
        ("fake_out_timer", 0),
    ):
        if hasattr(boss, attr):
            setattr(boss, attr, val)

    if skip_mode == "PART 1: DRAGON":
        if hasattr(boss, "form"):
            boss.form = 1
        boss.hp = max_hp
    elif skip_mode == "PART 1: DRAGON RAGE":
        if hasattr(boss, "form"):
            boss.form = 1
        target_hits = min(max_hp - 1, max(3, kuro_threshold - 1))
        boss.hp = max(1, max_hp - target_hits)
    elif skip_mode in ("PART 2: KUROBON", "PART 2: KUROBON RAGE"):
        if hasattr(boss, "_switch_to_kurobon"):
            boss._switch_to_kurobon(arena_rect)
        elif hasattr(boss, "form"):
            boss.form = 2

        if skip_mode == "PART 2: KUROBON RAGE":
            boss.hp = max(1, max_hp - kuro_rage_hits)
        else:
            boss.hp = max(1, max_hp - kuro_threshold)

        if hasattr(boss, "kuro_bomb_cooldown"):
            boss.kuro_bomb_cooldown = 20


def _next_skip_mode_for_f2(boss: BossEntity | None) -> str:
    """Avança de forma cíclica entre Parte 2, Rage e Parte 1 no atalho F2."""
    current_form = getattr(boss, "form", 1)
    max_hp = max(1, int(getattr(boss, "max_hp", getattr(boss, "hp", 100))))
    hp = int(getattr(boss, "hp", max_hp))

    if current_form == 1:
        return "PART 2: KUROBON"
    if hp > max(1, max_hp // 4):
        return "PART 2: KUROBON RAGE"
    return "PART 1: DRAGON"


def _build_lab_level_and_entities(
    cfg: dict,
    boss_frames: list[pygame.Surface] | None = None,
    boss_passive_frames: list[pygame.Surface] | None = None,
) -> tuple[Level, list[Enemy], BossEntity | None]:
    """Monta a fase escolhida no Lab e prepara inimigos ou boss conforme o skip."""
    stage = WORLD_1_STAGES[cfg["stage_idx"] % len(WORLD_1_STAGES)]
    level = Level(stage=stage)

    if cfg["open_arena"]:
        for r in range(1, level.rows - 1):
            for c in range(1, level.cols - 1):
                if level.grid[r][c] == TILE_SOFT_BLOCK:
                    level.grid[r][c] = TILE_FLOOR

    rules: GameRules = cfg["rules"]
    enemies: list[Enemy] = []
    boss: BossEntity | None = None

    skip_mode = cfg["fight_skip"]
    stage_code = getattr(level, "stage_code", None) or getattr(stage, "code", None)
    has_boss_spawns = bool(getattr(level, "boss_spawns", None))
    wants_boss = (
        is_boss_stage(
            stage_code,
            is_boss_flag=bool(getattr(level, "is_boss", False)),
            has_spawns=has_boss_spawns,
        )
        or skip_mode != "NORMAL"
    )

    if wants_boss:
        inner_start_col = 1
        inner_end_col = max(inner_start_col, level.cols - 2)
        center_col = (inner_start_col + inner_end_col) // 2
        boss_row = max(1, min(level.rows - 3, level.rows // 3))
        player_row = max(boss_row + 2, min(level.rows - 2, level.rows - 3))

        for r in range(max(1, player_row - 1), min(level.rows - 1, player_row + 2)):
            for c in range(max(1, center_col - 1), min(level.cols - 1, center_col + 2)):
                if level.grid[r][c] == TILE_SOFT_BLOCK:
                    level.grid[r][c] = TILE_FLOOR

        level.player_spawn = (center_col, player_row)
        level.boss_spawns = [(center_col, boss_row)]

        boss = create_stage_boss(
            stage_code,
            center_col,
            boss_row,
            boss_frames=boss_frames,
            boss_passive_frames=boss_passive_frames,
            speed_mult=rules.enemy_speed_multiplier,
            proj_speed_mult=rules.projectile_speed_multiplier,
            hp_mult=rules.enemy_hp_multiplier,
        )

        arena_rect = pygame.Rect(
            TILE_SIZE,
            TILE_SIZE,
            max(TILE_SIZE, (level.cols - 2) * TILE_SIZE),
            max(TILE_SIZE, (level.rows - 2) * TILE_SIZE),
        )
        if hasattr(boss, "_setup_arena_and_intro"):
            boss._setup_arena_and_intro(arena_rect)
        _prepare_boss_skip_state(boss, arena_rect, skip_mode)
    else:
        enemies = build_stage_enemies(
            stage_number=cfg["stage_idx"] + 1,
            spawn_cells=level.enemy_spawns,
            speed=ENEMY_SPEED,
            speed_mult=rules.enemy_speed_multiplier,
            proj_speed_mult=rules.projectile_speed_multiplier,
            hp_mult=rules.enemy_hp_multiplier,
        )

    return level, enemies, boss


def _configure_lab_menu(
    screen: pygame.Surface,
    clock: pygame.time.Clock,
    initial_stage_idx: int = 0,
    initial_skin: str = "black",
) -> dict | None:
    """Tela de configuração rápida do Sandbox Lab."""
    title_font = pygame.font.SysFont("consolas", 24, bold=True)
    item_font = pygame.font.SysFont("consolas", 16, bold=True)
    hint_font = pygame.font.SysFont("consolas", 13)

    diff_keys = list(DIFFICULTY_PRESETS.keys())
    skins = Player.list_available_skins()
    louie_variants = ["green", "blue", "yellow", "pink", "orange", "black"]
    first_var = get_next_louie_variant(None)
    if first_var and first_var not in louie_variants:
        louie_variants.insert(0, first_var)

    cfg = {
        "stage_idx": initial_stage_idx % len(WORLD_1_STAGES),
        "open_arena": False,
        "fight_skip": FIGHT_SKIP_OPTIONS[0],
        "diff_idx": 0,
        "skin": initial_skin if initial_skin in skins else skins[0],
        "bombs": 3,
        "fire": 2,
        "speed": 2,
        "pet_enabled": True,
        "pet_variant": louie_variants[0],
        "remote": False,
        "piercing": False,
        "jelly": False,
        "power_bomb": False,
        "line_bomb": False,
        "kick": False,
        "power_glove": False,
        "boxing_glove": False,
        "bomb_pass": False,
        "wall_pass": False,
        "heart": False,
    }

    skip_idx = 0
    skin_idx = skins.index(cfg["skin"])
    pet_idx = louie_variants.index(cfg["pet_variant"])
    cursor = 0
    scroll = 0
    max_visible = 11

    while True:
        stage_obj = WORLD_1_STAGES[cfg["stage_idx"]]
        rows = [
            f"STAGE       : < {stage_obj.code} - {stage_obj.name} >",
            f"OPEN ARENA  : < {'ON' if cfg['open_arena'] else 'OFF'} >",
            f"FIGHT / SKIP: < {cfg['fight_skip']} >",
            f"DIFFICULTY  : < {DIFFICULTY_PRESETS[diff_keys[cfg['diff_idx']]].name} >",
            f"SKIN        : < {skins[skin_idx]} >",
            f"BOMBS       : < {cfg['bombs']} >",
            f"FIRE RANGE  : < {cfg['fire']} >",
            f"SPEED LV    : < {cfg['speed']} >",
            f"PET (LOUIE) : < {'ON' if cfg['pet_enabled'] else 'OFF'} >",
            f"PET VARIANT : < {louie_variants[pet_idx]} >",
            f"REMOTE      : < {'ON' if cfg['remote'] else 'OFF'} >",
            f"PIERCING    : < {'ON' if cfg['piercing'] else 'OFF'} >",
            f"JELLY BOMB  : < {'ON' if cfg['jelly'] else 'OFF'} >",
            f"POWER BOMB  : < {'ON' if cfg['power_bomb'] else 'OFF'} >",
            f"LINE BOMB   : < {'ON' if cfg['line_bomb'] else 'OFF'} >",
            f"BOMB KICK   : < {'ON' if cfg['kick'] else 'OFF'} >",
            f"POWER GLOVE : < {'ON' if cfg['power_glove'] else 'OFF'} >",
            f"BOX GLOVE   : < {'ON' if cfg['boxing_glove'] else 'OFF'} >",
            f"BOMB PASS   : < {'ON' if cfg['bomb_pass'] else 'OFF'} >",
            f"WALL PASS   : < {'ON' if cfg['wall_pass'] else 'OFF'} >",
            f"HEART       : < {'ON' if cfg['heart'] else 'OFF'} >",
            "[ LAUNCH SANDBOX ]",
        ]

        if cursor < scroll:
            scroll = cursor
        elif cursor >= scroll + max_visible:
            scroll = cursor - max_visible + 1

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None
                elif event.key in (pygame.K_UP, pygame.K_w):
                    cursor = (cursor - 1) % len(rows)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    cursor = (cursor + 1) % len(rows)
                elif event.key in (
                    pygame.K_LEFT,
                    pygame.K_a,
                    pygame.K_RIGHT,
                    pygame.K_d,
                    pygame.K_RETURN,
                    pygame.K_SPACE,
                    pygame.K_z,
                ):
                    delta = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                    if cursor == len(rows) - 1 and event.key in (
                        pygame.K_RETURN,
                        pygame.K_SPACE,
                        pygame.K_z,
                    ):
                        cfg["skin"] = skins[skin_idx]
                        cfg["pet_variant"] = louie_variants[pet_idx]
                        cfg["rules"] = apply_og_mode(
                            DIFFICULTY_PRESETS[diff_keys[cfg["diff_idx"]]], plus=False
                        )
                        return cfg
                    elif cursor == 0:
                        cfg["stage_idx"] = (cfg["stage_idx"] + delta) % len(WORLD_1_STAGES)
                    elif cursor == 1:
                        cfg["open_arena"] = not cfg["open_arena"]
                    elif cursor == 2:
                        skip_idx = (skip_idx + delta) % len(FIGHT_SKIP_OPTIONS)
                        cfg["fight_skip"] = FIGHT_SKIP_OPTIONS[skip_idx]
                    elif cursor == 3:
                        cfg["diff_idx"] = (cfg["diff_idx"] + delta) % len(diff_keys)
                    elif cursor == 4:
                        skin_idx = (skin_idx + delta) % len(skins)
                    elif cursor == 5:
                        cfg["bombs"] = max(1, min(10, cfg["bombs"] + delta))
                    elif cursor == 6:
                        cfg["fire"] = max(1, min(9, cfg["fire"] + delta))
                    elif cursor == 7:
                        cfg["speed"] = max(1, min(9, cfg["speed"] + delta))
                    elif cursor == 8:
                        cfg["pet_enabled"] = not cfg["pet_enabled"]
                    elif cursor == 9:
                        pet_idx = (pet_idx + delta) % len(louie_variants)
                    elif cursor == 10:
                        cfg["remote"] = not cfg["remote"]
                    elif cursor == 11:
                        cfg["piercing"] = not cfg["piercing"]
                    elif cursor == 12:
                        cfg["jelly"] = not cfg["jelly"]
                    elif cursor == 13:
                        cfg["power_bomb"] = not cfg["power_bomb"]
                    elif cursor == 14:
                        cfg["line_bomb"] = not cfg["line_bomb"]
                    elif cursor == 15:
                        cfg["kick"] = not cfg["kick"]
                    elif cursor == 16:
                        cfg["power_glove"] = not cfg["power_glove"]
                    elif cursor == 17:
                        cfg["boxing_glove"] = not cfg["boxing_glove"]
                    elif cursor == 18:
                        cfg["bomb_pass"] = not cfg["bomb_pass"]
                    elif cursor == 19:
                        cfg["wall_pass"] = not cfg["wall_pass"]
                    elif cursor == 20:
                        cfg["heart"] = not cfg["heart"]

        screen.fill(BACKGROUND_COLOR)
        title_surf = title_font.render("SANDBOX LAB", True, (255, 195, 55))
        screen.blit(title_surf, title_surf.get_rect(center=(WIDTH // 2, 46)))

        visible_slice = rows[scroll : scroll + max_visible]
        for idx_offset, label in enumerate(visible_slice):
            real_idx = scroll + idx_offset
            selected = real_idx == cursor
            prefix = "> " if selected else "  "
            color = (255, 225, 95) if selected else HUD_TEXT_COLOR
            surf = item_font.render(prefix + label, True, color)
            screen.blit(surf, surf.get_rect(center=(WIDTH // 2, 102 + idx_offset * 34)))

        hint_surf = hint_font.render(
            "UP/DOWN: Select  |  LEFT/RIGHT: Adjust  |  Z/ENTER: Toggle/Start  |  ESC: Back",
            True,
            (150, 150, 168),
        )
        screen.blit(hint_surf, hint_surf.get_rect(center=(WIDTH // 2, HEIGHT - 26)))

        pygame.display.flip()
        clock.tick(FPS)


def run_sandbox_lab(
    screen: pygame.Surface,
    clock: pygame.time.Clock,
    boss_frames: list[pygame.Surface] | None = None,
    boss_passive_frames: list[pygame.Surface] | None = None,
    initial_stage_idx: int = 0,
    initial_skin: str = "black",
) -> None:
    """Executa o menu de configuração e o loop do modo Sandbox Lab."""
    cfg = _configure_lab_menu(
        screen,
        clock,
        initial_stage_idx=initial_stage_idx,
        initial_skin=initial_skin,
    )
    if cfg is None:
        return

    rules: GameRules = cfg["rules"]
    level, enemies, boss = _build_lab_level_and_entities(
        cfg,
        boss_frames=boss_frames,
        boss_passive_frames=boss_passive_frames,
    )
    player = Player(*level.player_spawn, character=cfg["skin"], rules=rules)
    _apply_lab_loadout(player, cfg)

    bombs: list[Bomb] = []
    powerups: list[PowerUp] = []
    enemy_projectiles: list[EnemyProjectile] = []
    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    hud = HUD()
    pause_overlay = PauseOverlay(scale=2)
    pause_overlay.resume()

    stage_start_ms = pygame.time.get_ticks()
    last_bomb_tap_ms = 0
    last_bomb_cell: tuple[int, int] | None = None
    prev_ms = pygame.time.get_ticks()

    while True:
        now = pygame.time.get_ticks()
        dt_ms = max(0, now - prev_ms)
        prev_ms = now

        if pause_overlay.paused:
            stage_start_ms += dt_ms

        time_left_sec: int | None = None
        if rules.has_stage_timer:
            elapsed_sec = (now - stage_start_ms) // 1000
            limit_sec = (
                BOSS_TIME_LIMIT_SEC if (level.is_boss or boss is not None) else STAGE_TIME_LIMIT_SEC
            )
            time_left_sec = max(0, limit_sec - elapsed_sec)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return
                elif event.key in (pygame.K_p, pygame.K_RETURN, pygame.K_PAUSE):
                    if player.alive and not player.victory_finished:
                        pause_overlay.toggle()
                elif event.key == pygame.K_r:
                    pause_overlay.resume()
                    level, enemies, boss = _build_lab_level_and_entities(
                        cfg,
                        boss_frames=boss_frames,
                        boss_passive_frames=boss_passive_frames,
                    )
                    player.set_spawn(*level.player_spawn)
                    player.reset(full_game_over=True)
                    _apply_lab_loadout(player, cfg)
                    bombs.clear()
                    powerups.clear()
                    enemy_projectiles.clear()
                    stage_start_ms = pygame.time.get_ticks()
                elif event.key == pygame.K_F1:
                    if player.louie is not None:
                        player.dismount_louie()
                    else:
                        player.mount_louie(get_next_louie_variant(None))
                elif event.key == pygame.K_F2 and boss is not None:
                    arena_rect = pygame.Rect(
                        TILE_SIZE,
                        TILE_SIZE,
                        max(TILE_SIZE, (level.cols - 2) * TILE_SIZE),
                        max(TILE_SIZE, (level.rows - 2) * TILE_SIZE),
                    )
                    next_mode = _next_skip_mode_for_f2(boss)
                    cfg["fight_skip"] = next_mode
                    _prepare_boss_skip_state(boss, arena_rect, next_mode)
                    enemy_projectiles.clear()
                elif event.key == pygame.K_F3:
                    if boss is not None and boss.alive:
                        boss.take_damage(1)
                    elif enemies:
                        enemies[0].alive = False
                elif not pause_overlay.paused:
                    if event.key == pygame.K_z and not player.is_busy:
                        if not player.try_power_glove_action(bombs, level):
                            col = player.rect.centerx // TILE_SIZE
                            row = player.rect.centery // TILE_SIZE
                            active_bombs = _count_player_active_bombs(bombs, player)
                            bomb_here = any(
                                not b.exploding
                                and not b.finished
                                and not getattr(b, "in_flight", False)
                                and (b.col, b.row) == (col, row)
                                for b in bombs
                            )
                            if (
                                player.has_line_bomb
                                and bomb_here
                                and last_bomb_cell == (col, row)
                                and (now - last_bomb_tap_ms) <= DOUBLE_TAP_WINDOW_MS
                            ):
                                vx, vy = DIR_VECTORS.get(player.direction, (0, 1))
                                cur_c, cur_r = col + vx, row + vy
                                while _count_player_active_bombs(bombs, player) < player.max_bombs:
                                    if (
                                        0 <= cur_r < len(level.grid)
                                        and 0 <= cur_c < len(level.grid[0])
                                        and level.grid[cur_r][cur_c] == TILE_FLOOR
                                    ):
                                        bombs.append(
                                            _create_player_bomb(player, cur_c, cur_r, bombs, rules)
                                        )
                                        cur_c += vx
                                        cur_r += vy
                                    else:
                                        break
                                last_bomb_tap_ms = 0
                            elif active_bombs < player.max_bombs and not bomb_here:
                                bombs.append(_create_player_bomb(player, col, row, bombs, rules))
                                player.idle_ms = 0
                                last_bomb_tap_ms = now
                                last_bomb_cell = (col, row)
                    elif event.key == pygame.K_x and not player.is_busy and player.has_remote:
                        for bomb in bombs:
                            if (
                                getattr(bomb, "owner", player) is player
                                and bomb.remote
                                and not bomb.exploding
                                and not bomb.finished
                                and not getattr(bomb, "in_flight", False)
                            ):
                                bomb.detonate(level, bombs, powerups)
                                break
                    elif event.key == pygame.K_c and player.louie is not None and not player.is_busy:
                        player.louie.trigger_ability(
                            player.direction,
                            player=player,
                            level_grid=level.grid,
                            bombs=bombs,
                            level=level,
                        )
                    elif event.key == pygame.K_v and not player.is_busy:
                        player.try_boxing_glove_action(bombs, level)
                    elif event.key == pygame.K_l and not player.is_busy and rules.allow_pets:
                        cur_v = player.louie.variant if player.louie is not None else None
                        player.mount_louie(get_next_louie_variant(cur_v))
                    elif event.key == pygame.K_k and player.louie is not None and not player.is_busy:
                        player.dismount_louie()

        if pause_overlay.paused:
            pause_overlay.update()
        else:
            level.update()
            player.handle_input(level.grid, bombs, dt_ms=dt_ms, level=level)
            player.update(dt_ms=dt_ms)

            for bomb in bombs:
                bomb.update(level, bombs, powerups, enemies, dt_ms=dt_ms)
            player.update_bomb_solidity(bombs)

            for powerup in powerups[:]:
                if not powerup.destroyed and powerup.rect.collidepoint(player.rect.center):
                    powerup.apply_to(player, None)
                    powerups.remove(powerup)

            player.check_explosion_collision(bombs)

            for enemy in enemies:
                enemy.update(level.grid, bombs, player=player, projectiles=enemy_projectiles)
                enemy.check_explosion_collision(bombs)
                if enemy.alive and not player.is_busy and player.rect.colliderect(enemy.rect):
                    player.take_damage()
            enemies = [e for e in enemies if e.alive]

            if boss is not None and boss.alive:
                arena_rect = pygame.Rect(
                    TILE_SIZE,
                    TILE_SIZE,
                    max(TILE_SIZE, (level.cols - 2) * TILE_SIZE),
                    max(TILE_SIZE, (level.rows - 2) * TILE_SIZE),
                )
                boss.update(
                    arena_rect,
                    player=player,
                    projectiles=enemy_projectiles,
                    level=level,
                    bombs=bombs,
                    powerups=powerups,
                )
                boss.check_explosion_collision(bombs)
                if boss.alive and not player.is_busy and player.rect.colliderect(boss.rect):
                    player.take_damage()

            for proj in enemy_projectiles:
                if not proj.active:
                    continue
                proj.update(level.grid)
                if proj.active and not player.is_busy and player.rect.colliderect(proj.rect):
                    player.take_damage()
                    proj.active = False
            enemy_projectiles = [p for p in enemy_projectiles if p.active]

            if not player.alive:
                player.set_spawn(*level.player_spawn)
                player.reset(full_game_over=False)
                _apply_lab_loadout(player, cfg)
                bombs.clear()
                enemy_projectiles.clear()

            bombs = [b for b in bombs if not b.finished]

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
        if boss is not None and boss.alive:
            boss.draw(world_surface)
        for proj in enemy_projectiles:
            proj.draw(world_surface)

        game_surface.fill(BACKGROUND_COLOR)
        cam_x = (
            -((WIDTH - map_w) // 2)
            if map_w < WIDTH
            else max(0, min(player.rect.centerx - WIDTH // 2, map_w - WIDTH))
        )
        cam_y = (
            -((GAME_HEIGHT - map_h) // 2)
            if map_h < GAME_HEIGHT
            else max(0, min(player.rect.centery - GAME_HEIGHT // 2, map_h - GAME_HEIGHT))
        )
        game_surface.blit(world_surface, (-cam_x, -cam_y))

        hud.draw(screen, level, player, time_left_sec)
        screen.blit(game_surface, (0, HUD_HEIGHT))
        pause_overlay.draw(screen)

        pygame.display.flip()
        clock.tick(FPS)