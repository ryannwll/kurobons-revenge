"""DragonBoss (fases *-6) e BossProjectile para Kurobon's Revenge.

Forma 1 (hits 0..5): Dragão.
  - Hits 0..2: comportamento padrão e projéteis triplos progressivos.
  - Hits 3..5: Modo Fúria (paleta vermelho/laranja/amarelo, movimento mais rápido
    e fake-out para o lado oposto antes de disparar — projéteis intactos).
Hit 6: Transição.
  - Dragão treme e foge para fora do topo da tela.
  - Nevoeiro cobre a arena com silhueta preta do Kurobon e olhos vermelhos (apenas na frente).
Forma 2 (hits 6..11): Kurobon (usa black_bomber.png).
  - Anda no grid respeitando paredes, blocos e bombas (igual ao jogador).
  - Kit fixo: 4 bombas, fogo 2, velocidade nível 3 e chuta-bombas.
  - CPU tática focada em sobrevivência, fuga limpa, leitura do alcance do jogador e avanço.
  - Modo Fúria (hits 9..11): paleta de fúria, mais rápido e agressivo, sem se auto-explodir.
  - Na derrota: sprite fica -> néblina sobe -> silhueta animada com olhos vermelhos
    (apenas na frente) -> silhueta some primeiro -> néblina some e encerra.
"""

from __future__ import annotations

import math
import os
import random
from collections import deque

import pygame

from src.bomb import Bomb
from src.difficulty import scale_hp_ceil
from src.enemy import EnemyProjectile
from src.settings import TILE_FLOOR, TILE_SIZE

# ---------------------------------------------------------------------------
# PARÂMETROS DE BALANCEAMENTO E TEMPO (60 FPS)
# ---------------------------------------------------------------------------
PASSIVE_DURATION_FRAMES = 420  # ~7s a 60 FPS no modo passivo (Dragão)
MIN_SHOTS_BEFORE_PASSIVE = 2
MAX_SHOTS_BEFORE_PASSIVE = 5
MAX_PROGRESSION_HITS = 3

BOSS_TOTAL_HP = 12             # Teto global: 12 HP (6 dragão + 6 Kurobon)
DRAGON_RAGE_HITS = 3           # >= 3 hits: dragão fica vermelho, mais rápido e com fake-out
DRAGON_ESCAPE_HITS = 6         # 6º hit: dragão foge -> nevoeiro -> Kurobon
KUROBON_RAGE_HITS = 9          # >= 9 hits (últimos 3 HP): Kurobon entra em modo fúria

# Modo Fúria do Dragão (não altera velocidade/lógica dos projéteis)
RAGE_SPEED_MULT = 1.45
FAKE_OUT_FRAMES = 18             # duração curta do corte para o lado oposto antes do tiro
FAKE_OUT_DIST = TILE_SIZE * 1.15
RAGE_EXTRA_COOLDOWN_FRAMES = 45  # respiro extra entre fake-outs/tiros no Modo Fúria (~0,75s a 60 FPS)

# Sequência de entrada do Dragão (60 FPS): desce de cima com tremor, sem blackout
DRAGON_INTRO_DESCEND_FRAMES = 65     # ~1,1s descendo de cima até o centro da arena
DRAGON_INTRO_RUMBLE_FRAMES = 45      # ~0,75s de tremor imponente ao pousar no centro
DRAGON_STAND_STILL_FRAMES = 55       # ~0,9s antes de iniciar a batalha

# Transição Dragão -> Nevoeiro -> Kurobon (60 FPS)
DRAGON_SHAKE_FRAMES = 50             # ~0,83s tremendo antes de fugir
DRAGON_ESCAPE_FRAMES = 60            # 1,0s subindo para fora da tela
FOG_FADE_IN_FRAMES = 65              # ~1,1s nevoeiro subindo com calma
SILHOUETTE_HOLD_FRAMES = 175         # ~2,9s silhueta + olhos vermelhos em cena
FOG_FADE_OUT_FRAMES = 55             # ~0,9s nevoeiro dissipa revelando o Kurobon

# Encerramento dramático na derrota do Kurobon (60 FPS)
# 1) néblina sobe -> 2) silhueta aparece -> 3) silhueta some -> 4) néblina some
DEFEAT_FOG_IN_FRAMES = 75
DEFEAT_SILHOUETTE_IN_FRAMES = 45
DEFEAT_SILHOUETTE_HOLD_FRAMES = 95
DEFEAT_SILHOUETTE_OUT_FRAMES = 85
DEFEAT_FOG_OUT_FRAMES = 80

# Controle futuro: define se o jogador pode se posicionar durante a intro do boss
ALLOW_PLAYER_MOVE_DURING_INTRO = False

# Tamanho do sprite na tela (em tiles) e hitbox como fração do sprite.
BOSS_SPRITE_TILES = 3.5
BOSS_SPRITE_SIZE = int(TILE_SIZE * BOSS_SPRITE_TILES)
BOSS_HITBOX_W = 0.45
BOSS_HITBOX_H = 0.60

# Forma 2 (Kurobon) — Kit fixo: 4 Bombas, 2 Fogo, 3 Speed e Chuta-Bombas
KUROBON_SPRITE_SIZE = int(TILE_SIZE * 1.35)
KUROBON_HITBOX_SIZE = int(TILE_SIZE * 0.78)
KUROBON_MAX_BOMBS = 4
KUROBON_FIRE_RANGE = 2
KUROBON_SPEED_BASE = 2.15
KUROBON_RAGE_SPEED_MULT = 1.25
KUROBON_BOMB_COOLDOWN_NORMAL = 115
KUROBON_BOMB_COOLDOWN_RAGE = 64
KUROBON_HURT_FRAMES = 45

# CPU do Kurobon (ajuste fino)
KUROBON_BOMB_FUSE_FRAMES = 150        # AJUSTE para o pavio real da sua Bomb
KUROBON_ESCAPE_MARGIN_FRAMES = 25     # folga de segurança na fuga
KUROBON_PLAYER_ESCAPE_STEPS = 3       # tiles que assume que o jogador consegue andar antes de explodir
KUROBON_IMMUNE_TO_OWN_BOMBS = False    # False = ele pode tomar dano das próprias bombas

DIRS4 = ((0, 1), (0, -1), (-1, 0), (1, 0))

# Rampa de raiva (vermelho escuro -> vermelho vivo -> laranja -> amarelo)
RAGE_PALETTE_RAMP: tuple[tuple[int, int, int], ...] = (
    (78, 8, 12),
    (155, 18, 16),
    (224, 38, 18),
    (248, 92, 16),
    (255, 158, 24),
    (255, 224, 68),
)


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
            if lum < 0.14:
                nr, ng, nb = round(r * 0.75), round(g * 0.55), round(b * 0.55)
            else:
                nr, ng, nb = _sample_rage_color(lum)
            out.set_at((x, y), (nr, ng, nb, a))
    return out


