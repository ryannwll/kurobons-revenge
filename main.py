"""Ponto de entrada, menu de seleção e loop principal de Kurobon's Revenge."""

import os
import sys
import pygame

from src.audio import AUDIO
from src.bomb import Bomb
from src.bosses import BOSS_SPRITE_SIZE, create_stage_boss
from src.difficulty import DIFFICULTY_PRESETS, GameRules, apply_og_mode
from src.enemy import Enemy, EnemyProjectile, build_stage_enemies
from src.hud import HUD
from src.level import Level
from src.ally import AllyEntity, AllyTracker, DEFAULT_ALLIES, create_default_ally_tracker
from src.louies import get_next_louie_variant
from src.pause import PauseOverlay
from src.player import Player
from src.powerup import ITEM_CATALOG, PowerUp
from src.sandbox_lab import run_sandbox_lab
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
    TITLE,
    WIDTH,
)
from src.stages import WORLD_1_STAGES

STAGE_TIME_LIMIT_SEC = 360
BOSS_TIME_LIMIT_SEC = 480
DOUBLE_TAP_WINDOW_MS = 450
FADE_OUT_MS = 280
FADE_IN_MS = 280
DIFFICULTY_KEYS = [
    "normal",
    "hard",
    "hyper_hard",
    "hyper_hard_plus",
    "nightmare",
    "true_nightmare",
]
OG_OPTIONS = ["OFF", "OG MODE", "OG MODE+"]
MODE_OPTIONS = ["CAMPAIGN", "ENDLESS", "ITEM TEST", "LAB"]

DIR_VECTORS: dict[str, tuple[int, int]] = {
    "down": (0, 1),
    "up": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _count_player_active_bombs(bombs: list[Bomb], player: Player) -> int:
    """Conta apenas bombas ativas que pertencem ao jogador (ignora bombas do boss)."""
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
    """Cria uma bomba associada ao jogador e aplica as regras da partida."""
    bomb = player.create_bomb(col, row, bombs)
    bomb.owner = player
    bomb.rules = rules
    return bomb


def _load_boss_sprite_frames(target_size: int) -> tuple[list[pygame.Surface], list[pygame.Surface]]:
    """Carrega os 3 quadros de boss_dragon.png e cria a versão passiva/vulnerável."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base_dir, "assets", "sprites", "boss", "boss_dragon.png"),
        os.path.join(base_dir, "assets", "sprites", "boss_dragon.png"),
        os.path.join(base_dir, "boss_dragon.png"),
    ]
    sprite_path = next((p for p in candidates if os.path.isfile(p)), None)
    if sprite_path is None:
        print("AVISO: boss_dragon.png não encontrado em:", candidates)
        return [], []

    sheet = pygame.image.load(sprite_path).convert_alpha()
    w, h = sheet.get_size()
    if w <= 0 or h <= 0:
        return [], []

    frame_count = 3 if w >= h * 2 else 1
    frame_w = w // frame_count
    active_frames: list[pygame.Surface] = []
    passive_frames: list[pygame.Surface] = []

    for i in range(frame_count):
        src_rect = pygame.Rect(i * frame_w, 0, frame_w, h)
        sub = sheet.subsurface(src_rect).copy()
        scaled = pygame.transform.scale(sub, (target_size, target_size))
        active_frames.append(scaled)

        tinted = scaled.copy()
        tinted.fill((150, 175, 210, 255), special_flags=pygame.BLEND_RGBA_MULT)
        passive_frames.append(tinted)

    if frame_count == 3:
        order = (0, 1, 2, 1)
        active_frames = [active_frames[i] for i in order]
        passive_frames = [passive_frames[i] for i in order]

    return active_frames, passive_frames


def _load_logo_surface(max_width: int = 180) -> pygame.Surface | None:
    """Carrega assets/branding/logo_kr.png (se existir) e redimensiona mantendo proporção."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base_dir, "assets", "branding", "logo_kr.png"),
        os.path.join(base_dir, "assets", "logo_kr.png"),
    ]
    path = next((p for p in candidates if os.path.isfile(p)), None)
    if path is None:
        return None
    try:
        surf = pygame.image.load(path).convert_alpha()
        w, h = surf.get_size()
        if w > max_width and w > 0:
            new_h = max(1, int(h * (max_width / w)))
            surf = pygame.transform.smoothscale(surf, (max_width, new_h))
        return surf
    except Exception as exc:
        print(f"[UI] falha ao carregar logo ({path}): {exc}")
        return None


