"""Black Bomberman - chefe (fase 2-6).

Mantém a dinâmica inicial (0-1 hits), a mecânica de punhos + fogo
a partir de 2 hits com volta pelo perímetro, 5 foguinhos por corrente e
extra no fogo vermelho, aplicando na Forma 1 (>= 4 hits) e na Forma 2
o remapeamento de paleta em tons de vermelho, laranja e amarelo.
"""

from __future__ import annotations

import json
import math
import os
import random
from collections import deque
from enum import Enum, auto

import pygame

from src.bomb import Bomb
from src.difficulty import scale_hp_ceil
from src.settings import SOLID_TILES, TILE_SIZE

T = TILE_SIZE

# ---------------------------------------------------------------------------
# PARÂMETROS DE BALANCEAMENTO DE TEMPO (CASUAL / TRUE NIGHTMARE)
# ---------------------------------------------------------------------------
STAGE_TIME_SECONDS = 360        # 6 min para fases normais
BOSS_TIME_SECONDS = 240         # 4 min para boss battles convencionais (2 min menor que fases)
LONG_BOSS_TIME_SECONDS = 480    # 8 min para boss battles longas / True Nightmare

# ---------------------------------------------------------------------------
# PARÂMETROS DE BALANCEAMENTO E ANIMAÇÃO (60 FPS)
# ---------------------------------------------------------------------------
BOSS_SCORE = 100000
HITS_PER_FORM = 6
GLOVE_PATTERN_HITS = 2          # 0..1 hits = padrão inicial; >= 2 hits = punhos (troca no centro) -> fogo pelos cantos/lados
RAGE_CHAIN_HITS = 4             # >= 4 hits = vermelho/amarelo de raiva (Forma 1 e Forma 2) + perseguição mais rápida
HURT_FRAMES = 60                # frames de invencibilidade pós-hit para evitar multi-hit em chain bomb

# Forma 1 - Escala geral, dimensões e órbita arredondada
GIANT_SCALE = 1.25              # escala geral do robô gigante na Forma 1
GIANT_WIDTH_TILES = 2.6
GIANT_DEPTH_TILES = 2.7
STAND_INSET_TILES = 0.25
CORNER_RADIUS_TILES = 1.45
TRAVEL_SPEED = 3.0
GLOVE_ORBIT_APPROACH_MULT = 2.1 # velocidade extra ao dar a volta até a posição do soco
FIRE_ORBIT_APPROACH_MULT = 2.2  # velocidade extra ao dar a volta até o lado do fogo
ORBIT_TIME_BEFORE_DASH = 210    # 3.5s de ronda orbital antes de preparar investida
EXPOSE_AT = ("top",)
EXPOSE_FRAMES = 270

# Forma 1 - Padrão 1: Investidas (0..1 hits)
PREP_RETREAT_FRAMES = 55
DASH_SPEED = 7.4
REPOSITION_FRAMES = 65

# Forma 1 - Padrão 2: Punhos -> Volta até o Lado/Cantos -> 2 Correntes (5 foguinhos cada) -> Retorno
FIST_PHASE_MAX_FRAMES = 140
RETURN_ARMS_FRAMES = 22
GLOVE_SPEED = 4.6
GLOVE_REVERSE_SPEED = 5.0
GLOVE_LANE_TILES = 1.15
CHAIN_SPEED = 4.3
CHAIN_FLAME_COUNT = 5
RED_CHAIN_SPEED_MULT = 1.28
RED_EMBER_FRAMES = 55
RED_EMBER_INTERVAL = 24

# Forma 2 - Cápsula voadora
SMALL_HITBOX_TILES = 0.8
CHASE_SPEED = 1.9
ENRAGED_CHASE_MULT = 1.42
RETREAT_DISTANCE_TILES = 2.3
BOMB_SIGHT_TILES = 5
GROUND_MIN_FRAMES = 150
LIFT_FRAMES = 30
LAND_FRAMES = 38
FLY_SPEED = 4.2
BOMB_EVERY_TILES = 2
BOMB_RANGE = 5
SPIT_FRAMES = 50
FOUR_FIRE_SPEED = 4.6

# Transições
ASSEMBLE_TOTAL_FRAMES = 140
DESTROY_FRAMES = 135
WHITE_SCREEN_FRAMES = 55
RISE_FRAMES = 95
DYING_FRAMES = 220

OUT_VEC = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
FLAME_FIRE = ("flame_fire_0", "flame_fire_1", "flame_fire_2", "flame_fire_3")
FLAME_CYAN = ("flame_cyan_0", "flame_cyan_1", "flame_cyan_2", "flame_cyan_3")
DEFEAT_FRAMES = ("defeat_0", "defeat_1", "defeat_2", "defeat_3", "defeat_4", "defeat_5")

# Rampa inspirada na faixa inferior da sheet (vermelho escuro -> vermelho vivo -> laranja -> amarelo)
RAGE_PALETTE_RAMP: tuple[tuple[int, int, int], ...] = (
    (78, 8, 12),
    (155, 18, 16),
    (224, 38, 18),
    (248, 92, 16),
    (255, 158, 24),
    (255, 224, 68),
)

# Âncoras e offsets normalizados relativos ao centro lógico (cx, cy)
DEFAULT_ASSEMBLY: dict[str, dict] = {
    "vertical": {
        "normal_arm_dx": 1.36,
        "normal_arm_dy": 0.24,
        "normal_arm_w": 1.22,
        "normal_arm_h": 1.72,
        "normal_arm_angle": 38.0,
        "shoulder_dx": 1.05,
        "shoulder_dy": -0.20,
        "shoulder_size": 0.95,
        "arm_dx": 1.12,
        "arm_dy": 0.10,
        "arm_size": 0.88,
        "glove_dx": 1.08,
        "glove_dy": 0.35,
        "glove_size": 0.92,
        "glove_spr": "glove_v",
        "cap_dx": 0.0,
        "cap_dy": -0.78,
        "cap_size": 1.15,
        "cap_top_spr": "cap_front",
        "cap_bot_spr": "cap_front",
    },
    "side": {
        "left_angle": 90.0,
        "right_angle": -90.0,
        "shoulder_front": 0.10,
        "shoulder_y": -0.80,
        "shoulder_size": 0.95,
        "arm_front": 0.30,
        "arm_y": -0.58,
        "arm_size": 0.88,
        "glove_front": 0.48,
        "glove_y": -0.38,
        "glove_size": 0.92,
        "glove_spr": "glove_v",
        "cap_dx": -0.78,
        "cap_dy": 0.0,
        "cap_size": 1.15,
        "cap_spr": "cap_tilt",
    },
    "diag": {
        "TL": 45.0,
        "TR": -45.0,
        "BL": 135.0,
        "BR": -135.0,
    },
}


def load_assembly_config(base_dir: str | None = None) -> dict[str, dict]:
    """Carrega offsets salvos pelo preview debug (se existirem) mesclados com o padrão."""
    cfg = json.loads(json.dumps(DEFAULT_ASSEMBLY))
    base = base_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, "assets", "sprites", "boss_black", "assembly.json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            for k, v in loaded.items():
                if k in cfg and isinstance(v, dict):
                    cfg[k].update(v)
        except Exception:
            pass
    return cfg


def _sample_rage_color(lum: float) -> tuple[int, int, int]:
    """Interpola suavemente entre os tons vermelho, laranja e amarelo conforme o brilho."""
    clamped = max(0.0, min(1.0, lum))
    steps = len(RAGE_PALETTE_RAMP) - 1
    scaled = clamped * steps
    idx = min(steps - 1, int(scaled))
    frac = scaled - idx
    c0 = RAGE_PALETTE_RAMP[idx]
    c1 = RAGE_PALETTE_RAMP[idx + 1]
    return (
        round(c0[0] + (c1[0] - c0[0]) * frac),
        round(c0[1] + (c1[1] - c0[1]) * frac),
        round(c0[2] + (c1[2] - c0[2]) * frac),
    )


def apply_rage_palette(surface: pygame.Surface) -> pygame.Surface:
    """Remapeia os tons do sprite para vermelho, laranja e amarelo preservando bordas e alfa."""
    out = surface.copy()
    w, h = out.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = out.get_at((x, y))
            if a < 16:
                continue
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            # Preserva contornos bem escuros para não perder o recorte do pixel art
            if lum < 0.14:
                nr, ng, nb = round(r * 0.75), round(g * 0.55), round(b * 0.55)
            else:
                nr, ng, nb = _sample_rage_color(lum)
            out.set_at((x, y), (nr, ng, nb, a))
    return out