def make_silhouette(
    surface: pygame.Surface,
    color: tuple[int, int, int, int] = (0, 0, 0, 255),
) -> pygame.Surface:
    """Gera uma silhueta sólida respeitando o recorte pixel-art e o canal alfa."""
    mask = pygame.mask.from_surface(surface)
    return mask.to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))


def _extract_row_sprites(sheet: pygame.Surface, y_start: int, y_end: int) -> list[pygame.Surface]:
    """Recorta automaticamente os sprites separados por transparência em uma faixa horizontal."""
    w = sheet.get_width()
    h = min(y_end, sheet.get_height())
    sub_strip = sheet.subsurface(pygame.Rect(0, y_start, w, h - y_start))
    temp = sub_strip.convert_alpha()
    has_transparent = False
    for sy in range(0, temp.get_height(), 4):
        for sx in range(0, temp.get_width(), 4):
            if temp.get_at((sx, sy))[3] < 200:
                has_transparent = True
                break
        if has_transparent:
            break
    if not has_transparent:
        for sy in range(temp.get_height()):
            for sx in range(temp.get_width()):
                r, g, b, _a = temp.get_at((sx, sy))
                if r > 245 and g > 245 and b > 245:
                    temp.set_at((sx, sy), (0, 0, 0, 0))

    col_has_px = [False] * w
    for sx in range(w):
        for sy in range(temp.get_height()):
            if temp.get_at((sx, sy))[3] > 20:
                col_has_px[sx] = True
                break

    sprites: list[pygame.Surface] = []
    in_sprite = False
    start_x = 0
    for sx in range(w):
        if col_has_px[sx] and not in_sprite:
            in_sprite = True
            start_x = sx
        elif not col_has_px[sx] and in_sprite:
            in_sprite = False
            if sx - start_x >= 6:
                crop = temp.subsurface(pygame.Rect(start_x, 0, sx - start_x, temp.get_height())).copy()
                bbox = crop.get_bounding_rect()
                if bbox.w > 4 and bbox.h > 4:
                    sprites.append(crop.subsurface(bbox).copy())
    if in_sprite and w - start_x >= 6:
        crop = temp.subsurface(pygame.Rect(start_x, 0, w - start_x, temp.get_height())).copy()
        bbox = crop.get_bounding_rect()
        if bbox.w > 4 and bbox.h > 4:
            sprites.append(crop.subsurface(bbox).copy())
    return sprites