class GameSession:
    """Armazena o estado mutável da partida entre fases (pontuação, índice, boss e tempo)."""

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
        self.boss = None
        self.enemy_projectiles: list[EnemyProjectile] = []
        self.subroom_banner_until: int = 0
        self.subroom_banner_text: str = ""
        self.visited_subrooms: set[str] = set()
        self.checkpoint_room: str | None = None
        self.good_ending_allies: int = 0


def _get_arena_rect(level: Level) -> pygame.Rect:
    """Retorna a área jogável interna da arena para movimentação do boss."""
    inner_w = max(TILE_SIZE, (level.cols - 2) * TILE_SIZE)
    inner_h = max(TILE_SIZE, (level.rows - 2) * TILE_SIZE)
    return pygame.Rect(TILE_SIZE, TILE_SIZE, inner_w, inner_h)


def _apply_boss_battle_spawns(level: Level) -> tuple[int, int]:
    """Define o posicionamento fixo de boss battle: boss em cima no centro e player embaixo no centro."""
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
    return center_col, boss_row


def _populate_item_test_arena(level: Level) -> list[PowerUp]:
    """Monta uma arena aberta com todos os itens do catálogo para testes."""
    rows = len(level.grid)
    cols = len(level.grid[0])

    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            level.grid[r][c] = TILE_FLOOR

    wall_col = max(3, cols - 3)
    for r in range(2, rows - 2):
        level.grid[r][wall_col] = TILE_SOFT_BLOCK

    level.player_spawn = (1, 1)
    level.exit_pos = (cols - 2, rows - 2)
    level.enemy_spawns = []
    level.boss_spawns = []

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


def _resolve_difficulty_key(rules: GameRules) -> str:
    raw = getattr(rules, "key", None) or rules.name
    return raw.strip().lower().replace(" ", "_").replace("-", "_")


def _sync_stage_music(
    level: Level,
    session: GameSession,
    force_restart: bool = False,
) -> None:
    """Atualiza a OST conforme fase, mundo ou boss (sub-sala mantém a música da fase)."""
    if level.is_subroom:
        return
    is_boss = bool(level.is_boss or level.stage_code == "1-6" or session.boss is not None)
    if hasattr(AUDIO, "play_stage_music"):
        AUDIO.play_stage_music(
            stage_code=level.stage_code,
            is_boss=is_boss,
            force_restart=force_restart,
        )
    else:
        AUDIO.play_music("stage", force_restart=force_restart)


def _build_level_and_enemies(
    session: GameSession,
    boss_frames: list[pygame.Surface] | None = None,
    boss_passive_frames: list[pygame.Surface] | None = None,
) -> tuple[Level, list[Enemy], list[PowerUp]]:
    """Constrói o cenário, inimigos comuns, boss (se houver) e itens iniciais da fase."""
    session.enemy_projectiles.clear()
    session.boss = None
    diff_key = _resolve_difficulty_key(session.rules)

    if session.item_test:
        level = Level(stage=WORLD_1_STAGES[0], difficulty=diff_key)
        test_powerups = _populate_item_test_arena(level)
        session.stage_start_ms = pygame.time.get_ticks()
        session.time_stop_until = 0
        return level, [], test_powerups

    if session.endless:
        level = Level(endless_level=session.endless_level, difficulty=diff_key)
    else:
        stage = WORLD_1_STAGES[session.stage_index % len(WORLD_1_STAGES)]
        level = Level(stage=stage, difficulty=diff_key)

    enemies: list[Enemy] = []

    is_boss_stage = bool(level.is_boss or level.stage_code == "1-6" or level.boss_spawns)
    if is_boss_stage:
        boss_col, boss_row = _apply_boss_battle_spawns(level)
        session.boss = create_stage_boss(
            level.stage_code,
            boss_col,
            boss_row,
            boss_frames=boss_frames,
            boss_passive_frames=boss_passive_frames,
            speed_mult=session.rules.enemy_speed_multiplier,
            proj_speed_mult=session.rules.projectile_speed_multiplier,
            hp_mult=session.rules.enemy_hp_multiplier,
        )
    else:
        stage_num = session.endless_level if session.endless else (session.stage_index + 1)
        enemies = build_stage_enemies(
            stage_number=stage_num,
            spawn_cells=level.enemy_spawns,
            speed=ENEMY_SPEED,
            speed_mult=session.rules.enemy_speed_multiplier,
            proj_speed_mult=session.rules.projectile_speed_multiplier,
            hp_mult=session.rules.enemy_hp_multiplier,
        )

    session.stage_start_ms = pygame.time.get_ticks()
    session.time_stop_until = 0
    return level, enemies, []