class St(Enum):
    ASSEMBLING = auto()
    MOVING = auto()
    EXPOSED = auto()
    ATTACK_PREPARATION = auto()
    DASHING = auto()
    REPOSITIONING = auto()
    ATTACKING_GLOVES = auto()
    RETURNING = auto()
    TRANSFORMING = auto()
    RISE = auto()
    CHASE = auto()
    LIFT = auto()
    FLY = auto()
    SPIT = auto()
    LAND = auto()
    DYING = auto()


# ---------------------------------------------------------------------------
# Sprites
# ---------------------------------------------------------------------------
_SPRITES: dict[str, pygame.Surface] | None = None


def load_black_boss_sprites(base_dir: str | None = None) -> dict[str, pygame.Surface]:
    """Carrega assets/sprites/boss_black/*.png (cache). Devolve {} se a pasta não existir."""
    global _SPRITES
    if _SPRITES is not None:
        return _SPRITES
    base = base_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    folder = os.path.join(base, "assets", "sprites", "boss_black")
    out: dict[str, pygame.Surface] = {}
    if os.path.isdir(folder):
        for fn in sorted(os.listdir(folder)):
            if fn.lower().endswith(".png"):
                out[fn[:-4]] = pygame.image.load(os.path.join(folder, fn)).convert_alpha()
    else:
        print("AVISO: pasta assets/sprites/boss_black não encontrada; usando formas simples.")
    _SPRITES = out
    return out