def load_kurobon_sprites() -> dict[str, list[pygame.Surface]]:
    """Carrega black_bomber.png e organiza os quadros da linha 1 (frente, lado, costas)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(here, "assets", "sprites", "black_bomber.png"),
        os.path.join(here, "assets", "black_bomber.png"),
        os.path.join(here, "black_bomber.png"),
    ]
    path = next((p for p in candidates if os.path.isfile(p)), None)
    if not path:
        return {}
    sheet = pygame.image.load(path).convert_alpha()
    row_h = max(1, sheet.get_height() // 3)
    row1 = _extract_row_sprites(sheet, 0, row_h)
    if len(row1) >= 9:
        return {
            "front": row1[0:3],
            "side": row1[3:6],
            "back": row1[6:9],
        }
    if row1:
        return {"front": row1, "side": row1, "back": row1}
    return {}


class BossProjectile(EnemyProjectile):
    """Projétil do boss: bolinha vermelha do item2.png, com hitbox do tamanho do sprite."""

    _frames: list[pygame.Surface] = []
    _loaded: bool = False

    _SRC_RECT = pygame.Rect(144, 38, 10, 10)
    _BG_COLOR = (112, 136, 88)

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        radius: int = 8,
        visual_size: int = 18,
    ) -> None:
        super().__init__(x=x, y=y, vx=vx, vy=vy, radius=radius)
        self.visual_size = visual_size
        self.anim_tick = 0
        self._ensure_frames_loaded()

    @classmethod
    def _ensure_frames_loaded(cls) -> None:
        if cls._loaded:
            return
        cls._loaded = True

        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates = [
            os.path.join(here, "assets", "sprites", "item2.png"),
            os.path.join(here, "assets", "item2.png"),
            os.path.join(here, "item2.png"),
        ]
        path = next((p for p in candidates if os.path.isfile(p)), None)
        if not path:
            return

        sheet = pygame.image.load(path).convert_alpha()
        sub = sheet.subsurface(cls._SRC_RECT).copy()

        for px in range(sub.get_width()):
            for py in range(sub.get_height()):
                r, g, b, _a = sub.get_at((px, py))
                if (r, g, b) == cls._BG_COLOR:
                    sub.set_at((px, py), (0, 0, 0, 0))

        cls._frames = [sub]

    def update(self, level_grid: list[list[int]]) -> None:
        if not self.active:
            return
        self.anim_tick += 1
        self.x += self.vx
        self.y += self.vy
        self.rect.center = (round(self.x), round(self.y))

        rows = len(level_grid)
        cols = len(level_grid[0]) if rows else 0
        map_w = cols * TILE_SIZE
        map_h = rows * TILE_SIZE

        if (
            self.x + self.radius < 0
            or self.x - self.radius > map_w
            or self.y + self.radius < 0
            or self.y - self.radius > map_h
        ):
            self.active = False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return

        if self._frames:
            frame = self._frames[0]
            scaled = pygame.transform.scale(frame, (self.visual_size, self.visual_size))
            dst_rect = scaled.get_rect(center=(round(self.x), round(self.y)))
            surface.blit(scaled, dst_rect.topleft)
        else:
            pygame.draw.circle(
                surface, (255, 120, 160), (round(self.x), round(self.y)), self.radius
            )


class DragonBoss:
    """Dragão (6 HP) -> fuga + nevoeiro com silhueta do Kurobon -> Kurobon (6 HP). Total: 12 HP."""

    def __init__(
        self,
        col: int,
        row: int,
        max_hp: int = BOSS_TOTAL_HP,
        frames: list[pygame.Surface] | None = None,
        speed_mult: float = 1.0,
        proj_speed_mult: float = 1.0,
        hp_mult: float = 1.0,
        allow_player_move_during_intro: bool = ALLOW_PLAYER_MOVE_DURING_INTRO,
    ) -> None:
        hit_w = int(BOSS_SPRITE_SIZE * BOSS_HITBOX_W)
        hit_h = int(BOSS_SPRITE_SIZE * BOSS_HITBOX_H)

        center_x = (col + 1) * TILE_SIZE
        center_y = (row + 1) * TILE_SIZE
        x = center_x - hit_w // 2
        y = center_y - hit_h // 2

        self.x = float(x)
        self.y = float(y)
        self.origin_x = float(x)
        self.origin_y = float(y)
        self.prev_x = float(x)
        self.rect = pygame.Rect(x, y, hit_w, hit_h)
        self._initialized_arena = False
        self._arena_rect = pygame.Rect(0, 0, TILE_SIZE * 11, TILE_SIZE * 13)

        scaled_hp = scale_hp_ceil(max_hp, hp_mult)
        self.hp = scaled_hp
        self.max_hp = scaled_hp
        self.speed_mult = speed_mult
        self.proj_speed_mult = proj_speed_mult

        self.frames = frames or []
        self.passive_frames: list[pygame.Surface] = []
        self._rage_cache: dict[tuple[int, bool, bool], pygame.Surface] = {}
        self._kuro_rage_cache: dict[tuple[str, int, bool, bool], pygame.Surface] = {}
        self.kurobon_sprites = load_kurobon_sprites()

        self.alive = True
        self.is_boss = True
        self.form = 1  # 1 = Dragão, 2 = Kurobon

        # Intro (descida de cima com tremor, sem blackout)
        self.intro_timer = 0
        self.intro_rumbling = False
        self.screen_blackout = False
        self.boss_spawned = True
        self.intro_alpha = 255
        self.battle_started = False
        self.allow_player_move_during_intro = allow_player_move_during_intro

        # Estados de combate
        self.hurt_frames = 0
        self.tired_frames = 0
        self.cycle_timer = 0
        self.shoot_cooldown = 85
        self.anim_tick = 0
        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()

        # Fake-out do modo fúria (dragão)
        self.fake_out_timer = 0
        self.fake_out_dir = 0.0

        # Estados de transição e derrota na névoa:
        # active | dragon_shake | dragon_escape | fog_in | silhouettes | fog_out
        # | defeat_fog_in | defeat_silhouette_in | defeat_silhouette_hold
        # | defeat_silhouette_out | defeat_fog_out
        self.phase_state = "active"
        self.transition_timer = 0
        self.fog_alpha = 0
        self.defeat_silhouette_alpha = 0
        self._player_ref = None
        self._escape_start_y = 0.0

        # Kit fixo e estado do Kurobon (Forma 2)
        self.max_bombs = KUROBON_MAX_BOMBS
        self.fire_range = KUROBON_FIRE_RANGE
        self.can_kick_bombs = True
        self.kuro_dir = (0, 1)
        self.kuro_facing = "front"
        self.kuro_flip = False
        self.kuro_move_timer = 0
        self.kuro_bomb_cooldown = 65
        self.kuro_owned_bombs: set[int] = set()
        self.kuro_moving = False

        # Movimento em grid da CPU do Kurobon
        self.kuro_fx: float | None = None   # centro em float
        self.kuro_fy = 0.0
        self.kuro_target: tuple[int, int] | None = None
        self.kuro_from: tuple[int, int] | None = None
        self.kuro_prev_tile: tuple[int, int] | None = None
        self.kuro_wait = 0

    @property
    def hits_taken(self) -> int:
        return max(0, self.max_hp - self.hp)

    @property
    def is_enraged(self) -> bool:
        if self.form == 1:
            return self.hits_taken >= DRAGON_RAGE_HITS
        return self.hits_taken >= KUROBON_RAGE_HITS

    @property
    def in_transition(self) -> bool:
        return self.phase_state != "active"

    @property
    def blocks_player_movement(self) -> bool:
        if not self.battle_started and not self.allow_player_move_during_intro:
            return True
        return self.in_transition

    @property
    def progression_hits(self) -> int:
        return min(MAX_PROGRESSION_HITS, self.hits_taken)

    def _roll_passive_threshold(self) -> int:
        return random.randint(MIN_SHOTS_BEFORE_PASSIVE, MAX_SHOTS_BEFORE_PASSIVE)

    def _enter_passive_state(self) -> None:
        self.tired_frames = PASSIVE_DURATION_FRAMES
        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()
        self.fake_out_timer = 0

    @property
    def is_passive(self) -> bool:
        return self.form == 1 and self.phase_state == "active" and self.tired_frames > 0

    def take_damage(self, amount: int = 1) -> bool:
        if not self.alive or not self.battle_started or self.in_transition or self.hurt_frames > 0:
            return False
        if self.form == 1 and not self.is_passive:
            return False

        self.hp = max(0, self.hp - amount)
        self.hurt_frames = KUROBON_HURT_FRAMES
        self.tired_frames = 0
        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()
        self.fake_out_timer = 0

        if self.form == 1 and self.hits_taken >= DRAGON_ESCAPE_HITS and self.hp > 0:
            self.phase_state = "dragon_shake"
            self.transition_timer = 0
            self._escape_start_y = self.y
            return False

        if self.hp <= 0:
            if self.form == 2:
                self.phase_state = "defeat_fog_in"
                self.transition_timer = 0
                self.fog_alpha = 0
                self.defeat_silhouette_alpha = 0
                return False
            self.alive = False
            return True
        return False

    def _projectile_count(self) -> int:
        return min(3, max(1, self.progression_hits + 1))

    def _setup_arena_and_intro(self, arena_rect: pygame.Rect) -> None:
        cx = float(arena_rect.centerx - self.rect.w // 2)
        cy = float(arena_rect.centery - self.rect.h // 2)
        start_y = float(arena_rect.top - BOSS_SPRITE_SIZE)
        self.x = cx
        self.y = start_y
        self.prev_x = cx
        self.origin_x = cx
        self.origin_y = cy
        self.rect.topleft = (round(self.x), round(self.y))
        self._initialized_arena = True

    def _update_intro(self, arena_rect: pygame.Rect) -> None:
        self.intro_timer += 1
        target_y = float(arena_rect.centery - self.rect.h // 2)
        start_y = float(arena_rect.top - BOSS_SPRITE_SIZE)
        self.origin_x = float(arena_rect.centerx - self.rect.w // 2)
        self.origin_y = target_y
        self.x = self.origin_x
        self.screen_blackout = False
        self.boss_spawned = True
        self.intro_alpha = 255

        if self.intro_timer <= DRAGON_INTRO_DESCEND_FRAMES:
            t = min(1.0, self.intro_timer / DRAGON_INTRO_DESCEND_FRAMES)
            ease_out = 1.0 - ((1.0 - t) ** 3)
            self.y = start_y + (target_y - start_y) * ease_out
            self.rect.topleft = (round(self.x), round(self.y))
            self.intro_rumbling = False
            return

        self.y = target_y
        self.rect.topleft = (round(self.x), round(self.y))

        rumble_elapsed = self.intro_timer - DRAGON_INTRO_DESCEND_FRAMES
        if rumble_elapsed <= DRAGON_INTRO_RUMBLE_FRAMES:
            self.intro_rumbling = True
            return

        self.intro_rumbling = False
        stand_elapsed = rumble_elapsed - DRAGON_INTRO_RUMBLE_FRAMES
        if stand_elapsed >= DRAGON_STAND_STILL_FRAMES:
            self.battle_started = True
            self.cycle_timer = 0
            self.shoot_cooldown = 85

    def _update_transition(
        self,
        arena_rect: pygame.Rect,
        projectiles: list[EnemyProjectile] | None,
    ) -> None:
        self.transition_timer += 1

        if projectiles is not None and self.transition_timer == 1:
            projectiles.clear()

        if self.phase_state == "dragon_shake":
            if self.transition_timer >= DRAGON_SHAKE_FRAMES:
                self.phase_state = "dragon_escape"
                self.transition_timer = 0
                self._escape_start_y = self.y
            return

        if self.phase_state == "dragon_escape":
            t = min(1.0, self.transition_timer / DRAGON_ESCAPE_FRAMES)
            ease = t * t
            self.y = self._escape_start_y - ease * (arena_rect.h + BOSS_SPRITE_SIZE)
            self.rect.y = round(self.y)
            if t >= 1.0:
                self.phase_state = "fog_in"
                self.transition_timer = 0
                self.fog_alpha = 0
            return

        if self.phase_state == "fog_in":
            t = min(1.0, self.transition_timer / FOG_FADE_IN_FRAMES)
            self.fog_alpha = int(225 * t)
            if t >= 1.0:
                self._switch_to_kurobon(arena_rect)
                self.phase_state = "silhouettes"
                self.transition_timer = 0
            return

        if self.phase_state == "silhouettes":
            self.fog_alpha = 225
            if self.transition_timer >= SILHOUETTE_HOLD_FRAMES:
                self.phase_state = "fog_out"
                self.transition_timer = 0
            return

        if self.phase_state == "fog_out":
            t = min(1.0, self.transition_timer / FOG_FADE_OUT_FRAMES)
            self.fog_alpha = int(225 * (1.0 - t))
            if t >= 1.0:
                self.fog_alpha = 0
                self.phase_state = "active"
                self.transition_timer = 0
                self.kuro_bomb_cooldown = 60
                self.tired_frames = 0
                self.kuro_owned_bombs.clear()
            return

        # 1) Néblina sobe (sprite do Kurobon ainda visível)
        if self.phase_state == "defeat_fog_in":
            t = min(1.0, self.transition_timer / DEFEAT_FOG_IN_FRAMES)
            self.fog_alpha = int(225 * t)
            self.defeat_silhouette_alpha = 0
            if t >= 1.0:
                self.fog_alpha = 225
                self.phase_state = "defeat_silhouette_in"
                self.transition_timer = 0
            return

        # 2) Silhueta aparece na posição exata do Kurobon
        if self.phase_state == "defeat_silhouette_in":
            self.fog_alpha = 225
            t = min(1.0, self.transition_timer / DEFEAT_SILHOUETTE_IN_FRAMES)
            self.defeat_silhouette_alpha = int(255 * t)
            if t >= 1.0:
                self.defeat_silhouette_alpha = 255
                self.phase_state = "defeat_silhouette_hold"
                self.transition_timer = 0
            return

        # 3a) Pausa dramática da silhueta animada
        if self.phase_state == "defeat_silhouette_hold":
            self.fog_alpha = 225
            self.defeat_silhouette_alpha = 255
            if self.transition_timer >= DEFEAT_SILHOUETTE_HOLD_FRAMES:
                self.phase_state = "defeat_silhouette_out"
                self.transition_timer = 0
            return

        # 3b) Silhueta desaparece primeiro enquanto a néblina ainda cobre a tela
        if self.phase_state == "defeat_silhouette_out":
            self.fog_alpha = 225
            t = min(1.0, self.transition_timer / DEFEAT_SILHOUETTE_OUT_FRAMES)
            self.defeat_silhouette_alpha = max(0, int(255 * (1.0 - t)))
            if t >= 1.0:
                self.defeat_silhouette_alpha = 0
                self.phase_state = "defeat_fog_out"
                self.transition_timer = 0
            return

        # 4) Depois que a silhueta sumiu, a néblina desaparece e encerra a fase
        if self.phase_state == "defeat_fog_out":
            self.defeat_silhouette_alpha = 0
            t = min(1.0, self.transition_timer / DEFEAT_FOG_OUT_FRAMES)
            self.fog_alpha = int(225 * (1.0 - t))
            if t >= 1.0:
                self.fog_alpha = 0
                self.alive = False

    def _switch_to_kurobon(self, arena_rect: pygame.Rect) -> None:
        self.form = 2
        self.rect.size = (KUROBON_HITBOX_SIZE, KUROBON_HITBOX_SIZE)
        spawn_col = max(1, (arena_rect.centerx // TILE_SIZE))
        spawn_row = max(1, (arena_rect.top // TILE_SIZE) + 1)
        cx = spawn_col * TILE_SIZE + TILE_SIZE // 2
        cy = spawn_row * TILE_SIZE + TILE_SIZE // 2
        self.rect.center = (cx, cy)
        self.x = float(self.rect.x)
        self.y = float(self.rect.y)
        self.kuro_facing = "front"
        self.kuro_flip = False
        self.hurt_frames = 0
        self.tired_frames = 0
        self.kuro_fx = None
        self.kuro_target = None
        self.kuro_from = None
        self.kuro_prev_tile = None
        self.kuro_wait = 0

    def _fire_triple_fan(self, player, projectiles: list[EnemyProjectile] | None) -> None:
        if projectiles is None:
            return
        if player is not None and getattr(player, "alive", True):
            px = float(getattr(player, "x", player.rect.centerx))
            py = float(getattr(player, "y", player.rect.centery))
            base_angle = math.atan2(py - self.rect.centery, px - self.rect.centerx)
        else:
            base_angle = math.pi / 2

        prog = self.progression_hits
        count = self._projectile_count()
        spread_step = 0.22
        start_offset = -((count - 1) * spread_step) / 2.0
        speed = (3.8 + prog * 0.45) * self.proj_speed_mult

        for i in range(count):
            ang = base_angle + start_offset + (i * spread_step)
            projectiles.append(
                BossProjectile(
                    x=float(self.rect.centerx),
                    y=float(self.rect.centery),
                    vx=math.cos(ang) * speed,
                    vy=math.sin(ang) * speed,
                    radius=8,
                    visual_size=20,
                )
            )

        self.shots_fired += 1
        base_cd = max(65, 110 - prog * 18)
        rage_cd = RAGE_EXTRA_COOLDOWN_FRAMES if self.is_enraged else 0
        self.shoot_cooldown = base_cd + rage_cd

        if self.shots_fired >= self.shots_until_passive:
            self._enter_passive_state()

    def _update_dragon(
        self,
        arena_rect: pygame.Rect,
        player,
        projectiles: list[EnemyProjectile] | None,
    ) -> None:
        self.cycle_timer += 1

        if self.tired_frames > 0:
            self.tired_frames -= 1
            self.rect.x = max(arena_rect.left, min(arena_rect.right - self.rect.w, round(self.x)))
            self.rect.y = max(arena_rect.top, min(arena_rect.bottom - self.rect.h, round(self.y)))
            return

        if self.fake_out_timer > 0:
            self.fake_out_timer -= 1
            step = (FAKE_OUT_DIST / FAKE_OUT_FRAMES) * self.fake_out_dir
            self.x += step
            self.rect.x = max(arena_rect.left, min(arena_rect.right - self.rect.w, round(self.x)))
            self.rect.y = max(arena_rect.top, min(arena_rect.bottom - self.rect.h, round(self.y)))
            if self.fake_out_timer <= 0:
                self._fire_triple_fan(player, projectiles)
            return

        if self.shoot_cooldown > 0:
            self.shoot_cooldown -= 1

        move_mult = RAGE_SPEED_MULT if self.is_enraged else 1.0
        orbit_phase = self.cycle_timer * 0.025 * self.speed_mult * move_mult
        target_x = self.origin_x + math.cos(orbit_phase) * (arena_rect.w * 0.24)
        target_y = self.origin_y + math.sin(orbit_phase * 1.4) * (arena_rect.h * 0.14)
        lerp = min(0.28, 0.07 * self.speed_mult * move_mult)

        self.prev_x = self.x
        self.x += (target_x - self.x) * lerp
        self.y += (target_y - self.y) * lerp
        self.rect.x = max(arena_rect.left, min(arena_rect.right - self.rect.w, round(self.x)))
        self.rect.y = max(arena_rect.top, min(arena_rect.bottom - self.rect.h, round(self.y)))

        if self.shoot_cooldown <= 0 and projectiles is not None:
            if self.is_enraged:
                vel_x = self.x - self.prev_x
                self.fake_out_dir = -1.0 if vel_x >= 0 else 1.0
                self.fake_out_timer = FAKE_OUT_FRAMES
            else:
                self._fire_triple_fan(player, projectiles)

    # ------------------------------------------------------------------
    # FORMA 2: KUROBON — CPU tática em grid
    # ------------------------------------------------------------------
    def _is_tile_walkable(self, col: int, row: int, level_grid: list[list[int]]) -> bool:
        if row < 0 or row >= len(level_grid) or col < 0 or col >= len(level_grid[0]):
            return False
        return level_grid[row][col] == TILE_FLOOR

    def _tile_has_bomb(self, col: int, row: int, bombs: list | None) -> bool:
        if not bombs:
            return False
        for b in bombs:
            if getattr(b, "exploding", False) or getattr(b, "finished", False):
                continue
            if getattr(b, "col", -1) == col and getattr(b, "row", -1) == row:
                return True
        return False

    def _bomb_at(self, col: int, row: int, bombs: list | None):
        for b in bombs or []:
            if getattr(b, "exploding", False) or getattr(b, "finished", False):
                continue
            if getattr(b, "in_flight", False):
                continue
            if getattr(b, "col", -1) == col and getattr(b, "row", -1) == row:
                return b
        return None

    def _is_blocked(self, col, row, grid, bombs, extra_block=None) -> bool:
        if not self._is_tile_walkable(col, row, grid):
            return True
        if self._tile_has_bomb(col, row, bombs):
            return True
        return bool(extra_block) and (col, row) in extra_block

    def _get_player_fire_range(self, player) -> int:
        if player is None:
            return 2
        return max(1, int(getattr(player, "fire_range", getattr(player, "flame_range", 2))))

    def _player_tile(self, player) -> tuple[int, int]:
        return (player.rect.centerx // TILE_SIZE, player.rect.centery // TILE_SIZE)

    def _kuro_tile(self) -> tuple[int, int]:
        return (int(self.kuro_fx) // TILE_SIZE, int(self.kuro_fy) // TILE_SIZE)

    # ---------- Perigo ----------
    def _blast_tiles(self, col, row, rng, grid) -> set[tuple[int, int]]:
        tiles = {(col, row)}
        for dx, dy in DIRS4:
            for dist in range(1, rng + 1):
                nc, nr = col + dx * dist, row + dy * dist
                if not self._is_tile_walkable(nc, nr, grid):
                    break
                tiles.add((nc, nr))
        return tiles

    def _build_danger_set(self, grid, bombs, extra_bomb=None) -> set[tuple[int, int]]:
        """Tiles ameaçados, incluindo reação em cadeia entre bombas."""
        danger: set[tuple[int, int]] = set()
        pending: dict[tuple[int, int], int] = {}

        for b in bombs or []:
            if getattr(b, "finished", False):
                continue
            if getattr(b, "exploding", False):
                danger.update(getattr(b, "explosion_tiles", ()))
                continue
            c, r = int(getattr(b, "col", -1)), int(getattr(b, "row", -1))
            if c >= 0 and r >= 0:
                pending[(c, r)] = int(getattr(b, "fire_range", 2))

        if extra_bomb is not None:
            pending[(extra_bomb[0], extra_bomb[1])] = extra_bomb[2]

        stack = list(pending.items())
        done: set[tuple[int, int]] = set()
        while stack:
            (c, r), rng = stack.pop()
            if (c, r) in done:
                continue
            done.add((c, r))
            for tile in self._blast_tiles(c, r, rng, grid):
                danger.add(tile)
                if tile in pending and tile not in done:
                    stack.append((tile, pending[tile]))
        return danger

    def _player_blast(self, player, grid) -> set[tuple[int, int]]:
        if player is None or not getattr(player, "alive", True):
            return set()
        pc, pr = self._player_tile(player)
        return self._blast_tiles(pc, pr, self._get_player_fire_range(player), grid)

    # ---------- Busca ----------
    def _bfs(self, start, grid, bombs, max_depth=12, extra_block=None):
        dist = {start: 0}
        first: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        q = deque([start])
        while q:
            c, r = q.popleft()
            d = dist[(c, r)]
            if d >= max_depth:
                continue
            for dx, dy in DIRS4:
                n = (c + dx, r + dy)
                if n in dist or self._is_blocked(n[0], n[1], grid, bombs, extra_block):
                    continue
                dist[n] = d + 1
                first[n] = (dx, dy) if first[(c, r)] is None else first[(c, r)]
                q.append(n)
        return dist, first

    def _open_count(self, tile, grid, bombs, danger) -> int:
        n = 0
        for dx, dy in DIRS4:
            c, r = tile[0] + dx, tile[1] + dy
            if not self._is_blocked(c, r, grid, bombs) and (c, r) not in danger:
                n += 1
        return n

    def _safe_area(self, tile, danger, grid, bombs, extra_block=None, depth=5) -> int:
        dist, _ = self._bfs(tile, grid, bombs, max_depth=depth, extra_block=extra_block)
        return sum(1 for t in dist if t not in danger)

    def _max_escape_steps(self, spd: float) -> int:
        frames_per_tile = TILE_SIZE / max(0.5, spd)
        steps = int((KUROBON_BOMB_FUSE_FRAMES - KUROBON_ESCAPE_MARGIN_FRAMES) / frames_per_tile)
        return max(2, min(8, steps))

    # ---------- Decisões ----------
    def _flee_step(self, col, row, grid, bombs, danger, player_blast):
        """Rota mais curta até um tile seguro, preferindo tiles abertos e fora da linha do jogador."""
        dist, first = self._bfs((col, row), grid, bombs, max_depth=12)
        best, best_score = None, 1e9
        for t, d in dist.items():
            if d == 0 or t in danger:
                continue
            score = d * 10 + (5 if t in player_blast else 0) - self._open_count(t, grid, bombs, danger)
            if score < best_score:
                best, best_score = t, score
        if best is not None:
            return first[best]
        opts = [
            (dx, dy) for dx, dy in DIRS4
            if not self._is_blocked(col + dx, row + dy, grid, bombs)
        ]
        return random.choice(opts) if opts else None

    def _choose_move(self, col, row, grid, bombs, player, danger, enraged):
        """Mantém distância ideal do jogador, evita a linha dele e becos sem saída."""
        pdist = None
        player_blast: set[tuple[int, int]] = set()
        desired = 3
        if player is not None and getattr(player, "alive", True):
            ptile = self._player_tile(player)
            pdist, _ = self._bfs(ptile, grid, bombs, max_depth=25)
            prange = self._get_player_fire_range(player)
            player_blast = self._blast_tiles(ptile[0], ptile[1], prange, grid)
            desired = max(2, prange) if enraged else prange + 2

        def score_tile(tile) -> float:
            s = 0.0
            open_n = self._open_count(tile, grid, bombs, danger)
            s += open_n * 1.5
            if open_n <= 1:
                s -= 6
            if tile in player_blast:
                s -= 8
            if pdist is not None:
                s -= abs(pdist.get(tile, 30) - desired) * (2.0 if enraged else 1.4)
            if tile == self.kuro_prev_tile:
                s -= 3
            return s + random.random() * 0.8

        best_dir: tuple[int, int] | None = None
        best_score = score_tile((col, row)) - 1.0  # ficar parado tem pequena penalidade
        for dx, dy in DIRS4:
            n = (col + dx, row + dy)
            if self._is_blocked(n[0], n[1], grid, bombs) or n in danger:
                continue
            sc = score_tile(n)
            if sc > best_score:
                best_dir, best_score = (dx, dy), sc
        return best_dir

    def _find_useful_kick(self, col, row, grid, bombs, player):
        """Chuta uma bomba vizinha se ela vai na direção do jogador."""
        if not self.can_kick_bombs or not bombs:
            return None
        if player is None or not getattr(player, "alive", True):
            return None
        pc, pr = self._player_tile(player)
        for dx, dy in DIRS4:
            bc, br = col + dx, row + dy
            bomb = self._bomb_at(bc, br, bombs)
            if bomb is None or not hasattr(bomb, "start_kick"):
                continue
            if self._is_blocked(bc + dx, br + dy, grid, bombs):
                continue
            aimed = (dx != 0 and pr == br and (pc - bc) * dx > 0) or (
                dy != 0 and pc == bc and (pr - br) * dy > 0
            )
            if aimed:
                return bomb, dx, dy
        return None

    def _place_kurobon_bomb(self, level, bombs, player, danger, spd, enraged) -> bool:
        if bombs is None or level is None:
            return False
        if self._active_owned_bombs(bombs) >= self.max_bombs:
            return False

        grid = level.grid
        col, row = self._kuro_tile()
        if (col, row) in danger or self._tile_has_bomb(col, row, bombs):
            return False

        # 1) Sobrevivência: precisa dar tempo de sair, sem cruzar perigo atual
        new_danger = self._build_danger_set(grid, bombs, extra_bomb=(col, row, self.fire_range))
        dist, _ = self._bfs(
            (col, row), grid, bombs,
            max_depth=self._max_escape_steps(spd), extra_block=danger,
        )
        if not any(d >= 1 and t not in new_danger for t, d in dist.items()):
            return False

        # 2) Vale a pena? (acertar / encurralar)
        if player is None or not getattr(player, "alive", True):
            return False
        ptile = self._player_tile(player)
        blast = self._blast_tiles(col, row, self.fire_range, grid)
        manhattan = abs(col - ptile[0]) + abs(row - ptile[1])
        mine = {(col, row)}

        if ptile in blast:
            escape = self._safe_area(
                ptile, new_danger, grid, bombs, mine, KUROBON_PLAYER_ESCAPE_STEPS
            )
            worth = escape == 0 or enraged or random.random() < 0.55
        elif manhattan <= self.fire_range + 2:
            before = self._safe_area(ptile, danger, grid, bombs, None, 5)
            after = self._safe_area(ptile, new_danger, grid, bombs, mine, 5)
            worth = before > 0 and after <= before * 0.5   # corta as rotas dele
        else:
            worth = False

        if not worth:
            return False

        bomb = Bomb(col, row, fire_range=self.fire_range)
        bomb.owner = self
        bombs.append(bomb)
        self.kuro_owned_bombs.add(id(bomb))
        return True

    # ---------- Movimento em grid ----------
    def _active_owned_bombs(self, bombs: list | None) -> int:
        if not bombs:
            self.kuro_owned_bombs.clear()
            return 0
        alive_ids = {id(b) for b in bombs if not getattr(b, "finished", False)}
        self.kuro_owned_bombs &= alive_ids
        return len(self.kuro_owned_bombs)

    def _kuro_snap_to_grid(self, grid) -> None:
        col = self.rect.centerx // TILE_SIZE
        row = self.rect.centery // TILE_SIZE
        if not self._is_tile_walkable(col, row, grid):
            found = None
            for radius in range(1, 7):
                for dr in range(-radius, radius + 1):
                    for dc in range(-radius, radius + 1):
                        if self._is_tile_walkable(col + dc, row + dr, grid):
                            found = (col + dc, row + dr)
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                col, row = found
        self.kuro_fx = col * TILE_SIZE + TILE_SIZE / 2
        self.kuro_fy = row * TILE_SIZE + TILE_SIZE / 2
        self.rect.center = (round(self.kuro_fx), round(self.kuro_fy))

    def _set_facing(self, dx: int, dy: int) -> None:
        if dx < 0:
            self.kuro_facing, self.kuro_flip = "side", False
        elif dx > 0:
            self.kuro_facing, self.kuro_flip = "side", True
        elif dy < 0:
            self.kuro_facing, self.kuro_flip = "back", False
        elif dy > 0:
            self.kuro_facing, self.kuro_flip = "front", False

    def _set_target(self, col: int, row: int) -> None:
        cur = self._kuro_tile()
        self.kuro_from = cur
        self.kuro_target = (col, row)
        self._set_facing(col - cur[0], row - cur[1])

    def _kuro_follow_target(self, grid, bombs, danger, spd: float) -> None:
        tc, tr = self.kuro_target
        # Se o destino virou perigo/bloqueio e a origem é segura, volta.
        if self.kuro_from is not None:
            fc, fr = self.kuro_from
            target_bad = self._is_blocked(tc, tr, grid, bombs) or (tc, tr) in danger
            origin_ok = not self._is_blocked(fc, fr, grid, bombs) and (fc, fr) not in danger
            if target_bad and origin_ok:
                self.kuro_target, self.kuro_from = (fc, fr), (tc, tr)
                tc, tr = fc, fr
                self._set_facing(tc - self.kuro_from[0], tr - self.kuro_from[1])

        tx = tc * TILE_SIZE + TILE_SIZE / 2
        ty = tr * TILE_SIZE + TILE_SIZE / 2
        ddx, ddy = tx - self.kuro_fx, ty - self.kuro_fy
        dist = math.hypot(ddx, ddy)
        if dist <= spd:
            self.kuro_fx, self.kuro_fy = tx, ty
            self.kuro_prev_tile = self.kuro_from
            self.kuro_target = None
        else:
            self.kuro_fx += ddx / dist * spd
            self.kuro_fy += ddy / dist * spd
        self.kuro_moving = True
        self.rect.center = (round(self.kuro_fx), round(self.kuro_fy))
        self.x, self.y = float(self.rect.x), float(self.rect.y)

    def _update_kurobon(
        self,
        arena_rect: pygame.Rect,
        player,
        level=None,
        bombs: list | None = None,
    ) -> None:
        if self.kuro_bomb_cooldown > 0:
            self.kuro_bomb_cooldown -= 1
        if level is None or not hasattr(level, "grid"):
            return

        grid = level.grid
        enraged = self.is_enraged
        spd = KUROBON_SPEED_BASE * self.speed_mult * (KUROBON_RAGE_SPEED_MULT if enraged else 1.0)

        if self.kuro_fx is None:
            self._kuro_snap_to_grid(grid)

        danger = self._build_danger_set(grid, bombs)
        self.kuro_moving = False

        # Ainda andando até o centro do próximo tile
        if self.kuro_target is not None:
            self._kuro_follow_target(grid, bombs, danger, spd)
            if self.kuro_target is not None:
                return

        col, row = self._kuro_tile()
        in_danger = (col, row) in danger

        if self.kuro_wait > 0 and not in_danger:
            self.kuro_wait -= 1
            return

        player_blast = self._player_blast(player, grid)
        step = None

        if in_danger:
            step = self._flee_step(col, row, grid, bombs, danger, player_blast)
        else:
            if self.kuro_bomb_cooldown <= 0 and self._place_kurobon_bomb(
                level, bombs, player, danger, spd, enraged
            ):
                self.kuro_bomb_cooldown = (
                    KUROBON_BOMB_COOLDOWN_RAGE if enraged else KUROBON_BOMB_COOLDOWN_NORMAL
                )
                danger = self._build_danger_set(grid, bombs)
                step = self._flee_step(col, row, grid, bombs, danger, player_blast)
            else:
                kick = self._find_useful_kick(col, row, grid, bombs, player)
                if kick is not None:
                    bomb, kdx, kdy = kick
                    bomb.start_kick(kdx, kdy)
                    self._set_facing(kdx, kdy)
                    self.kuro_wait = 12
                    return
                step = self._choose_move(col, row, grid, bombs, player, danger, enraged)

        if step and step != (0, 0):
            self._set_target(col + step[0], row + step[1])

    def update(
        self,
        arena_rect: pygame.Rect,
        player=None,
        projectiles: list[EnemyProjectile] | None = None,
        level=None,
        bombs: list | None = None,
        **_ignored,
    ) -> None:
        if not self.alive:
            return

        self._arena_rect = arena_rect
        self._player_ref = player

        if not self._initialized_arena:
            self._setup_arena_and_intro(arena_rect)

        self.anim_tick += 1
        if self.hurt_frames > 0:
            self.hurt_frames -= 1

        if not self.battle_started:
            self._update_intro(arena_rect)
            return

        if self.in_transition:
            self._update_transition(arena_rect, projectiles)
            return

        if self.form == 1:
            self._update_dragon(arena_rect, player, projectiles)
        else:
            self._update_kurobon(arena_rect, player, level=level, bombs=bombs)

    def check_explosion_collision(self, bombs: list) -> None:
        if not self.alive or not self.battle_started or self.in_transition:
            return
        if self.form == 1 and not self.is_passive:
            return
        for bomb in bombs:
            if not bomb.exploding:
                continue
            if (
                self.form == 2
                and KUROBON_IMMUNE_TO_OWN_BOMBS
                and id(bomb) in self.kuro_owned_bombs
            ):
                continue
            for col, row in bomb.explosion_tiles:
                fire_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                if self.rect.colliderect(fire_rect):
                    self.take_damage(1)
                    return

    def _build_dragon_surface(self) -> pygame.Surface | None:
        if not self.frames:
            return None
        passive_mode = self.battle_started and self.is_passive and bool(self.passive_frames)
        source_list = self.passive_frames if passive_mode else self.frames
        idx = (self.anim_tick // 8) % len(source_list)
        key = (idx, passive_mode, self.is_enraged)
        if key in self._rage_cache:
            return self._rage_cache[key].copy()

        frame = source_list[idx]
        if frame.get_size() != (BOSS_SPRITE_SIZE, BOSS_SPRITE_SIZE):
            frame = pygame.transform.scale(frame, (BOSS_SPRITE_SIZE, BOSS_SPRITE_SIZE))
        else:
            frame = frame.copy()

        if self.is_enraged and not passive_mode:
            frame = apply_rage_palette(frame)

        self._rage_cache[key] = frame
        return frame.copy()

    def _build_kurobon_surface(self, force_rage: bool = False) -> pygame.Surface | None:
        frames = self.kurobon_sprites.get(self.kuro_facing) or self.kurobon_sprites.get("front")
        if not frames:
            return None
        idx = (self.anim_tick // 8) % len(frames) if self.kuro_moving else 0
        enraged = force_rage or self.is_enraged
        cache_key = (self.kuro_facing, idx, self.kuro_flip, enraged)

        if cache_key in self._kuro_rage_cache:
            return self._kuro_rage_cache[cache_key].copy()

        img = pygame.transform.scale(frames[idx], (KUROBON_SPRITE_SIZE, KUROBON_SPRITE_SIZE))
        if self.kuro_flip:
            img = pygame.transform.flip(img, True, False)
        if enraged:
            img = apply_rage_palette(img)

        self._kuro_rage_cache[cache_key] = img
        return img.copy()

    def _draw_fog(self, surface: pygame.Surface) -> None:
        """Névoa retro em camadas discretas, sem formas que vazem pedaços do mapa."""
        if self.fog_alpha <= 0:
            return

        w, h = surface.get_size()
        fog = pygame.Surface((w, h), pygame.SRCALPHA)
        fog.fill((176, 188, 204, self.fog_alpha))

        low_w = max(64, w // 4)
        low_h = max(48, h // 4)
        retro_layer = pygame.Surface((low_w, low_h), pygame.SRCALPHA)

        band_alpha = min(72, max(12, self.fog_alpha // 3))
        drift_a = int((self.anim_tick * 0.6) % low_w)
        drift_b = int((low_w - (self.anim_tick * 0.35) % low_w)) % low_w

        for idx in range(0, low_h, 10):
            band_h = 3 if (idx // 10) % 2 == 0 else 2
            x0 = (drift_a + (idx * 7)) % low_w
            pygame.draw.rect(
                retro_layer,
                (224, 234, 244, band_alpha),
                pygame.Rect(x0 - low_w, idx, low_w, band_h),
            )
            pygame.draw.rect(
                retro_layer,
                (224, 234, 244, band_alpha),
                pygame.Rect(x0, idx, low_w, band_h),
            )

        mist_alpha = min(55, max(10, self.fog_alpha // 4))
        for idx in range(4, low_h, 14):
            x1 = (drift_b + (idx * 5)) % low_w
            pygame.draw.rect(
                retro_layer,
                (138, 152, 172, mist_alpha),
                pygame.Rect(x1 - low_w, idx, low_w, 4),
            )
            pygame.draw.rect(
                retro_layer,
                (138, 152, 172, mist_alpha),
                pygame.Rect(x1, idx, low_w, 4),
            )

        scaled_retro = pygame.transform.scale(retro_layer, (w, h))
        fog.blit(scaled_retro, (0, 0))
        surface.blit(fog, (0, 0))

    def _draw_kurobon_silhouette(self, surface: pygame.Surface, alpha: int = 255) -> None:
        """Desenha a silhueta animada do Kurobon; olhos vermelhos apenas na sprite da frente."""
        if alpha <= 0:
            return

        frames = self.kurobon_sprites.get(self.kuro_facing) or self.kurobon_sprites.get("front")
        kuro_spr: pygame.Surface | None = None
        if frames:
            anim_idx = (self.anim_tick // 8) % len(frames)
            kuro_spr = pygame.transform.scale(frames[anim_idx], (KUROBON_SPRITE_SIZE, KUROBON_SPRITE_SIZE))
            if self.kuro_flip:
                kuro_spr = pygame.transform.flip(kuro_spr, True, False)

        cx, cy = self.rect.center
        show_eyes = self.kuro_facing == "front"

        if kuro_spr is not None:
            sil = make_silhouette(kuro_spr)
            rect = sil.get_rect(center=(cx, cy))
            if alpha < 255:
                sil.set_alpha(alpha)
            surface.blit(sil, rect.topleft)

            if show_eyes:
                eye_y = rect.top + int(rect.h * 0.38)
                eye_surf = pygame.Surface((13, 7), pygame.SRCALPHA)
                pygame.draw.rect(eye_surf, (255, 38, 38, alpha), (0, 0, 5, 7))
                pygame.draw.rect(eye_surf, (255, 38, 38, alpha), (8, 0, 5, 7))
                surface.blit(eye_surf, (rect.centerx - 6, eye_y))
        else:
            rad = self.rect.w // 2
            temp = pygame.Surface((rad * 2 + 8, rad * 2 + 8), pygame.SRCALPHA)
            pygame.draw.circle(temp, (0, 0, 0, alpha), (rad + 4, rad + 4), rad)
            if show_eyes:
                pygame.draw.rect(temp, (255, 38, 38, alpha), (rad - 3, rad, 5, 7))
                pygame.draw.rect(temp, (255, 38, 38, alpha), (rad + 5, rad, 5, 7))
            surface.blit(temp, (cx - rad - 4, cy - rad - 4))

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive:
            return

        # Transição do Dragão para o Kurobon
        if self.phase_state in ("fog_in", "silhouettes", "fog_out"):
            self._draw_fog(surface)
            if self.phase_state == "silhouettes":
                self._draw_kurobon_silhouette(surface, alpha=255)
            return

        # Sequência final na derrota do Kurobon:
        # 1) Sprite do Kurobon fica na tela enquanto a néblina sobe
        # 2) Silhueta aparece na posição dele
        # 3) Silhueta desaparece primeiro
        # 4) Depois a néblina desaparece e encerra a batalha
        if self.phase_state in (
            "defeat_fog_in",
            "defeat_silhouette_in",
            "defeat_silhouette_hold",
            "defeat_silhouette_out",
            "defeat_fog_out",
        ):
            if self.phase_state == "defeat_fog_in":
                kuro_spr = self._build_kurobon_surface()
                if kuro_spr is not None:
                    surface.blit(kuro_spr, kuro_spr.get_rect(center=self.rect.center))
                self._draw_fog(surface)
            elif self.phase_state in (
                "defeat_silhouette_in",
                "defeat_silhouette_hold",
                "defeat_silhouette_out",
            ):
                self._draw_fog(surface)
                self._draw_kurobon_silhouette(surface, alpha=self.defeat_silhouette_alpha)
            elif self.phase_state == "defeat_fog_out":
                self._draw_fog(surface)
            return

        if self.hurt_frames > 0 and (self.hurt_frames // 3) % 2 == 0 and self.phase_state == "active":
            return

        draw_center = list(self.rect.center)
        if self.phase_state == "dragon_shake" or (not self.battle_started and self.intro_rumbling):
            draw_center[0] += random.randint(-4, 4)
            draw_center[1] += random.randint(-3, 3)

        if self.form == 1:
            sprite = self._build_dragon_surface()
            if sprite is not None:
                surface.blit(sprite, sprite.get_rect(center=tuple(draw_center)))
            else:
                body_color = (120, 140, 165) if (self.battle_started and self.is_passive) else (185, 45, 55)
                temp = pygame.Surface((self.rect.w, self.rect.h), pygame.SRCALPHA)
                pygame.draw.rect(temp, body_color, temp.get_rect(), border_radius=14)
                pygame.draw.rect(temp, (245, 200, 70), temp.get_rect(), width=3, border_radius=14)
                surface.blit(temp, temp.get_rect(center=tuple(draw_center)).topleft)
        else:
            sprite = self._build_kurobon_surface()
            if sprite is not None:
                surface.blit(sprite, sprite.get_rect(center=tuple(draw_center)))
            else:
                pygame.draw.circle(surface, (40, 40, 48), tuple(draw_center), self.rect.w // 2)