def _load_stage_into(
    session: GameSession,
    player: Player,
    bombs: list[Bomb],
    powerups: list[PowerUp],
    full_game_over: bool = False,
    boss_frames: list[pygame.Surface] | None = None,
    boss_passive_frames: list[pygame.Surface] | None = None,
) -> tuple[Level, list[Enemy]]:
    """Limpa entidades transitórias e prepara a próxima fase ou reinício da sessão."""
    bombs.clear()
    powerups.clear()
    level, enemies, initial_powerups = _build_level_and_enemies(
        session,
        boss_frames=boss_frames,
        boss_passive_frames=boss_passive_frames,
    )
    powerups.extend(initial_powerups)
    player.set_spawn(*level.player_spawn)
    player.reset(full_game_over=full_game_over)
    _sync_stage_music(level, session, force_restart=True)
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

    while _count_player_active_bombs(bombs, player) < player.max_bombs:
        if (
            0 <= row < len(level.grid)
            and 0 <= col < len(level.grid[0])
            and level.grid[row][col] == TILE_FLOOR
            and not any(
                not b.exploding
                and not b.finished
                and not getattr(b, "in_flight", False)
                and (b.col, b.row) == (col, row)
                for b in bombs
            )
        ):
            bomb = _create_player_bomb(player, col, row, bombs, rules)
            bombs.append(bomb)
            AUDIO.play_sfx("bomb_place", cooldown_ms=50)
        else:
            break
        col += vx
        row += vy