# ---------------------------------------------------------------------------
# Perigos
# ---------------------------------------------------------------------------
class Glove:
    """Punho disparado em linha reta, troca de posição no centro e retorna sem virar o sprite."""

    SIZE = int(T * 1.1)

    def __init__(self, path: list[pygame.Vector2], speed: float) -> None:
        self.path = [pygame.Vector2(p) for p in path]
        self.pos = self.path[0].copy()
        self.target = 1
        self.speed = speed
        self.done = False
        self.parked_at_end = False
        self._reversing = False
        hit = int(T * 0.85)
        self.rect = pygame.Rect(0, 0, hit, hit)
        self.rect.center = (round(self.pos.x), round(self.pos.y))
        self.heading = (self.path[1] - self.path[0]).normalize()
        self.visual_heading = self.heading.copy()

    @property
    def harmful(self) -> bool:
        return not self.done

    def start_reverse(self, reverse_speed: float | None = None) -> None:
        """Retorna pela rota mantendo a orientação visual original ('de ré')."""
        if self.done:
            return
        if reverse_speed is not None:
            self.speed = reverse_speed
        if not self._reversing:
            self.visual_heading = self.heading.copy()
            self.path = list(reversed(self.path))
            self._reversing = True
            self.parked_at_end = False
            best_idx = 1
            best_dist = float("inf")
            for idx in range(1, len(self.path)):
                d = (self.path[idx] - self.pos).length()
                if d < best_dist:
                    best_dist = d
                    best_idx = idx
            self.target = best_idx

    def update(self) -> None:
        if self.done or self.parked_at_end:
            return
        remaining = self.speed
        while remaining > 0 and self.target < len(self.path):
            delta = self.path[self.target] - self.pos
            dist = delta.length()
            if dist <= remaining:
                self.pos = self.path[self.target].copy()
                remaining -= dist
                self.target += 1
            else:
                self.heading = delta.normalize()
                if not self._reversing:
                    self.visual_heading = self.heading.copy()
                self.pos += self.heading * remaining
                remaining = 0
        if self.target >= len(self.path):
            if not self._reversing:
                self.parked_at_end = True
            else:
                self.done = True
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    def draw(self, surface: pygame.Surface, spr) -> None:
        if self.done:
            return
        vh = self.visual_heading
        horizontal = abs(vh.x) >= abs(vh.y)
        img = spr(
            "glove_h" if horizontal else "glove_v",
            self.SIZE,
            self.SIZE,
            flip_x=horizontal and vh.x > 0,
            flip_y=(not horizontal) and vh.y < 0,
        )
        c = (round(self.pos.x), round(self.pos.y))
        if img is not None:
            surface.blit(img, img.get_rect(center=c))
        else:
            pygame.draw.circle(surface, (230, 140, 30), c, self.SIZE // 2)
            pygame.draw.circle(surface, (90, 60, 20), c, self.SIZE // 4)


class RedEmberHazard:
    """Braseiro residual deixado pela corrente vermelha: perigoso e detona bombas próximas."""

    def __init__(self, center: pygame.Vector2, ttl: int = RED_EMBER_FRAMES) -> None:
        self.pos = pygame.Vector2(center)
        self.ttl = ttl
        self.max_ttl = ttl
        size = int(T * 0.72)
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    @property
    def active(self) -> bool:
        return self.ttl > 0

    @property
    def harmful(self) -> bool:
        return self.ttl > 0

    def update(self) -> None:
        if self.ttl > 0:
            self.ttl -= 1

    def draw(self, surface: pygame.Surface, spr) -> None:
        if self.ttl <= 0:
            return
        c = (round(self.pos.x), round(self.pos.y))
        idx = ((self.max_ttl - self.ttl) // 4) % 4
        img = spr(FLAME_FIRE[idx], int(T * 0.85), int(T * 0.85), rage=True)
        if img is not None:
            surface.blit(img, img.get_rect(center=c))
        else:
            pygame.draw.circle(surface, (255, 70, 20), c, int(T * 0.34))
            pygame.draw.circle(surface, (255, 210, 60), c, int(T * 0.16))


class FireChain:
    """Corrente com 5 foguinhos em fila que serpenteia pelos cantos e corredores."""

    THICK = int(T * 0.65)
    FLAME_SPACING = T * 0.48
    FLAME_COUNT = CHAIN_FLAME_COUNT

    def __init__(
        self,
        waypoints: list[pygame.Vector2] | None = None,
        speed: float = CHAIN_SPEED,
        origin=None,
        direction=None,
        end_limit: float | None = None,
        stop_at_walls: bool = False,
        red_mode: bool = False,
    ) -> None:
        self.red_mode = red_mode
        self.speed = speed * (RED_CHAIN_SPEED_MULT if red_mode else 1.0)
        self.active = True
        self.age = 0
        self.stop_at_walls = stop_at_walls
        self.end_limit = end_limit
        self.dir = pygame.Vector2(direction) if direction is not None else pygame.Vector2(1, 0)
        self.spawned_embers: list[RedEmberHazard] = []
        self._ember_cd = 0

        if waypoints and len(waypoints) >= 2:
            self.waypoints = [pygame.Vector2(p) for p in waypoints]
            self.pos = self.waypoints[0].copy()
            self.head = self.pos.copy()
            self.origin = self.pos.copy()
            self._wp_idx = 1
            self._uses_waypoints = True
        else:
            o = pygame.Vector2(origin if origin is not None else (0, 0))
            d = pygame.Vector2(direction if direction is not None else (1, 0))
            if d.length_squared() > 0:
                d = d.normalize()
            self.waypoints = [o, o + d * (T * 12)]
            self.pos = o.copy()
            self.head = o.copy()
            self.origin = o.copy()
            self._wp_idx = 1
            self._uses_waypoints = False

        self.rect = pygame.Rect(0, 0, self.THICK, self.THICK)
        self._refresh_rect()

    @property
    def harmful(self) -> bool:
        return self.active

    def _refresh_rect(self) -> None:
        self.rect.center = (round(self.head.x), round(self.head.y))

    def _flame_positions(self) -> list[pygame.Vector2]:
        move_dir = self.dir if self.dir.length_squared() > 0 else pygame.Vector2(1, 0)
        return [self.head - move_dir * (i * self.FLAME_SPACING) for i in range(self.FLAME_COUNT)]

    def update(self, grid, arena: pygame.Rect) -> None:
        if not self.active:
            return
        self.age += 1
        self.spawned_embers.clear()

        if self._uses_waypoints:
            remaining = self.speed
            while remaining > 0 and self._wp_idx < len(self.waypoints):
                target = self.waypoints[self._wp_idx]
                delta = target - self.head
                dist = delta.length()
                if dist <= remaining:
                    self.head = target.copy()
                    remaining -= dist
                    self._wp_idx += 1
                else:
                    step_vec = delta.normalize()
                    self.dir = step_vec
                    self.head += step_vec * remaining
                    remaining = 0
            if self._wp_idx >= len(self.waypoints):
                self.active = False
        else:
            self.head += self.dir * self.speed
            if self.stop_at_walls:
                ahead = self.head + self.dir * (T * 0.5)
                col, row = int(ahead.x // T), int(ahead.y // T)
                if not (0 <= row < len(grid) and 0 <= col < len(grid[0])) or grid[row][col] in SOLID_TILES:
                    self.active = False
            if self.end_limit is not None:
                coord = self.head.x if self.dir.x else self.head.y
                if (coord - self.end_limit) * (self.dir.x + self.dir.y) >= 0:
                    self.active = False

        if self.active and self.red_mode and self._uses_waypoints:
            if self._ember_cd <= 0:
                self._ember_cd = RED_EMBER_INTERVAL
                self.spawned_embers.append(RedEmberHazard(self.head))
            else:
                self._ember_cd -= 1

        self._refresh_rect()

    def draw(self, surface: pygame.Surface, spr) -> None:
        if not self.active:
            return
        for i, p in enumerate(self._flame_positions()):
            if self.red_mode:
                name = FLAME_FIRE[(self.age // 4 + i) % 4]
                img = spr(name, int(T * 1.05), int(T * 1.05), rage=True)
            else:
                name = FLAME_CYAN[(self.age // 4 + i) % 4]
                img = spr(name, int(T * 1.05), int(T * 1.05), rage=False)
            c = (round(p.x), round(p.y))
            if img is not None:
                surface.blit(img, img.get_rect(center=c))
            else:
                col = (240, 55, 35) if self.red_mode else (70, 185, 255)
                pygame.draw.circle(surface, col, c, max(4, T // 3 - (i // 2)))


# ---------------------------------------------------------------------------
# O Boss Black
# ---------------------------------------------------------------------------
class BlackBomberBoss:
    """Compatível com o motor do jogo: update / draw / check_explosion_collision / rect / alive."""

    score_value = BOSS_SCORE

    def __init__(
        self,
        col: int,
        row: int,
        max_hp: int = HITS_PER_FORM,
        speed_mult: float = 1.0,
        proj_speed_mult: float = 1.0,
        hp_mult: float = 1.0,
        sprites=None,
    ) -> None:
        self.speed_mult = speed_mult
        self.proj_speed_mult = proj_speed_mult
        self.sprites = sprites if sprites is not None else {}
        self.assembly = load_assembly_config()
        self._scaled: dict[tuple, pygame.Surface] = {}
        self.is_boss = True
        self.alive = True
        self.score = BOSS_SCORE
        self.form = 1
        self.form_hp = scale_hp_ceil(max_hp, hp_mult)
        self.hp = self.form_hp
        self.max_hp = self.form_hp

        self.arena = pygame.Rect(T, T, T * 9, T * 11)
        self.level = None
        self.pos = pygame.Vector2((col + 0.5) * T, (row + 0.5) * T)
        self.rect = pygame.Rect(0, 0, 1, 1)
        self.hurt_frames = 0
        self.anim_tick = 0
        self.timer = 0
        self.state = St.ASSEMBLING

        self.flash_alpha = 0
        self._entered = False

        self.gloves: list[Glove] = []
        self.chains: list[FireChain] = []
        self.embers: list[RedEmberHazard] = []
        self.telegraph: list[pygame.Rect] = []
        self.own_bombs: list[Bomb] = []

        self.s = 0.0
        self.dirn = random.choice((1, -1))
        self.facing = "top"
        self.corner_zone: str | None = None
        self.move_vec = pygame.Vector2(1, 0)
        self.orbit_timer = 0

        self._dash_phase = 0
        self._dash_waypoints: list[pygame.Vector2] = []
        self._dash_idx = 0
        self._from = self.pos.copy()
        self._to = self.pos.copy()
        self._visual_backwards = False

        self.gloves_ready = True
        self._rearm_timer = 0
        self._pattern2_stage = "idle"
        self._origin_wall_pos = self.pos.copy()
        self._origin_wall_side = "left"
        self._fire_side: str = "left"
        self._fire_spawn_top = self.pos.copy()
        self._fire_spawn_bot = self.pos.copy()
        self._player_pos = pygame.Vector2(self.arena.centerx, self.arena.centery)
        self._gloves_reversing = False
        self._lanes: list[float] = []

        self.air_h = 0.0
        self.dir = (0, 0)
        self.last_dir = (1, 0)
        self.move_t = 1.0
        self.fly_cooldown = 0
        self.fly_path: list[pygame.Vector2] = []
        self.fly_tiles = 0
        self.fly_last_tile = (-1, -1)
        self.fly_kind = "retreat"
        self.ko_pos = pygame.Vector2()
        self.ko_dir = 1

        self._start_assembling()
        self._sync_rect()

    @property
    def pauses_timer(self) -> bool:
        """Indica ao loop do jogo se o timer da partida deve ficar pausado nesta transição."""
        return self.state == St.TRANSFORMING and self.timer >= (DESTROY_FRAMES - WHITE_SCREEN_FRAMES)

    @property
    def hits_taken(self) -> int:
        return self.form_hp - self.hp

    @property
    def in_second_pattern(self) -> bool:
        return self.hits_taken >= GLOVE_PATTERN_HITS

    @property
    def is_enraged(self) -> bool:
        return self.hits_taken >= RAGE_CHAIN_HITS

    @property
    def vulnerable(self) -> bool:
        if self.state in (St.ASSEMBLING, St.TRANSFORMING, St.DYING):
            return False
        if self.form == 1:
            return self.hurt_frames <= 0
        return self.state in (St.CHASE, St.LAND) and self.air_h < 0.02

    @property
    def harmless(self) -> bool:
        if self.state in (
            St.ASSEMBLING,
            St.ATTACK_PREPARATION,
            St.REPOSITIONING,
            St.TRANSFORMING,
            St.DYING,
            St.RISE,
        ):
            return True
        if self.form == 1 and self.in_second_pattern and self.state in (
            St.ATTACKING_GLOVES,
            St.RETURNING,
        ):
            return True
        return self.form == 2 and self.air_h > 0.05

    @property
    def is_passive(self) -> bool:
        return self.vulnerable

    @property
    def face(self) -> pygame.Vector2:
        return -pygame.Vector2(OUT_VEC[self.facing])

    @property
    def weak_rect(self) -> pygame.Rect:
        """Hitbox do ponto fraco vermelho na frente do robô (Forma 1)."""
        tip = self.pos + self.face * (GIANT_DEPTH_TILES * T * GIANT_SCALE / 2 - 0.55 * T * GIANT_SCALE)
        if self.face.y:
            r = pygame.Rect(0, 0, int(T * 1.2 * GIANT_SCALE), int(T * 0.9 * GIANT_SCALE))
        else:
            r = pygame.Rect(0, 0, int(T * 0.9 * GIANT_SCALE), int(T * 1.2 * GIANT_SCALE))
        r.center = (round(tip.x), round(tip.y))
        return r

    def _body_size(self) -> tuple[int, int]:
        if self.form == 1:
            sc = GIANT_SCALE
            w, d = GIANT_WIDTH_TILES * T * 0.88 * sc, GIANT_DEPTH_TILES * T * 0.88 * sc
            return (int(w), int(d)) if self.facing in ("top", "bottom") else (int(d), int(w))
        s = int(T * SMALL_HITBOX_TILES)
        return s, s

    def _sync_rect(self) -> None:
        w, h = self._body_size()
        self.rect.size = (w, h)
        if self.harmless:
            self.rect.topleft = (-10000, -10000)
        else:
            self.rect.center = (round(self.pos.x), round(self.pos.y))

    def _set(self, state: St) -> None:
        self.state = state
        self.timer = 0

    def _tile(self, p=None) -> tuple[int, int]:
        p = self.pos if p is None else p
        return int(p.x // T), int(p.y // T)

    def _tc(self, col: int, row: int) -> pygame.Vector2:
        return pygame.Vector2((col + 0.5) * T, (row + 0.5) * T)

    def take_damage(self, amount: int = 1) -> bool:
        if not self.alive or not self.vulnerable or self.hurt_frames > 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.hurt_frames = HURT_FRAMES
        if self.hp > 0:
            return False
        self.gloves.clear()
        self.chains.clear()
        self.embers.clear()
        self.telegraph.clear()
        if self.form == 1:
            self._set(St.TRANSFORMING)
            return False
        self.ko_pos = self.pos.copy()
        self.ko_dir = -1 if self.pos.x > self.arena.centerx else 1
        self._set(St.DYING)
        return True

    def check_explosion_collision(self, bombs: list) -> None:
        if not self.alive or not self.vulnerable or self.hurt_frames > 0:
            return
        target = self.weak_rect if self.form == 1 else self.rect
        for bomb in bombs:
            if not getattr(bomb, "exploding", False):
                continue
            if any(bomb is b for b in self.own_bombs):
                continue
            for col, row in bomb.explosion_tiles:
                if target.colliderect(pygame.Rect(col * T, row * T, T, T)):
                    self.take_damage(1)
                    return

    def update(
        self,
        arena_rect: pygame.Rect,
        player=None,
        projectiles=None,
        level=None,
        bombs: list | None = None,
        powerups: list | None = None,
        **_ignored,
    ) -> None:
        if not self.alive:
            return
        self.arena = arena_rect
        if not self._entered:
            self._entered = True
            self._start_assembling()
        if level is not None:
            self.level = level
        self.anim_tick += 1
        self.timer += 1
        if self.flash_alpha > 0:
            self.flash_alpha = max(0, self.flash_alpha - 4)
        if player is not None:
            self._player_pos = pygame.Vector2(player.rect.centerx, player.rect.centery)
        if self.hurt_frames > 0:
            self.hurt_frames -= 1
        if self.fly_cooldown > 0:
            self.fly_cooldown -= 1
        self.own_bombs = [b for b in self.own_bombs if not getattr(b, "finished", False)]

        {
            St.ASSEMBLING: self._tick_assembling,
            St.MOVING: self._tick_moving,
            St.EXPOSED: self._tick_exposed,
            St.ATTACK_PREPARATION: self._tick_attack_preparation,
            St.DASHING: self._tick_dashing,
            St.REPOSITIONING: self._tick_repositioning,
            St.ATTACKING_GLOVES: self._tick_attacking_gloves,
            St.RETURNING: self._tick_returning,
            St.TRANSFORMING: self._tick_transforming,
            St.RISE: self._tick_rise,
            St.CHASE: self._tick_chase,
            St.LIFT: self._tick_lift,
            St.FLY: self._tick_fly,
            St.SPIT: self._tick_spit,
            St.LAND: self._tick_land,
            St.DYING: self._tick_dying,
        }[self.state](player, bombs)

        self._update_hazards(player, bombs, powerups)
        self._sync_rect()

    def _update_hazards(self, player, bombs, powerups) -> None:
        grid = self.level.grid if self.level is not None else [[0]]
        for g in self.gloves:
            g.update()
        for c in self.chains:
            c.update(grid, self.arena)
            if c.spawned_embers:
                self.embers.extend(c.spawned_embers)
            if c.active and bombs is not None and self.level is not None:
                for b in bombs[:]:
                    if not b.finished and c.rect.colliderect(b.rect):
                        if not b.exploding:
                            b.detonate(self.level, bombs, powerups if powerups is not None else [])

        for emb in self.embers:
            emb.update()
            if emb.active and bombs is not None and self.level is not None:
                for b in bombs[:]:
                    if not b.finished and emb.rect.colliderect(b.rect):
                        if not b.exploding:
                            b.detonate(self.level, bombs, powerups if powerups is not None else [])
        self.embers = [emb for emb in self.embers if emb.active]

        if self.gloves and all(g.done for g in self.gloves):
            self.gloves.clear()
            self._gloves_reversing = False
            self._rearm_timer = 0
            self.gloves_ready = True
        self.chains = [c for c in self.chains if c.active]

        if player is None or getattr(player, "is_busy", False):
            return
        for hz in (*self.gloves, *self.chains, *self.embers):
            if hz.harmful and player.rect.colliderect(hz.rect):
                player.take_damage()
                return

    # ==================================================================
    # FORMA 1 - PADRÃO INICIAL (0-1 HITS) + PUNHOS E FOGO PELOS CANTOS (>= 2 HITS)
    # ==================================================================
    def _lane_rect(self) -> pygame.Rect:
        a, d = self.arena, STAND_INSET_TILES * T
        return pygame.Rect(round(a.left + d), round(a.top + d), round(a.w - 2 * d), round(a.h - 2 * d))

    def _rounded_orbit_metrics(self) -> tuple[pygame.Rect, float, float, float, float]:
        L = self._lane_rect()
        r = min(CORNER_RADIUS_TILES * T, L.w * 0.35, L.h * 0.35)
        sw = max(1.0, L.w - 2.0 * r)
        sh = max(1.0, L.h - 2.0 * r)
        arc = 0.5 * math.pi * r
        total = 2.0 * sw + 2.0 * sh + 4.0 * arc
        return L, r, sw, sh, total

    def _perim(self, s: float) -> tuple[pygame.Vector2, str, str | None, pygame.Vector2]:
        L, r, sw, sh, total = self._rounded_orbit_metrics()
        arc = 0.5 * math.pi * r
        s %= total

        if s < sw:
            pos = pygame.Vector2(L.left + r + s, L.top)
            return pos, "top", None, pygame.Vector2(self.dirn, 0)
        s -= sw

        if s < arc:
            theta = -0.5 * math.pi + (s / r)
            center = pygame.Vector2(L.right - r, L.top + r)
            pos = center + pygame.Vector2(math.cos(theta) * r, math.sin(theta) * r)
            tang = pygame.Vector2(-math.sin(theta), math.cos(theta)) * self.dirn
            facing = "top" if abs(tang.x) >= abs(tang.y) else "right"
            return pos, facing, "TR", tang
        s -= arc

        if s < sh:
            pos = pygame.Vector2(L.right, L.top + r + s)
            return pos, "right", None, pygame.Vector2(0, self.dirn)
        s -= sh

        if s < arc:
            theta = 0.0 + (s / r)
            center = pygame.Vector2(L.right - r, L.bottom - r)
            pos = center + pygame.Vector2(math.cos(theta) * r, math.sin(theta) * r)
            tang = pygame.Vector2(-math.sin(theta), math.cos(theta)) * self.dirn
            facing = "bottom" if abs(tang.x) >= abs(tang.y) else "right"
            return pos, facing, "BR", tang
        s -= arc

        if s < sw:
            pos = pygame.Vector2(L.right - r - s, L.bottom)
            return pos, "bottom", None, pygame.Vector2(-self.dirn, 0)
        s -= sw

        if s < arc:
            theta = 0.5 * math.pi + (s / r)
            center = pygame.Vector2(L.left + r, L.bottom - r)
            pos = center + pygame.Vector2(math.cos(theta) * r, math.sin(theta) * r)
            tang = pygame.Vector2(-math.sin(theta), math.cos(theta)) * self.dirn
            facing = "bottom" if abs(tang.x) >= abs(tang.y) else "left"
            return pos, facing, "BL", tang
        s -= arc

        if s < sh:
            pos = pygame.Vector2(L.left, L.bottom - r - s)
            return pos, "left", None, pygame.Vector2(0, -self.dirn)
        s -= sh

        theta = math.pi + (s / r)
        center = pygame.Vector2(L.left + r, L.top + r)
        pos = center + pygame.Vector2(math.cos(theta) * r, math.sin(theta) * r)
        tang = pygame.Vector2(-math.sin(theta), math.cos(theta)) * self.dirn
        facing = "top" if abs(tang.x) >= abs(tang.y) else "left"
        return pos, facing, "TL", tang

    def _find_closest_s_to_point(self, target: pygame.Vector2, samples: int = 180) -> float:
        _, _, _, _, total = self._rounded_orbit_metrics()
        best_s = self.s
        best_d = float("inf")
        for i in range(samples):
            cand_s = (total * i) / samples
            cand_p, _, _, _ = self._perim(cand_s)
            d = (cand_p - target).length_squared()
            if d < best_d:
                best_d = d
                best_s = cand_s
        return best_s

    def _place(self) -> None:
        self.pos, self.facing, self.corner_zone, self.move_vec = self._perim(self.s)

    def _start_assembling(self) -> None:
        _, _, sw, _, _ = self._rounded_orbit_metrics()
        self.s = sw * 0.5
        target, facing, _, _ = self._perim(self.s)
        self.facing = facing
        self.corner_zone = None
        self._visual_backwards = False
        self.pos = target.copy()
        self._to = target.copy()
        self._set(St.ASSEMBLING)

    def _tick_assembling(self, player, bombs) -> None:
        self.pos = self._to.copy()
        self.facing = "top"
        self.corner_zone = None
        if self.timer >= ASSEMBLE_TOTAL_FRAMES:
            self._place()
            self.orbit_timer = 0
            self._set(St.MOVING)

    def _tick_moving(self, player, bombs) -> None:
        self._visual_backwards = False
        _, _, _, _, total = self._rounded_orbit_metrics()

        if self.in_second_pattern and self._pattern2_stage == "orbiting_to_glove_wall":
            step = TRAVEL_SPEED * GLOVE_ORBIT_APPROACH_MULT * self.speed_mult
            self.s = (self.s + self.dirn * step) % total
            self._place()
            if (self.pos - self._to).length() <= max(step * 1.15, T * 0.45):
                self.pos = self._to.copy()
                self.facing = self._origin_wall_side
                self.corner_zone = None
                self._pattern2_stage = "gloves_only"
                self._gloves_reversing = False
                self.telegraph = []
                self._launch_swapping_gloves()
                self._set(St.ATTACKING_GLOVES)
            return

        if self.in_second_pattern and self._pattern2_stage == "relocating_for_fire":
            step = TRAVEL_SPEED * FIRE_ORBIT_APPROACH_MULT * self.speed_mult
            self.s = (self.s + self.dirn * step) % total
            self._place()
            if (self.pos - self._to).length() <= max(step * 1.15, T * 0.45):
                self.pos = self._to.copy()
                self.facing = self._fire_side
                self.corner_zone = None
                self._launch_snaking_chains_from_side()
                self._pattern2_stage = "chains_active"
                self._set(St.ATTACKING_GLOVES)
            return

        step = TRAVEL_SPEED * self.speed_mult * (1.0 + 0.04 * self.hits_taken)
        self.orbit_timer += 1

        if self.in_second_pattern:
            if self._pattern2_stage == "idle" and self.gloves_ready and not self.gloves and not self.chains:
                if self.orbit_timer >= ORBIT_TIME_BEFORE_DASH * 0.65:
                    self._begin_closest_wall_glove_attack()
                    return
        else:
            if self.orbit_timer >= ORBIT_TIME_BEFORE_DASH:
                self._begin_dash_preparation()
                return

        self.s = (self.s + self.dirn * step) % total
        self._place()

    def _tick_exposed(self, player, bombs) -> None:
        if self.timer >= EXPOSE_FRAMES:
            self._set(St.MOVING)

    def _begin_dash_preparation(self) -> None:
        self.corner_zone = None
        self._visual_backwards = True
        self._from = self.pos.copy()
        out = pygame.Vector2(OUT_VEC[self.facing])
        if out.length_squared() == 0:
            out = pygame.Vector2(0, -1)
        self._to = self.pos + out * (T * 4.5)
        self._dash_phase = 1
        self._set(St.ATTACK_PREPARATION)

    def _tick_attack_preparation(self, player, bombs) -> None:
        t = min(1.0, self.timer / PREP_RETREAT_FRAMES)
        ease = t * t * (3 - 2 * t)
        self.pos = self._from.lerp(self._to, ease)
        if t >= 1.0:
            self._visual_backwards = False
            self._start_dash_1()

    def _start_dash_1(self) -> None:
        a = self.arena
        self._dash_phase = 1
        lane_y = float(a.bottom - T * 1.8)
        start = pygame.Vector2(a.left - T * 3.5, lane_y)
        end = pygame.Vector2(a.right + T * 3.5, lane_y)
        self.pos = start.copy()
        self._dash_waypoints = [end]
        self._dash_idx = 0
        self.corner_zone = None
        self._visual_backwards = False
        self.move_vec = pygame.Vector2(1, 0)
        self.facing = "left"
        self._set(St.DASHING)

    def _start_dash_2(self) -> None:
        a = self.arena
        self._dash_phase = 2
        lane_y = float(a.top + T * 1.8)
        start = pygame.Vector2(a.right + T * 3.5, lane_y)
        end = pygame.Vector2(a.left - T * 3.5, lane_y)
        self.pos = start.copy()
        self._dash_waypoints = [end]
        self._dash_idx = 0
        self.corner_zone = None
        self._visual_backwards = False
        self.move_vec = pygame.Vector2(-1, 0)
        self.facing = "right"
        self._set(St.DASHING)

    def _tick_dashing(self, player, bombs) -> None:
        if self._dash_idx >= len(self._dash_waypoints):
            if self._dash_phase == 1:
                self._start_dash_2()
            else:
                self._start_repositioning()
            return

        target = self._dash_waypoints[self._dash_idx]
        delta = target - self.pos
        dist = delta.length()
        step = DASH_SPEED * self.speed_mult

        if dist <= step:
            self.pos = target.copy()
            self._dash_idx += 1
        else:
            self.pos.x += (1.0 if delta.x >= 0 else -1.0) * step
            self.pos.y = target.y

    def _start_repositioning(self) -> None:
        _, _, sw, _, _ = self._rounded_orbit_metrics()
        self.s = sw * 0.5
        orbit_target, _, _, _ = self._perim(self.s)
        self._from = pygame.Vector2(self.arena.centerx, self.arena.bottom + T * 3.5)
        self.pos = self._from.copy()
        self._to = orbit_target
        self.corner_zone = None
        self.facing = "bottom"
        self._set(St.REPOSITIONING)

    def _tick_repositioning(self, player, bombs) -> None:
        t = min(1.0, self.timer / REPOSITION_FRAMES)
        ease = t * t * (3 - 2 * t)
        self.pos = self._from.lerp(self._to, ease)
        self.facing = "bottom" if t < 0.75 else "top"
        if t >= 1.0:
            self._place()
            self.orbit_timer = 0
            self._set(St.MOVING)

    def _begin_closest_wall_glove_attack(self) -> None:
        """Escolhe o ponto da parede mais próxima do jogador e dá a volta até lá."""
        L = self._lane_rect()
        px, py = self._player_pos.x, self._player_pos.y
        candidates = {
            "left": abs(px - L.left),
            "right": abs(px - L.right),
            "top": abs(py - L.top),
            "bottom": abs(py - L.bottom),
        }
        closest = min(candidates, key=candidates.get)
        self._origin_wall_side = closest

        if closest == "left":
            ideal = pygame.Vector2(float(L.left), max(float(L.top), min(float(L.bottom), py)))
        elif closest == "right":
            ideal = pygame.Vector2(float(L.right), max(float(L.top), min(float(L.bottom), py)))
        elif closest == "top":
            ideal = pygame.Vector2(max(float(L.left), min(float(L.right), px)), float(L.top))
        else:
            ideal = pygame.Vector2(max(float(L.left), min(float(L.right), px)), float(L.bottom))

        target_s = self._find_closest_s_to_point(ideal)
        snapped_pos, snapped_facing, _, _ = self._perim(target_s)
        self._to = snapped_pos.copy()
        self._origin_wall_pos = snapped_pos.copy()
        self._origin_wall_side = snapped_facing
        self._pattern2_stage = "orbiting_to_glove_wall"
        self._gloves_reversing = False
        self.telegraph = []
        self._set(St.MOVING)

    def _launch_swapping_gloves(self) -> None:
        """Dispara os punhos para a frente e faz com que troquem de posição no centro da arena."""
        L = self._lane_rect()
        face = self.face
        lateral = face.rotate(90)
        lane = GLOVE_LANE_TILES * T
        center = pygame.Vector2(float(L.centerx), float(L.centery))
        far_dist = (L.w if face.x else L.h) + T * 0.6
        speed = GLOVE_SPEED * self.proj_speed_mult

        self.gloves = []
        for sign in (-1, 1):
            start = self.pos + face * (T * 0.78) + lateral * (sign * lane)
            swap_pt = center + lateral * (sign * T * 0.45)
            end_pt = self.pos + face * far_dist - lateral * (sign * lane)
            self.gloves.append(Glove([start, swap_pt, end_pt], speed))
        self.gloves_ready = False

    def _all_corridor_ys(self) -> list[float]:
        """Retorna todas as linhas navegáveis (corredores) da arena de forma determinística."""
        a = self.arena
        if self.level is not None:
            grid = self.level.grid
            first_col = max(0, a.left // T)
            last_col = min(len(grid[0]), a.right // T)
            first_row = max(0, a.top // T)
            last_row = min(len(grid), a.bottom // T)
            rows = [
                r
                for r in range(first_row, last_row)
                if all(grid[r][c] not in SOLID_TILES for c in range(first_col, last_col))
            ]
            if rows:
                return [round((r + 0.5) * T, 2) for r in rows]
        ys: list[float] = []
        y = float(a.top + T * 0.5)
        while y < a.bottom:
            ys.append(round(y, 2))
            y += float(T)
        return ys or [round(float(a.centery), 2)]

    def _build_snake_from_corner(
        self,
        start_pt: pygame.Vector2,
        start_right: bool,
        corridors_top_to_bottom: bool,
    ) -> list[pygame.Vector2]:
        """Parte de um canto/lado e serpenteia por todos os corredores até o lado oposto."""
        a = self.arena
        ys = self._all_corridor_ys()
        if not corridors_top_to_bottom:
            ys = list(reversed(ys))

        left_x = round(float(a.left + T * 0.4), 2)
        right_x = round(float(a.right - T * 0.4), 2)
        pts: list[pygame.Vector2] = [pygame.Vector2(round(start_pt.x, 2), round(start_pt.y, 2))]
        going_right = start_right

        for idx, y in enumerate(ys):
            if idx == 0:
                end_x = right_x if going_right else left_x
                pts.append(pygame.Vector2(end_x, y))
            else:
                start_x = left_x if going_right else right_x
                end_x = right_x if going_right else left_x
                pts.append(pygame.Vector2(start_x, y))
                pts.append(pygame.Vector2(end_x, y))

            if idx < len(ys) - 1:
                next_y = ys[idx + 1]
                pts.append(pygame.Vector2(end_x, next_y))
                going_right = not going_right

        return pts

    def _prepare_side_fire_target(self) -> None:
        """Define um dos lados da arena (alinhado com a grade) para alcançá-lo pela volta."""
        L = self._lane_rect()
        a = self.arena
        ys = self._all_corridor_ys()
        top_y = ys[0] if ys else round(float(a.top + T * 0.5), 2)
        bot_y = ys[-1] if ys else round(float(a.bottom - T * 0.5), 2)

        side = "left" if self._player_pos.x <= a.centerx else "right"
        if side == self._fire_side and self.hits_taken % 2 == 1:
            side = "right" if side == "left" else "left"
        self._fire_side = side

        side_x = round(float(L.left if side == "left" else L.right), 2)
        self._fire_spawn_top = pygame.Vector2(side_x, top_y)
        self._fire_spawn_bot = pygame.Vector2(side_x, bot_y)
        ideal_side_pos = pygame.Vector2(side_x, round(float(L.centery), 2))
        target_s = self._find_closest_s_to_point(ideal_side_pos)
        snapped_pos, _, _, _ = self._perim(target_s)
        self._to = snapped_pos.copy()

    def _launch_snaking_chains_from_side(self) -> None:
        """Lança 2 correntes (5 foguinhos cada) pelos cantos do lado escolhido até o outro lado."""
        speed = CHAIN_SPEED * self.proj_speed_mult
        use_red = self.is_enraged
        from_left = self._fire_side == "left"

        wp_top = self._build_snake_from_corner(
            self._fire_spawn_top,
            start_right=from_left,
            corridors_top_to_bottom=True,
        )
        wp_bot = self._build_snake_from_corner(
            self._fire_spawn_bot,
            start_right=from_left,
            corridors_top_to_bottom=False,
        )
        self.chains.append(FireChain(waypoints=wp_top, speed=speed, red_mode=use_red))
        self.chains.append(FireChain(waypoints=wp_bot, speed=speed, red_mode=use_red))

    def _tick_attacking_gloves(self, player, bombs) -> None:
        if self._pattern2_stage == "gloves_only":
            all_gloves_done = not self.gloves or all(g.parked_at_end or g.done for g in self.gloves)
            if all_gloves_done or self.timer >= FIST_PHASE_MAX_FRAMES:
                self._prepare_side_fire_target()
                self._pattern2_stage = "relocating_for_fire"
                self._set(St.MOVING)
        elif self._pattern2_stage == "chains_active":
            if not self.chains:
                self._to = self._origin_wall_pos.copy()
                self.facing = self._origin_wall_side
                self._pattern2_stage = "returning_to_wall"
                self._gloves_reversing = True
                for g in self.gloves:
                    g.start_reverse(GLOVE_REVERSE_SPEED)
                self._set(St.RETURNING)

    def _tick_returning(self, player, bombs) -> None:
        step = (TRAVEL_SPEED * 1.4) * self.speed_mult
        delta = self._to - self.pos
        dist = delta.length()
        if dist > step:
            self.pos += delta.normalize() * step
        else:
            self.pos = self._to.copy()
            self.facing = self._origin_wall_side
            if not self._gloves_reversing:
                self._gloves_reversing = True
                for g in self.gloves:
                    g.start_reverse(GLOVE_REVERSE_SPEED)
            if not self.gloves and self.timer >= RETURN_ARMS_FRAMES:
                self.s = self._find_closest_s_to_point(self.pos)
                self._place()
                self._pattern2_stage = "idle"
                self.orbit_timer = 0
                self._set(St.MOVING)

    def _tick_transforming(self, player, bombs) -> None:
        white_start = DESTROY_FRAMES - WHITE_SCREEN_FRAMES
        if self.timer >= white_start:
            self.flash_alpha = 255
        if self.timer >= DESTROY_FRAMES:
            self.flash_alpha = 255
            self.form = 2
            self.hp = self.form_hp
            self.hurt_frames = 0
            self.air_h = 1.0
            self.dir = (0, 1)
            self.last_dir = (1, 0)
            self.gloves.clear()
            self.chains.clear()
            self.embers.clear()
            cols = len(self.level.grid[0]) if self.level else 11
            rows = len(self.level.grid) if self.level else 13
            target = self._tc(cols // 2, rows // 2)
            self._from = pygame.Vector2(target.x, max(float(self.arena.top + T * 0.5), target.y - T * 2.2))
            self.pos = self._from.copy()
            self._to = target
            if player is not None and hasattr(player, "spawn_pos"):
                player.rect.center = (round(player.spawn_pos.x), round(player.spawn_pos.y))
            elif player is not None and hasattr(player, "pos"):
                player.pos = pygame.Vector2(player.pos)
            self._set(St.RISE)

    # ==================================================================
    # FORMA 2 - CÁPSULA VOADORA
    # ==================================================================
    def _has_active_own_bombs(self, bombs) -> bool:
        if any(not getattr(b, "finished", False) for b in self.own_bombs):
            return True
        if bombs:
            for b in bombs:
                if any(b is o for o in self.own_bombs) and not getattr(b, "finished", False):
                    return True
        return False

    def _tick_rise(self, player, bombs) -> None:
        t = min(1.0, self.timer / RISE_FRAMES)
        ease = t * t * (3 - 2 * t)
        self.pos = self._from.lerp(self._to, ease)
        self.air_h = max(0.0, 1.0 - ease)
        if t >= 1.0:
            self.pos = self._to.copy()
            self.air_h = 0.0
            self.fly_cooldown = GROUND_MIN_FRAMES
            self.dir = (0, 0)
            self._snap_to_tile()
            self._set(St.CHASE)

    def _free(self, col: int, row: int, bombs) -> bool:
        grid = self.level.grid
        if not (0 <= row < len(grid) and 0 <= col < len(grid[0])) or grid[row][col] in SOLID_TILES:
            return False
        for b in bombs or []:
            if not b.exploding and not b.finished and b.rect.centerx // T == col and b.rect.centery // T == row:
                return False
        return True

    def _bfs_step(self, start, goal, bombs):
        if start == goal:
            return None
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            for dc, dr in DIRS:
                nxt = (cur[0] + dc, cur[1] + dr)
                if nxt in prev:
                    continue
                if nxt != goal and not self._free(nxt[0], nxt[1], bombs):
                    continue
                if nxt == goal and not (0 <= nxt[1] < len(self.level.grid) and 0 <= nxt[0] < len(self.level.grid[0])):
                    continue
                prev[nxt] = cur
                q.append(nxt)
        if goal not in prev:
            return None
        node = goal
        while prev[node] is not None and prev[node] != start:
            node = prev[node]
        return (node[0] - start[0], node[1] - start[1])

    def _bomb_ahead(self, bombs) -> bool:
        if self.dir == (0, 0) or not bombs:
            return False
        c, r = self._tile()
        for n in range(1, BOMB_SIGHT_TILES + 1):
            cc, rr = c + self.dir[0] * n, r + self.dir[1] * n
            if not (0 <= rr < len(self.level.grid) and 0 <= cc < len(self.level.grid[0])):
                return False
            if self.level.grid[rr][cc] in SOLID_TILES:
                return False
            for b in bombs:
                if not b.exploding and not b.finished and b.rect.centerx // T == cc and b.rect.centery // T == rr:
                    return not any(b is o for o in self.own_bombs)
        return False

    def _tick_chase(self, player, bombs) -> None:
        self.air_h = 0.0
        if self.level is None:
            return
        if self.move_t >= 1.0:
            self.pos = self._to.copy() if self.timer > 1 else self._tc(*self._tile())
            if self.fly_cooldown <= 0 and player is not None:
                pc, pr = player.rect.centerx / T, player.rect.centery / T
                bc, br = self.pos.x / T, self.pos.y / T
                if math.hypot(pc - bc, pr - br) <= RETREAT_DISTANCE_TILES:
                    self._begin_lift("retreat", player)
                    return
                if self._bomb_ahead(bombs):
                    self._begin_lift("spit", player)
                    return
            self._choose_step(player, bombs)
        if self.dir != (0, 0):
            rage_mult = ENRAGED_CHASE_MULT if self.is_enraged else 1.0
            self.move_t = min(1.0, self.move_t + (CHASE_SPEED * rage_mult * self.speed_mult) / T)
            self.pos = self._from.lerp(self._to, self.move_t)

    def _choose_step(self, player, bombs) -> None:
        here = self._tile(self._to)
        step = None
        if player is not None:
            goal = (player.rect.centerx // T, player.rect.centery // T)
            step = self._bfs_step(here, goal, bombs)
        if step is None:
            opts = [d for d in DIRS if self._free(here[0] + d[0], here[1] + d[1], bombs)]
            step = random.choice(opts) if opts else None
        if step is None or not self._free(here[0] + step[0], here[1] + step[1], bombs):
            self.dir, self.move_t = (0, 0), 1.0
            return
        self.dir = step
        if step[0] != 0:
            self.last_dir = (step[0], 0)
        self._from = self._tc(*here)
        self._to = self._tc(here[0] + step[0], here[1] + step[1])
        self.move_t = 0.0

    def _snap_to_tile(self) -> None:
        self.pos = self._tc(*self._tile())
        self.move_t = 1.0
        self._to = self.pos.copy()
        self._from = self.pos.copy()

    def _begin_lift(self, kind: str, player) -> None:
        self._snap_to_tile()
        self.fly_kind = kind
        if kind == "retreat":
            self._plan_flight(player)
        self._set(St.LIFT)

    def _plan_flight(self, player) -> None:
        cols, rows = len(self.level.grid[0]), len(self.level.grid)
        corners = [(1, 1), (cols - 2, 1), (1, rows - 2), (cols - 2, rows - 2)]
        pc, pr = player.rect.centerx // T, player.rect.centery // T
        corners.sort(key=lambda p: -(abs(p[0] - pc) + abs(p[1] - pr)))
        tc, tr = random.choice(corners[:2])
        c, r = self._tile()
        mid = (tc, r) if self.level.grid[r][tc] not in SOLID_TILES and r % 2 == 1 else (c, tr)
        self.fly_path = [self._tc(*mid), self._tc(tc, tr)]
        self.fly_tiles = 0
        self.fly_last_tile = (-1, -1)

    def _tick_lift(self, player, bombs) -> None:
        self.air_h = min(1.0, self.timer / LIFT_FRAMES)
        if self.timer >= LIFT_FRAMES:
            self._set(St.FLY if self.fly_kind == "retreat" else St.SPIT)

    def _tick_fly(self, player, bombs) -> None:
        self.air_h = 1.0
        step = FLY_SPEED * self.speed_mult
        while step > 0 and self.fly_path:
            delta = self.fly_path[0] - self.pos
            dist = delta.length()
            if dist <= step:
                self.pos = self.fly_path.pop(0)
                step -= dist
            else:
                self.pos += delta.normalize() * step
                self.dir = (
                    1 if delta.x > 0.1 else -1 if delta.x < -0.1 else 0,
                    1 if delta.y > 0.1 else -1 if delta.y < -0.1 else 0,
                )
                if self.dir[0] != 0:
                    self.last_dir = (self.dir[0], 0)
                step = 0
        tile = self._tile()
        if tile != self.fly_last_tile:
            self.fly_last_tile = tile
            if self.fly_tiles % BOMB_EVERY_TILES == 0:
                self._drop_bomb(bombs)
            self.fly_tiles += 1
        if not self.fly_path:
            self._snap_to_tile()
            self._set(St.LAND)

    def _drop_bomb(self, bombs) -> None:
        if bombs is None or self.level is None:
            return
        c, r = self._tile()
        if not self.level.is_walkable(c, r):
            return
        if any(b.rect.centerx // T == c and b.rect.centery // T == r for b in bombs):
            return
        bomb = Bomb(c, r, BOMB_RANGE)
        bombs.append(bomb)
        self.own_bombs.append(bomb)

    def _tick_spit(self, player, bombs) -> None:
        self.air_h = 1.0
        if self.timer == 12:
            for dc, dr in DIRS:
                self.chains.append(
                    FireChain(
                        origin=self.pos,
                        direction=(dc, dr),
                        speed=FOUR_FIRE_SPEED * self.proj_speed_mult,
                        stop_at_walls=True,
                        red_mode=self.is_enraged,
                    )
                )
        if self.timer >= SPIT_FRAMES:
            self._set(St.LAND)

    def _tick_land(self, player, bombs) -> None:
        if self._has_active_own_bombs(bombs):
            self.air_h = 0.85 + 0.08 * math.sin(self.anim_tick * 0.18)
            self.timer = 0
            return

        self.air_h = max(0.0, 0.5 * (1.0 - self.timer / LAND_FRAMES))
        if self.timer >= LAND_FRAMES:
            self.air_h = 0.0
            self.fly_cooldown = GROUND_MIN_FRAMES
            self.dir = (0, 0)
            self._snap_to_tile()
            self._set(St.CHASE)

    def _tick_dying(self, player, bombs) -> None:
        if self.timer >= DYING_FRAMES:
            self.alive = False

    # ==================================================================
    # DESENHO E ÂNCORAS VISUAIS
    # ==================================================================
    def _spr(
        self,
        name: str,
        w: int,
        h: int,
        flip_x: bool = False,
        flip_y: bool = False,
        angle: float = 0.0,
        rage: bool = False,
    ):
        base = self.sprites.get(name)
        if base is None:
            return None
        key = (name, w, h, flip_x, flip_y, round(angle, 1), rage)
        img = self._scaled.get(key)
        if img is None:
            img = pygame.transform.scale(base, (w, h))
            if flip_x or flip_y:
                img = pygame.transform.flip(img, flip_x, flip_y)
            if angle != 0.0:
                img = pygame.transform.rotate(img, angle)
            if rage:
                img = apply_rage_palette(img)
            self._scaled[key] = img
        return img

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive:
            return
        for r in self.telegraph:
            ov = pygame.Surface(r.size, pygame.SRCALPHA)
            ov.fill((255, 140, 40, 60 + int(40 * abs(math.sin(self.anim_tick * 0.2)))))
            surface.blit(ov, r.topleft)
        for emb in self.embers:
            emb.draw(surface, self._spr)
        for c in self.chains:
            c.draw(surface, self._spr)
        for g in self.gloves:
            g.draw(surface, self._spr)

        hide_for_flash = self.form == 1 and self.state == St.TRANSFORMING and self.flash_alpha > 190
        blink = self.hurt_frames > 0 and (self.hurt_frames // 3) % 2 == 0 and self.state not in (St.TRANSFORMING, St.DYING)

        if not hide_for_flash and not blink:
            if self.form == 1:
                if self.state == St.ASSEMBLING:
                    self._draw_assembling(surface)
                else:
                    self._draw_giant(surface)
            else:
                self._draw_small(surface)

        if self.flash_alpha > 0:
            flash = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            flash.fill((255, 255, 255, self.flash_alpha))
            surface.blit(flash, (0, 0))

    def _render_top_assembly_surface(self, W: int, D: int, rage: bool = False, attack_arms: bool = False) -> pygame.Surface:
        sc = GIANT_SCALE
        pad = int(T * 2.8 * sc)
        canvas = pygame.Surface((W + pad * 2, D + pad * 2), pygame.SRCALPHA)
        cx, cy = canvas.get_width() // 2, canvas.get_height() // 2
        v = self.assembly["vertical"]

        body = self._spr("giant_down", W, D, rage=rage)
        if body:
            canvas.blit(body, body.get_rect(center=(cx, cy)))

        if attack_arms:
            gl_spr_name = v.get("glove_spr", "glove_v")
            for sign in (-1, 1):
                sh_sz = int(T * v["shoulder_size"] * sc)
                sh_img = self._spr("shoulder", sh_sz, sh_sz, flip_x=(sign < 0), rage=rage)
                if sh_img:
                    canvas.blit(
                        sh_img,
                        sh_img.get_rect(center=(round(cx + sign * T * v["shoulder_dx"] * sc), round(cy + T * v["shoulder_dy"] * sc))),
                    )

                arm_sz = int(T * v["arm_size"] * sc)
                arm_img = self._spr("arm_h", arm_sz, arm_sz, flip_x=(sign < 0), rage=rage)
                if arm_img:
                    canvas.blit(
                        arm_img,
                        arm_img.get_rect(center=(round(cx + sign * T * v["arm_dx"] * sc), round(cy + T * v["arm_dy"] * sc))),
                    )

                if self.gloves_ready:
                    gl_sz = int(T * v["glove_size"] * sc)
                    gl_img = self._spr(gl_spr_name, gl_sz, gl_sz, flip_x=(sign < 0), rage=rage)
                    if gl_img:
                        canvas.blit(
                            gl_img,
                            gl_img.get_rect(center=(round(cx + sign * T * v["glove_dx"] * sc), round(cy + T * v["glove_dy"] * sc))),
                        )
        else:
            arm_w = int(T * v.get("normal_arm_w", 1.22) * sc)
            arm_h = int(T * v.get("normal_arm_h", 1.72) * sc)
            arm_dx = T * v.get("normal_arm_dx", 1.36) * sc
            arm_dy = T * v.get("normal_arm_dy", 0.24) * sc
            arm_ang = float(v.get("normal_arm_angle", 38.0))
            for sign in (-1, 1):
                is_right = sign > 0
                arm_img = self._spr(
                    "giant_diag",
                    arm_w,
                    arm_h,
                    flip_x=is_right,
                    angle=(-arm_ang if is_right else arm_ang),
                    rage=rage,
                )
                if arm_img:
                    canvas.blit(
                        arm_img,
                        arm_img.get_rect(center=(round(cx + sign * arm_dx), round(cy + arm_dy))),
                    )

        cap_sz = int(T * v["cap_size"] * sc)
        cap_img = self._spr(v.get("cap_top_spr", "cap_front"), cap_sz, cap_sz, rage=rage)
        if cap_img:
            canvas.blit(cap_img, cap_img.get_rect(center=(round(cx + T * v["cap_dx"] * sc), round(cy + T * v["cap_dy"] * sc))))

        return canvas

    def _draw_assembling(self, surface: pygame.Surface) -> None:
        """Monta o chassi, depois os braços laterais, e encaixa a cápsula por último antes da batalha."""
        sc = GIANT_SCALE
        cx, cy = round(self.pos.x), round(self.pos.y)
        W, D = int(GIANT_WIDTH_TILES * T * sc), int(GIANT_DEPTH_TILES * T * sc)
        v = self.assembly["vertical"]
        t = self.timer

        p_body = min(1.0, t / 35.0)
        body_y = round(cy - (1.0 - p_body) * T * 3.5 * sc)
        body = self._spr("giant_down", W, D)
        if body:
            surface.blit(body, body.get_rect(center=(cx, body_y)))

        if t >= 25:
            p_arm = min(1.0, (t - 25) / 55.0)
            arm_w = int(T * v.get("normal_arm_w", 1.22) * sc)
            arm_h = int(T * v.get("normal_arm_h", 1.72) * sc)
            arm_dx = T * v.get("normal_arm_dx", 1.36) * sc
            arm_dy = T * v.get("normal_arm_dy", 0.24) * sc
            arm_ang = float(v.get("normal_arm_angle", 38.0))
            for sign in (-1, 1):
                is_right = sign > 0
                ax = round(cx + sign * (arm_dx + (1.0 - p_arm) * T * 2.2 * sc))
                ay = round(cy + arm_dy)
                arm_img = self._spr(
                    "giant_diag",
                    arm_w,
                    arm_h,
                    flip_x=is_right,
                    angle=(-arm_ang if is_right else arm_ang),
                )
                if arm_img:
                    surface.blit(arm_img, arm_img.get_rect(center=(ax, ay)))

        if t >= 75:
            p_cap = min(1.0, (t - 75) / 65.0)
            cap_sz = int(T * v["cap_size"] * sc)
            cap_target_y = cy + T * v["cap_dy"] * sc
            cap_y = round(cap_target_y - (1.0 - p_cap) * T * 3.0 * sc)
            cap = self._spr(v.get("cap_top_spr", "cap_front"), cap_sz, cap_sz)
            if cap:
                surface.blit(cap, cap.get_rect(center=(round(cx + T * v["cap_dx"] * sc), cap_y)))

    def _draw_giant(self, surface: pygame.Surface) -> None:
        sc = GIANT_SCALE
        cx, cy = round(self.pos.x), round(self.pos.y)
        if self.state == St.TRANSFORMING:
            cx += random.randint(-3, 3)
            cy += random.randint(-3, 3)

        rage = self.is_enraged
        attack_arms_mode = (
            self.state in (St.ATTACKING_GLOVES, St.RETURNING)
            or not self.gloves_ready
            or bool(self.gloves)
        )

        W, D = int(GIANT_WIDTH_TILES * T * sc), int(GIANT_DEPTH_TILES * T * sc)
        corner = self.corner_zone if not attack_arms_mode else None
        f = self.facing

        if corner:
            dcfg = self.assembly["diag"]
            default_angles = {"TL": 45.0, "TR": -45.0, "BL": 135.0, "BR": -135.0}
            raw_val = dcfg.get(corner, default_angles[corner])
            if isinstance(raw_val, dict):
                ang = float(raw_val.get("angle", default_angles[corner]))
            else:
                ang = float(raw_val)
            top_assembled = self._render_top_assembly_surface(W, D, rage=rage, attack_arms=False)
            rotated = pygame.transform.rotate(top_assembled, ang)
            surface.blit(rotated, rotated.get_rect(center=(cx, cy)))

        elif f in ("top", "bottom"):
            is_bottom = (f == "bottom") if not self._visual_backwards else (f == "top")
            top_assembled = self._render_top_assembly_surface(W, D, rage=rage, attack_arms=attack_arms_mode)
            if is_bottom:
                top_assembled = pygame.transform.rotate(top_assembled, 180.0)
            surface.blit(top_assembled, top_assembled.get_rect(center=(cx, cy)))

        else:
            scfg = self.assembly["side"]
            use_left = (f == "left") if not self._visual_backwards else (f == "right")
            ang = float(scfg.get("left_angle", 90.0)) if use_left else float(scfg.get("right_angle", -90.0))
            top_assembled = self._render_top_assembly_surface(W, D, rage=rage, attack_arms=attack_arms_mode)
            rotated = pygame.transform.rotate(top_assembled, ang)
            surface.blit(rotated, rotated.get_rect(center=(cx, cy)))

    def _draw_small(self, surface: pygame.Surface) -> None:
        size = int(T * 1.5)
        cx, cy = round(self.pos.x), round(self.pos.y)
        rage = self.is_enraged

        if self.state == St.DYING:
            img = self._spr("cap_wreck", size, size, rage=False)
            if img is not None:
                surface.blit(img, img.get_rect(center=(cx, cy)))

            bounce_frames = 120
            progress = min(1.0, self.timer / bounce_frames)
            if progress < 1.0:
                bounce_h = abs(math.sin(progress * 3 * math.pi)) * ((1.0 - progress) ** 0.7) * (T * 1.45)
                dist_x = self.ko_dir * (T * 1.65) * progress
                air_idx = min(4, int(progress * 10) % 5)
                frame_name = DEFEAT_FRAMES[air_idx]
            else:
                bounce_h = 0.0
                dist_x = self.ko_dir * (T * 1.65)
                frame_name = "defeat_5"

            ko = self._spr(frame_name, int(T * 1.15), int(T * 1.05), flip_x=(self.ko_dir < 0), rage=False)
            pos = (round(self.ko_pos.x + dist_x), round(self.ko_pos.y - bounce_h))
            if ko is not None:
                surface.blit(ko, ko.get_rect(center=pos))
            return

        if self.air_h > 0.01:
            sh_w = max(8, int(T * (1.05 - 0.35 * self.air_h)))
            sh_h = max(4, int((T // 2) * (1.0 - 0.35 * self.air_h)))
            sh = pygame.Surface((sh_w, sh_h), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (0, 0, 0, int(115 * (1.0 - 0.4 * self.air_h))), sh.get_rect())
            surface.blit(sh, sh.get_rect(center=(cx, cy + T // 3)))
        cy -= int(self.air_h * T * 1.1)

        dx, dy = self.dir
        horiz_x = dx if dx != 0 else self.last_dir[0]
        flip_x = False

        if self.state == St.FLY and dx != 0 and dy != 0 and "cap_tilt" in self.sprites:
            name = "cap_tilt"
            flip_x = dx < 0
        elif abs(dx) > abs(dy) or (self.state == St.FLY and dx != 0):
            cy += int(round(math.sin(self.anim_tick * 0.25) * 1.5))
            if rage and "cap_hurt_side" in self.sprites:
                name = "cap_hurt_side"
                flip_x = horiz_x > 0
            else:
                name = "cap_side"
                flip_x = horiz_x > 0
        elif dy < 0:
            name = "cap_hurt_back" if (rage and "cap_hurt_back" in self.sprites) else "cap_back"
        else:
            name = "cap_hurt_front" if (rage and "cap_hurt_front" in self.sprites) else "cap_front"

        img = self._spr(name, size, size, flip_x=flip_x, rage=rage)
        if img is not None:
            surface.blit(img, img.get_rect(center=(cx, cy)))
        else:
            col = (225, 55, 35) if rage else (40, 120, 90)
            pygame.draw.circle(surface, col, (cx, cy), T // 2)
            pygame.draw.circle(surface, (255, 255, 255), (cx, cy), T // 2, 3)