def _run_title_menu(
    screen: pygame.Surface, clock: pygame.time.Clock
) -> tuple[GameRules, str, int, str] | None:
    """Renderiza o menu inicial para escolher dificuldade, OG Mode, modo, fase e skin."""
    title_font = pygame.font.SysFont("consolas", 26, bold=True)
    item_font = pygame.font.SysFont("consolas", 18, bold=True)
    hint_font = pygame.font.SysFont("consolas", 14)
    logo_surf = _load_logo_surface(max_width=160)

    skins = Player.list_available_skins()
    cursor = 0
    diff_idx = 0
    og_idx = 0
    mode_idx = 0
    stage_idx = 0
    skin_idx = skins.index("black") if "black" in skins else 0

    AUDIO.play_music("menu")

    while True:
        skins = Player.list_available_skins()
        skin_idx %= len(skins)

        selected_mode = MODE_OPTIONS[mode_idx]
        is_endless = selected_mode == "ENDLESS"
        is_item_test = selected_mode == "ITEM TEST"
        max_stage = 20 if is_endless else len(WORLD_1_STAGES)
        stage_idx %= max_stage

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_m:
                    AUDIO.toggle_mute()
                elif event.key in (pygame.K_UP, pygame.K_w):
                    cursor = (cursor - 1) % 6
                    AUDIO.play_sfx("menu_move")
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    cursor = (cursor + 1) % 6
                    AUDIO.play_sfx("menu_move")
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    if cursor == 0:
                        diff_idx = (diff_idx - 1) % len(DIFFICULTY_KEYS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 1:
                        og_idx = (og_idx - 1) % len(OG_OPTIONS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 2:
                        mode_idx = (mode_idx - 1) % len(MODE_OPTIONS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 3 and not is_item_test:
                        stage_idx = (stage_idx - 1) % max_stage
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 4:
                        skin_idx = (skin_idx - 1) % len(skins)
                        AUDIO.play_sfx("menu_move")
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 3 and not is_item_test:
                        stage_idx = (stage_idx + 1) % max_stage
                        AUDIO.play_sfx("menu_move")
                    elif cursor == 4:
                        skin_idx = (skin_idx + 1) % len(skins)
                        AUDIO.play_sfx("menu_move")
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_z):
                    if cursor == 5:
                        AUDIO.play_sfx("menu_confirm")
                        base_rules = DIFFICULTY_PRESETS[DIFFICULTY_KEYS[diff_idx]]
                        if og_idx == 1:
                            rules = apply_og_mode(base_rules, plus=False)
                        elif og_idx == 2:
                            rules = apply_og_mode(base_rules, plus=True)
                        else:
                            rules = base_rules
                        return rules, selected_mode, stage_idx, skins[skin_idx]
                    AUDIO.play_sfx("menu_move")
                    if cursor == 0:
                        diff_idx = (diff_idx + 1) % len(DIFFICULTY_KEYS)
                    elif cursor == 1:
                        og_idx = (og_idx + 1) % len(OG_OPTIONS)
                    elif cursor == 2:
                        mode_idx = (mode_idx + 1) % len(MODE_OPTIONS)
                    elif cursor == 3 and not is_item_test:
                        stage_idx = (stage_idx + 1) % max_stage
                    elif cursor == 4:
                        skin_idx = (skin_idx + 1) % len(skins)

        screen.fill(BACKGROUND_COLOR)

        if logo_surf is not None:
            screen.blit(logo_surf, logo_surf.get_rect(center=(WIDTH // 2, 65)))
        else:
            title_surf = title_font.render("KUROBON'S REVENGE", True, (200, 30, 20))
            screen.blit(title_surf, title_surf.get_rect(center=(WIDTH // 2, 65)))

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
            f"SKIN       : < {skins[skin_idx]} >",
            "[ START GAME ]",
        ]

        for i, label in enumerate(rows):
            selected = i == cursor
            prefix = "> " if selected else "  "
            color = (255, 220, 80) if selected else HUD_TEXT_COLOR
            surf = item_font.render(prefix + label, True, color)
            screen.blit(surf, surf.get_rect(center=(WIDTH // 2, 160 + i * 48)))

        hint_surf = hint_font.render(
            "ARROWS: Navigate/Move  |  Z/ENTER: Confirm  |  M: Mute  |  P: Pause  |  ESC: Menu",
            True,
            (150, 150, 165),
        )
        screen.blit(hint_surf, hint_surf.get_rect(center=(WIDTH // 2, HEIGHT - 30)))

        pygame.display.flip()
        clock.tick(FPS)


def main() -> None:
    """Inicializa o Pygame e executa o menu e o loop principal travado a 60 FPS."""
    pygame.init()
    is_fullscreen = False
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED)
    pygame.display.set_caption(TITLE)
    icon_surf = _load_logo_surface(max_width=128)
    if icon_surf is not None:
        pygame.display.set_icon(icon_surf)
    clock = pygame.time.Clock()

    Bomb.preload_assets()
    boss_size = BOSS_SPRITE_SIZE
    boss_frames, boss_passive_frames = _load_boss_sprite_frames(boss_size)

    game_surface = pygame.Surface((WIDTH, GAME_HEIGHT))
    fade_surface = pygame.Surface((WIDTH, HEIGHT))
    fade_surface.fill((0, 0, 0))
    hud = HUD()
    pause_overlay = PauseOverlay(scale=2)
    banner_font = pygame.font.SysFont("consolas", 16, bold=True)

    while True:
        choice = _run_title_menu(screen, clock)
        if choice is None:
            break

        rules, selected_mode, start_stage, selected_skin = choice
        if selected_mode == "LAB":
            run_sandbox_lab(
                screen,
                clock,
                boss_frames=boss_frames,
                boss_passive_frames=boss_passive_frames,
                initial_stage_idx=start_stage,
                initial_skin=selected_skin,
            )
            continue

        session = GameSession(rules=rules, mode=selected_mode, start_stage=start_stage)
        ally_tracker = create_default_ally_tracker()
        active_ally: AllyEntity | None = None
        pause_overlay.resume()

        level, enemies, initial_powerups = _build_level_and_enemies(
            session,
            boss_frames=boss_frames,
            boss_passive_frames=boss_passive_frames,
        )
        _sync_stage_music(level, session, force_restart=True)

        player = Player(*level.player_spawn, character=selected_skin, rules=rules)
        bombs: list[Bomb] = []
        powerups: list[PowerUp] = list(initial_powerups)

        last_bomb_tap_ms = 0
        last_bomb_cell: tuple[int, int] | None = None
        door_enter_locked = False
        transition: dict | None = None

        prev_ms = pygame.time.get_ticks()
        in_match = True
        while in_match:
            now = pygame.time.get_ticks()
            dt_ms = max(0, now - prev_ms)
            prev_ms = now

            if pause_overlay.paused:
                session.stage_start_ms += dt_ms
                if session.time_stop_until > now:
                    session.time_stop_until += dt_ms
                if session.subroom_banner_until > now:
                    session.subroom_banner_until += dt_ms

            time_stopped = now < session.time_stop_until

            time_left_sec: int | None = None
            if rules.has_stage_timer and not session.item_test:
                if time_stopped and not pause_overlay.paused:
                    session.stage_start_ms += dt_ms
                elapsed_sec = (now - session.stage_start_ms) // 1000
                limit_sec = (
                    BOSS_TIME_LIMIT_SEC
                    if (level.is_boss or session.boss is not None)
                    else STAGE_TIME_LIMIT_SEC
                )
                time_left_sec = max(0, limit_sec - elapsed_sec)
                if not pause_overlay.paused and time_left_sec == 0 and not player.is_busy:
                    player.take_damage()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_m:
                        AUDIO.toggle_mute()
                    elif event.key in (pygame.K_p, pygame.K_RETURN, pygame.K_PAUSE):
                        if player.alive and not player.victory_finished:
                            pause_overlay.toggle()
                    elif event.key == pygame.K_ESCAPE:
                        pause_overlay.resume()
                        in_match = False
                    elif event.key == pygame.K_f:
                        is_fullscreen = not is_fullscreen
                        display_flags = (
                            pygame.FULLSCREEN | pygame.SCALED
                            if is_fullscreen
                            else pygame.RESIZABLE | pygame.SCALED
                        )
                        screen = pygame.display.set_mode((WIDTH, HEIGHT), display_flags)
                    elif event.key == pygame.K_r:
                        pause_overlay.resume()
                        session.stage_index = start_stage
                        session.endless_level = start_stage + 1
                        ally_tracker = create_default_ally_tracker()
                        active_ally = None
                        session.good_ending_allies = 0
                        level, enemies = _load_stage_into(
                            session,
                            player,
                            bombs,
                            powerups,
                            full_game_over=True,
                            boss_frames=boss_frames,
                            boss_passive_frames=boss_passive_frames,
                        )
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                        door_enter_locked = False
                        transition = None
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
                                    _spawn_line_bombs(
                                        player, level, bombs, rules, col + vx, row + vy
                                    )
                                    last_bomb_tap_ms = 0
                                elif active_bombs < player.max_bombs and not bomb_here:
                                    bomb = _create_player_bomb(player, col, row, bombs, rules)
                                    bombs.append(bomb)
                                    AUDIO.play_sfx("bomb_place")
                                    player.idle_ms = 0
                                    last_bomb_tap_ms = now
                                    last_bomb_cell = (col, row)
                        elif event.key == pygame.K_e and level.is_subroom:
                            if transition is None:
                                transition = {"kind": "exit", "start": now, "swapped": False}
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
                                    AUDIO.play_sfx("bomb_explode", cooldown_ms=120)
                                    bomb._played_explode_sfx = True
                                    break
                        elif (
                            event.key == pygame.K_c
                            and player.louie is not None
                            and not player.is_busy
                        ):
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
                            player.try_boxing_glove_action(bombs, level)
                        elif event.key == pygame.K_l and not player.is_busy and rules.allow_pets:
                            current_variant = (
                                player.louie.variant if player.louie is not None else None
                            )
                            player.mount_louie(get_next_louie_variant(current_variant))
                        elif (
                            event.key == pygame.K_k
                            and player.louie is not None
                            and not player.is_busy
                        ):
                            player.dismount_louie()

            if not in_match:
                break

            if pause_overlay.paused:
                pause_overlay.update()
            else:
                level.update(enemies_alive=len(enemies))
                if transition is None:
                    player.handle_input(level.grid, bombs, dt_ms=dt_ms, level=level)
                player.update(dt_ms=dt_ms)

                keys = pygame.key.get_pressed()
                pressing_up = bool(keys[pygame.K_UP] or keys[pygame.K_w])
                if not pressing_up:
                    door_enter_locked = False

                if (
                    transition is None
                    and not door_enter_locked
                    and not level.is_subroom
                    and not player.is_busy
                ):
                    enter_door = level.get_enterable_subroom_door(player.rect, pressing_up)
                    if enter_door is not None:
                        transition = {
                            "kind": "enter",
                            "door": enter_door,
                            "start": now,
                            "swapped": False,
                        }

                if level.is_subroom and active_ally is not None and not active_ally.rescued:
                    parent_stage = (
                        (level._parent_state or {}).get("stage_code", "1-4")
                        if hasattr(level, "_parent_state")
                        else "1-4"
                    )
                    if active_ally.check_and_rescue(
                        player, session, ally_tracker, now, stage_code=str(parent_stage)
                    ):
                        level.rescue_saved = True
                        level.cage_broken = True

                if transition is None and level.is_subroom and level.should_exit_subroom(player.rect):
                    print("[SUBROOM] saindo pelo marcador de saída")
                    transition = {"kind": "exit", "start": now, "swapped": False}

                if transition is not None:
                    t_elapsed = now - transition["start"]
                    if not transition["swapped"] and t_elapsed >= FADE_OUT_MS:
                        transition["swapped"] = True
                        if transition["kind"] == "enter":
                            door = transition["door"]
                            reward_spec = level.get_subroom_reward_spec(door)
                            room_id = str(reward_spec["room_id"])
                            entered = level.enter_subroom(room_id, player, door)
                            if entered:
                                if not door.visited:
                                    door.visited = True
                                    session.visited_subrooms.add(room_id)
                                    session.score += int(reward_spec["score_bonus"])
                                    if reward_spec["checkpoint"]:
                                        session.checkpoint_room = room_id

                                ally_def = DEFAULT_ALLIES.get(room_id)
                                if ally_def is not None:
                                    active_ally = AllyEntity(
                                        ally_def, fallback_sprite=getattr(player, "image", None)
                                    )
                                    active_ally.rescued = ally_tracker.is_rescued(
                                        ally_def.ally_id
                                    ) or ally_tracker.is_staged(ally_def.ally_id)
                                    level.rescue_saved = active_ally.rescued
                                else:
                                    active_ally = None

                                session.subroom_banner_text = (
                                    f"{room_id} | item={reward_spec['grants_item']} | "
                                    f"chk={reward_spec['checkpoint']} | +{reward_spec['score_bonus']}"
                                )
                                session.subroom_banner_until = now + 2600
                            else:
                                door_enter_locked = True
                                transition = None
                        else:
                            ok = level.exit_subroom(player)
                            print(f"[SUBROOM] exit_subroom={ok}")
                            active_ally = None
                            session.subroom_banner_text = ""
                            session.subroom_banner_until = 0
                            door_enter_locked = True

                    if transition is not None and t_elapsed >= FADE_OUT_MS + FADE_IN_MS:
                        transition = None

                if (
                    player.skull_curse == "auto_bomb"
                    and not player.is_busy
                    and _count_player_active_bombs(bombs, player) < player.max_bombs
                ):
                    col = player.rect.centerx // TILE_SIZE
                    row = player.rect.centery // TILE_SIZE
                    if not any(
                        not b.exploding
                        and not b.finished
                        and not getattr(b, "in_flight", False)
                        and (b.col, b.row) == (col, row)
                        for b in bombs
                    ):
                        bomb = _create_player_bomb(player, col, row, bombs, rules)
                        bombs.append(bomb)
                        AUDIO.play_sfx("bomb_place")

                for bomb in bombs:
                    bomb.update(level, bombs, powerups, enemies, dt_ms=dt_ms)
                    if bomb.exploding and not getattr(bomb, "_played_explode_sfx", False):
                        bomb._played_explode_sfx = True
                        AUDIO.play_sfx("bomb_explode", cooldown_ms=120)
                player.update_bomb_solidity(bombs)

                if not player.is_busy:
                    for powerup in powerups[:]:
                        if not powerup.destroyed and powerup.rect.collidepoint(player.rect.center):
                            powerup.apply_to(player, session)
                            powerups.remove(powerup)

                player.check_explosion_collision(bombs)

                freeze_actors = time_stopped or level.is_subroom

                for enemy in enemies:
                    if not freeze_actors:
                        enemy.update(
                            level.grid,
                            bombs,
                            player=player,
                            projectiles=session.enemy_projectiles,
                        )
                    if not level.is_subroom:
                        enemy.check_explosion_collision(bombs)
                        if enemy.alive and not player.is_busy and player.rect.colliderect(enemy.rect):
                            player.take_damage()

                enemies = [e for e in enemies if e.alive]

                if session.boss is not None and session.boss.alive and not level.is_subroom:
                    if not time_stopped:
                        session.boss.update(
                            _get_arena_rect(level),
                            player=player,
                            projectiles=session.enemy_projectiles,
                            level=level,
                            bombs=bombs,
                            powerups=powerups,
                        )
                    session.boss.check_explosion_collision(bombs)
                    if (
                        session.boss.alive
                        and not player.is_busy
                        and player.rect.colliderect(session.boss.rect)
                    ):
                        player.take_damage()

                for proj in session.enemy_projectiles:
                    if not proj.active or level.is_subroom:
                        continue
                    if not time_stopped:
                        proj.update(level.grid)
                    if proj.active and not player.is_busy and player.rect.colliderect(proj.rect):
                        player.take_damage()
                        proj.active = False

                session.enemy_projectiles = [p for p in session.enemy_projectiles if p.active]

                if not player.alive:
                    ally_tracker.discard_stage_rescues(level.stage_code)
                    session.good_ending_allies = ally_tracker.good_ending_allies
                    active_ally = None
                    if rules.reset_run_on_death or player.lives <= 0:
                        in_match = False
                    else:
                        level, enemies = _load_stage_into(
                            session,
                            player,
                            bombs,
                            powerups,
                            full_game_over=False,
                            boss_frames=boss_frames,
                            boss_passive_frames=boss_passive_frames,
                        )
                        last_bomb_tap_ms = 0
                        last_bomb_cell = None
                        door_enter_locked = False
                        transition = None

                if in_match:
                    if player.victory_finished:
                        ally_tracker.commit_stage_rescues(level.stage_code)
                        session.good_ending_allies = ally_tracker.good_ending_allies
                        active_ally = None
                        if session.item_test:
                            level, enemies = _load_stage_into(
                                session,
                                player,
                                bombs,
                                powerups,
                                full_game_over=False,
                                boss_frames=boss_frames,
                                boss_passive_frames=boss_passive_frames,
                            )
                            last_bomb_tap_ms = 0
                            last_bomb_cell = None
                        elif level.is_boss or level.stage_code == "1-6":
                            in_match = False
                        elif session.endless:
                            session.endless_level += 1
                            level, enemies = _load_stage_into(
                                session,
                                player,
                                bombs,
                                powerups,
                                full_game_over=False,
                                boss_frames=boss_frames,
                                boss_passive_frames=boss_passive_frames,
                            )
                            last_bomb_tap_ms = 0
                            last_bomb_cell = None
                        else:
                            session.stage_index = (session.stage_index + 1) % len(WORLD_1_STAGES)
                            level, enemies = _load_stage_into(
                                session,
                                player,
                                bombs,
                                powerups,
                                full_game_over=False,
                                boss_frames=boss_frames,
                                boss_passive_frames=boss_passive_frames,
                            )
                            last_bomb_tap_ms = 0
                            last_bomb_cell = None
                        door_enter_locked = False
                        transition = None
                    elif not player.is_busy and not session.item_test:
                        if level.is_boss or level.stage_code == "1-6":
                            boss_alive = (
                                session.boss is not None and session.boss.alive
                            ) or any(getattr(e, "is_boss", False) and e.alive for e in enemies)
                            if not boss_alive:
                                player.start_victory()
                        else:
                            exit_rect = level.get_exit_rect()
                            if exit_rect and exit_rect.collidepoint(player.rect.center):
                                player.start_victory()

                if not in_match:
                    break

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

            if level.is_subroom:
                exit_rect_draw = level.get_subroom_exit_rect()
                if exit_rect_draw is not None:
                    pygame.draw.rect(
                        world_surface,
                        (70, 210, 255),
                        exit_rect_draw.inflate(-6, -6),
                        width=2,
                        border_radius=4,
                    )
                if active_ally is not None:
                    active_ally.draw(world_surface)

            if not level.is_subroom:
                for enemy in enemies:
                    enemy.draw(world_surface)
                if session.boss is not None and session.boss.alive:
                    session.boss.draw(world_surface)
                for proj in session.enemy_projectiles:
                    proj.draw(world_surface)

            if hasattr(level, "draw_foreground"):
                level.draw_foreground(world_surface)

            game_surface.fill(BACKGROUND_COLOR)

            if map_w < WIDTH:
                cam_x = -((WIDTH - map_w) // 2)
            else:
                cam_x = max(0, min(player.rect.centerx - WIDTH // 2, map_w - WIDTH))

            if map_h < GAME_HEIGHT:
                cam_y = -((GAME_HEIGHT - map_h) // 2)
            else:
                cam_y = max(0, min(player.rect.centery - GAME_HEIGHT // 2, map_h - GAME_HEIGHT))

            game_surface.blit(world_surface, (-cam_x, -cam_y))

            hud.draw(screen, level, player, time_left_sec)
            screen.blit(game_surface, (0, HUD_HEIGHT))

            if now < session.subroom_banner_until and session.subroom_banner_text:
                banner_surf = banner_font.render(
                    session.subroom_banner_text, True, (255, 235, 120)
                )
                bg_rect = banner_surf.get_rect(center=(WIDTH // 2, HUD_HEIGHT // 2)).inflate(18, 6)
                pygame.draw.rect(screen, (18, 22, 32), bg_rect, border_radius=4)
                pygame.draw.rect(screen, (255, 220, 80), bg_rect, width=1, border_radius=4)
                screen.blit(banner_surf, banner_surf.get_rect(center=bg_rect.center))

            if transition is not None:
                f_elapsed = now - transition["start"]
                if f_elapsed < FADE_OUT_MS:
                    fade_alpha = int(255 * f_elapsed / FADE_OUT_MS)
                else:
                    fade_alpha = int(255 * max(0.0, 1.0 - (f_elapsed - FADE_OUT_MS) / FADE_IN_MS))
                fade_surface.set_alpha(max(0, min(255, fade_alpha)))
                screen.blit(fade_surface, (0, 0))

            pause_overlay.draw(screen)

            pygame.display.flip()
            clock.tick(FPS)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()