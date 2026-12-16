"""Bomberman Preto (fase 1-7): boss de duas formas, 6 hits cada.

FORMA 1 - robô gigante (só leva dano na janela TIRED):
    ORBIT -> DASH (2x) -> GLOVES -> FIRE (2 rajadas) -> TIRED -> ORBIT ...
FORMA 2 - robô pequeno (leva dano no chão, invencível no ar):
    WALK -> (viu o jogador) CROSS -> FLY (solta bombas) -> LAND -> WALK ...

Tudo aqui é desenhado com formas simples (sem textura). Para ligar sprites,
passe `sprites={"giant": [...], "small": [...], ...}` (veja _blit_sprite).
"""

from __future__ import annotations

import math
import random
from enum import Enum, auto

import pygame

from src.bomb import Bomb
from src.difficulty import scale_hp_ceil
from src.settings import MAX_FIRE_LIMIT, SOLID_TILES, TILE_SIZE

T = TILE_SIZE

# ---------------------------------------------------------------------------
# AJUSTES (tudo em frames a 60 FPS, ou pixels por frame)
# ---------------------------------------------------------------------------
HITS_PER_FORM = 6
HURT_FRAMES = 60  # invulnerabilidade curta depois de levar um hit

GIANT_SPRITE_TILES = 3.0
GIANT_HITBOX_TILES = 2.0
SMALL_SPRITE_TILES = 1.5
SMALL_HITBOX_TILES = 0.8

# Forma 1
ORBIT_FRAMES = 300
DASH_WARN_FRAMES = 70
DASH_LOCK_FRAMES = 20  # nos últimos frames do aviso, a faixa para de seguir o jogador
DASH_SPEED = 9.0
GLOVES_MOVE_FRAMES = 45
GLOVES_HOLD_FRAMES = 30
GLOVE_SPEED = 5.0
FIRE_MOVE_FRAMES = 50
FIRE_CHARGE_FRAMES = 30
FIRE_GAP_FRAMES = 25  # pausa depois que a última linha apagou
FIRE_LINE_STEP = 18  # frames entre uma linha acender e a próxima (a onda "anda")
FIRE_WARM_FRAMES = 40  # fogo azul (ainda não machuca)
FIRE_BURN_FRAMES = 70  # fogo laranja (machuca)
# 1 item por rajada. 1 = linhas SEM pilar (corredores livres), 0 = linhas com pilar.
# No layout 1-7 (pilares nas posições pares da grade) os corredores são as linhas ímpares.
FIRE_LINE_PARITIES = (1, 1)
STAND_INSET_TILES = 0.4  # o robô fica "meio dentro da parede" quando para num lado
TIRED_FRAMES = 300

# Forma 2
SMALL_WALK_SPEED = 1.7
SEE_RANGE_TILES = 7
CROSS_WARN_FRAMES = 40
CROSS_RANGE_TILES = 5
CROSS_JET_SPEED = 9.0
CROSS_AFTER_FRAMES = 35
CROSS_COOLDOWN_FRAMES = 150
FLY_SPEED = 4.5
BOMB_EVERY_TILES = 2  # solta 1 bomba a cada N tiles de voo (menor = mais bombas)
LAND_FRAMES = 180
FLY_CONTACT_DAMAGE = False  # True: encostar nele no ar também machuca

TRANSFORM_FRAMES = 120
DYING_FRAMES = 170

SIDES = ("top", "right", "bottom", "left")
OUT_VEC = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}
OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class St(Enum):
    # forma 1
    ORBIT = auto()
    DASH_WARN = auto()
    DASH = auto()
    GLOVES_MOVE = auto()
    GLOVES_HOLD = auto()
    FIRE_MOVE = auto()
    FIRE_CHARGE = auto()
    FIRE_WAIT = auto()
    TIRED = auto()
    # transição e morte
    TRANSFORM = auto()
    DYING = auto()
    # forma 2
    WALK = auto()
    CROSS_WARN = auto()
    CROSS_FIRE = auto()
    FLY = auto()
    LAND = auto()


SMALL_GROUND_STATES = (St.WALK, St.CROSS_WARN, St.CROSS_FIRE, St.LAND)
GIANT_CYCLE = ("orbit", "dash", "dash", "gloves", "fire", "tired")


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


# ---------------------------------------------------------------------------
# Perigos que o boss cria
# ---------------------------------------------------------------------------
class Glove:
    """Luva: segue uma lista de pontos e machuca quem encostar."""

    SIZE = int(T * 0.8)

    def __init__(self, path: list[tuple[float, float]], speed: float) -> None:
        self.path = [pygame.Vector2(p) for p in path]
        self.pos = self.path[0].copy()
        self.target = 1
        self.speed = speed
        self.done = len(self.path) < 2
        self.rect = pygame.Rect(0, 0, self.SIZE, self.SIZE)
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    @property
    def harmful(self) -> bool:
        return not self.done

    def update(self) -> None:
        if self.done:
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
                self.pos += delta.normalize() * remaining
                remaining = 0
        if self.target >= len(self.path):
            self.done = True
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    def draw(self, surface: pygame.Surface) -> None:
        if self.done:
            return
        c = (round(self.pos.x), round(self.pos.y))
        pygame.draw.circle(surface, (230, 140, 30), c, self.SIZE // 2)
        pygame.draw.circle(surface, (255, 220, 120), c, self.SIZE // 2, 3)
        pygame.draw.circle(surface, (90, 60, 20), (c[0], c[1] + 2), self.SIZE // 5)


class FireJet:
    """Chama que anda em linha reta. Nas rajadas atravessa tudo; na cruz para na parede."""

    def __init__(
        self,
        x: float,
        y: float,
        dx: int,
        dy: int,
        speed: float,
        color: tuple[int, int, int],
        stop_at_walls: bool = False,
        max_dist: float | None = None,
    ) -> None:
        self.pos = pygame.Vector2(x, y)
        self.dir = pygame.Vector2(dx, dy)
        self.speed = speed
        self.color = color
        self.stop_at_walls = stop_at_walls
        self.max_dist = max_dist
        self.travelled = 0.0
        self.active = True
        size = T - 14
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = (round(x), round(y))

    @property
    def harmful(self) -> bool:
        return self.active

    def update(self, grid: list[list[int]], arena: pygame.Rect) -> None:
        if not self.active:
            return
        self.pos += self.dir * self.speed
        self.travelled += self.speed
        self.rect.center = (round(self.pos.x), round(self.pos.y))
        if self.max_dist is not None and self.travelled >= self.max_dist:
            self.active = False
            return
        if self.stop_at_walls:
            col, row = int(self.pos.x // T), int(self.pos.y // T)
            if not (0 <= row < len(grid) and 0 <= col < len(grid[0])) or grid[row][col] in SOLID_TILES:
                self.active = False
        elif not arena.inflate(T * 2, T * 2).colliderect(self.rect):
            self.active = False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        # rastro: 3 círculos atrás da cabeça da chama
        for i in range(3, -1, -1):
            p = self.pos - self.dir * (i * 14)
            r = T // 2 - 4 - i * 3
            col = self.color if i == 0 else tuple(int(c * (0.9 - i * 0.15)) for c in self.color)
            pygame.draw.circle(surface, col, (round(p.x), round(p.y)), max(4, r))
        pygame.draw.circle(surface, (255, 245, 200), (round(self.pos.x), round(self.pos.y)), T // 5)


class FireLine:
    """Linha (ou coluna) inteira de fogo: espera, esquenta (azul) e queima (laranja)."""

    def __init__(self, rect: pygame.Rect, delay: int, warm: int, burn: int) -> None:
        self.rect = rect
        self.delay, self.warm, self.burn = delay, warm, burn
        self.t = 0
        self.active = True
        self.vertical = rect.h > rect.w

    @property
    def phase(self) -> str:
        if self.t < self.delay:
            return "wait"
        if self.t < self.delay + self.warm:
            return "warm"
        return "burn"

    @property
    def harmful(self) -> bool:
        return self.active and self.phase == "burn"

    def update(self, grid=None, arena=None) -> None:
        self.t += 1
        if self.t >= self.delay + self.warm + self.burn:
            self.active = False

    def draw(self, surface: pygame.Surface) -> None:
        phase = self.phase
        if not self.active or phase == "wait":
            return
        r = self.rect
        n = (r.h if self.vertical else r.w) // T
        for i in range(n):
            cx = r.centerx if self.vertical else r.left + i * T + T // 2
            cy = r.top + i * T + T // 2 if self.vertical else r.centery
            if phase == "warm":  # chamas azuis pequenas piscando
                rad = 6 + int(4 * abs(math.sin((self.t + i * 5) * 0.3)))
                pygame.draw.circle(surface, (90, 210, 255), (cx, cy), rad)
                pygame.draw.circle(surface, (230, 250, 255), (cx, cy), max(2, rad - 5))
        if phase == "burn":
            flick = 2 * int(abs(math.sin(self.t * 0.5)) * 3)
            pygame.draw.rect(surface, (255, 120, 30), r.inflate(-4 + flick, -4 + flick) if not self.vertical else pygame.Rect(r.x + 2 - flick // 2, r.y, r.w - 4 + flick, r.h))
            core = r.inflate(-r.w // 2, 0) if self.vertical else r.inflate(0, -r.h // 2)
            pygame.draw.rect(surface, (255, 235, 140), core)


# ---------------------------------------------------------------------------
# O boss
# ---------------------------------------------------------------------------
class BlackBomberBoss:
    """Bomberman Preto. Mesma interface do DragonBoss (update/draw/check_explosion_collision)."""

    def __init__(
        self,
        col: int,
        row: int,
        max_hp: int = HITS_PER_FORM,
        speed_mult: float = 1.0,
        proj_speed_mult: float = 1.0,
        hp_mult: float = 1.0,
        sprites: dict[str, list[pygame.Surface]] | None = None,
    ) -> None:
        self.speed_mult = speed_mult
        self.proj_speed_mult = proj_speed_mult
        self.sprites = sprites or {}
        self.is_boss = True
        self.alive = True

        self.form = 1
        self.form_hp = scale_hp_ceil(max_hp, hp_mult)
        self.hp = self.form_hp
        self.max_hp = self.form_hp

        self.pos = pygame.Vector2((col + 0.5) * T, (row + 0.5) * T)
        self.rect = pygame.Rect(0, 0, 1, 1)
        self.arena = pygame.Rect(T, T, T * 13, T * 11)
        self.level = None
        self.hidden = False
        self.hurt_frames = 0
        self.anim_tick = 0
        self.timer = 0
        self.state = St.ORBIT

        self._from = self.pos.copy()
        self._to = self.pos.copy()

        # hazards
        self.gloves: list[Glove] = []
        self.jets: list[FireJet] = []
        self.telegraph: list[pygame.Rect] = []
        self.telegraph_color = (255, 70, 60)
        self.own_bombs: list[Bomb] = []
        self.gloves_state = "home"  # home | out | returning

        # forma 1
        self._step = 0
        self._dash_plan: list[tuple[str, int]] = []
        self._dash_i = 0
        self._dash_dir = -1
        self._dash_half = "top"
        self._lane_y = 0.0
        self._glove_side = "top"
        self._fire_side = "bottom"
        self._burst = 0
        self.orbit_angle = -math.pi / 2
        self.facing = "bottom"  # lado onde está encostado; o rosto aponta para o lado oposto

        # forma 2
        self.dir = (0, 0)
        self.move_t = 1.0
        self.cross_cooldown = 0
        self.fly_path: list[pygame.Vector2] = []
        self.fly_tiles = 0
        self.fly_last_tile = (-1, -1)

        self._sync_hitbox()
        self._start_orbit()

    # ------------------------------------------------------------------
    # Propriedades de leitura
    # ------------------------------------------------------------------
    @property
    def rage(self) -> float:
        """1.0 -> 1.4 conforme leva hits na forma atual (ataques ficam mais rápidos)."""
        taken = self.form_hp - self.hp
        return 1.0 + 0.4 * min(1.0, taken / max(1, self.form_hp - 1))

    @property
    def hit_w(self) -> int:
        return int(T * (GIANT_HITBOX_TILES if self.form == 1 else SMALL_HITBOX_TILES))

    @property
    def hit_h(self) -> int:
        return self.hit_w

    @property
    def vulnerable(self) -> bool:
        if self.form == 1:
            return self.state == St.TIRED
        return self.state in SMALL_GROUND_STATES

    @property
    def harmless(self) -> bool:
        """Sem colisão nenhuma (nem dano de contato, nem leva dano)."""
        if self.hidden or self.state in (St.TRANSFORM, St.DYING):
            return True
        return self.state == St.FLY and not FLY_CONTACT_DAMAGE

    @property
    def is_passive(self) -> bool:
        """Compatibilidade com o DragonBoss: True quando pode levar dano."""
        return self.vulnerable

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _set(self, state: St) -> None:
        self.state = state
        self.timer = 0

    def _go(self, state: St, to: pygame.Vector2) -> None:
        self._from = self.pos.copy()
        self._to = pygame.Vector2(to)
        self._set(state)

    def _glide(self, frames: float) -> bool:
        """Move de _from até _to com suavização. True quando chegou."""
        t = min(1.0, self.timer / max(1.0, frames))
        ease = t * t * (3 - 2 * t)
        self.pos = self._from.lerp(self._to, ease)
        return t >= 1.0

    def _sync_hitbox(self) -> None:
        self.rect.size = (self.hit_w, self.hit_h)
        if self.harmless:
            self.rect.topleft = (-10000, -10000)
        else:
            self.rect.center = (round(self.pos.x), round(self.pos.y))

    def _stand_pos(self, side: str) -> pygame.Vector2:
        """Posição de parada num lado: o corpo fica meio dentro da parede, como no jogo original."""
        a, d = self.arena, STAND_INSET_TILES * T
        if side == "top":
            return pygame.Vector2(a.centerx, a.top + d)
        if side == "bottom":
            return pygame.Vector2(a.centerx, a.bottom - d)
        if side == "left":
            return pygame.Vector2(a.left + d, a.centery)
        return pygame.Vector2(a.right - d, a.centery)

    def _outside(self, side: str, p: pygame.Vector2, dist: float = T * 3) -> pygame.Vector2:
        v = OUT_VEC[side]
        return p + pygame.Vector2(v) * dist

    def _hands(self, side: str | None = None) -> tuple[pygame.Vector2, pygame.Vector2]:
        """Posição das duas mãos: nos ombros, de cada lado do corpo (perpendicular ao lado em que ele está)."""
        side = side or self._face_side()
        off = pygame.Vector2(OUT_VEC[side]).rotate(90) * (self.hit_w * 0.75)
        return self.pos - off, self.pos + off

    def _face_side(self) -> str:
        """Lado da arena em que o boss está encostado (o rosto aponta para dentro)."""
        return self.facing

    def _tile(self, p: pygame.Vector2 | None = None) -> tuple[int, int]:
        p = self.pos if p is None else p
        return int(p.x // T), int(p.y // T)

    def _tile_center(self, col: int, row: int) -> pygame.Vector2:
        return pygame.Vector2((col + 0.5) * T, (row + 0.5) * T)

    def _clear_hazards(self) -> None:
        self.gloves.clear()
        self.jets.clear()
        self.telegraph.clear()
        self.gloves_state = "home"

    # ------------------------------------------------------------------
    # Dano
    # ------------------------------------------------------------------
    def take_damage(self, amount: int = 1) -> bool:
        """Aplica dano se estiver vulnerável. Retorna True se o boss morreu de vez."""
        if not self.alive or not self.vulnerable or self.hurt_frames > 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.hurt_frames = HURT_FRAMES
        if self.hp > 0:
            return False
        self._clear_hazards()
        if self.form == 1:
            self._set(St.TRANSFORM)
            return False
        self._set(St.DYING)
        return True

    def check_explosion_collision(self, bombs: list) -> None:
        if not self.alive or not self.vulnerable or self.hurt_frames > 0 or self.harmless:
            return
        for bomb in bombs:
            if not bomb.exploding or any(bomb is b for b in self.own_bombs):
                continue  # as bombas do próprio boss não o machucam
            for col, row in bomb.explosion_tiles:
                fire = pygame.Rect(col * T, row * T, T, T)
                if self.rect.colliderect(fire):
                    self.take_damage(1)
                    return

    # ------------------------------------------------------------------
    # Update principal
    # ------------------------------------------------------------------
    def update(
        self,
        arena_rect: pygame.Rect,
        player=None,
        projectiles=None,
        level=None,
        bombs: list | None = None,
        **_ignored,
    ) -> None:
        if not self.alive:
            return
        self.arena = arena_rect
        self.level = level if level is not None else self.level
        self.anim_tick += 1
        self.timer += 1
        if self.hurt_frames > 0:
            self.hurt_frames -= 1
        if self.cross_cooldown > 0:
            self.cross_cooldown -= 1
        self.own_bombs = [b for b in self.own_bombs if not b.finished]

        handler = {
            St.ORBIT: self._tick_orbit,
            St.DASH_WARN: self._tick_dash_warn,
            St.DASH: self._tick_dash,
            St.GLOVES_MOVE: self._tick_gloves_move,
            St.GLOVES_HOLD: self._tick_gloves_hold,
            St.FIRE_MOVE: self._tick_fire_move,
            St.FIRE_CHARGE: self._tick_fire_charge,
            St.FIRE_WAIT: self._tick_fire_wait,
            St.TIRED: self._tick_tired,
            St.TRANSFORM: self._tick_transform,
            St.DYING: self._tick_dying,
            St.WALK: self._tick_walk,
            St.CROSS_WARN: self._tick_cross_warn,
            St.CROSS_FIRE: self._tick_cross_fire,
            St.FLY: self._tick_fly,
            St.LAND: self._tick_land,
        }[self.state]
        handler(player, bombs)

        self._update_hazards(player)
        self._sync_hitbox()

    def _update_hazards(self, player) -> None:
        grid = self.level.grid if self.level is not None else [[0]]
        for g in self.gloves:
            g.update()
        for j in self.jets:
            j.update(grid, self.arena)
        self.jets = [j for j in self.jets if j.active]

        if self.gloves_state == "out" and self.gloves and all(g.done for g in self.gloves):
            self.gloves.clear()  # saíram do mapa; esperando _try_recall
        if self.gloves_state == "returning" and all(g.done for g in self.gloves):
            self.gloves.clear()
            self.gloves_state = "home"

        if player is None or getattr(player, "is_busy", False):
            return
        prect = player.rect
        for hz in (*self.gloves, *self.jets):
            if hz.harmful and prect.colliderect(hz.rect):
                player.take_damage()
                return

    # ==================================================================
    # FORMA 1 - ROBÔ GIGANTE
    # ==================================================================
    def _advance_giant(self) -> None:
        self._step = (self._step + 1) % len(GIANT_CYCLE)
        name = GIANT_CYCLE[self._step]
        if name == "orbit":
            self._start_orbit()
        elif name == "dash":
            self._start_dash()
        elif name == "gloves":
            self._start_gloves()
        elif name == "fire":
            self._start_fire()
        else:
            self._set(St.TIRED)

    # --- ORBIT -------------------------------------------------------
    def _start_orbit(self) -> None:
        self.hidden = False
        half = random.choice(("top", "bottom"))
        other = "bottom" if half == "top" else "top"
        d = random.choice((-1, 1))
        self._dash_plan = [(half, d), (other, -d)]  # 2ª investida vem pelo lado contrário
        self._dash_i = 0
        a = self.arena
        rx, ry = a.w * 0.30, a.h * 0.26
        self.orbit_angle = math.atan2((self.pos.y - a.centery) / ry, (self.pos.x - a.centerx) / rx)
        self._set(St.ORBIT)

    def _tick_orbit(self, player, bombs) -> None:
        a = self.arena
        rx, ry = a.w * 0.30, a.h * 0.26
        self.orbit_angle += 0.013 * self.speed_mult * self.rage
        target = pygame.Vector2(
            a.centerx + math.cos(self.orbit_angle) * rx,
            a.centery + math.sin(self.orbit_angle) * ry,
        )
        self.pos += (target - self.pos) * 0.12
        if self.timer >= ORBIT_FRAMES / self.rage:
            self._advance_giant()

    # --- DASH (investida) -----------------------------------------------
    def _start_dash(self) -> None:
        self._dash_half, self._dash_dir = self._dash_plan[self._dash_i]
        self.facing = "right" if self._dash_dir < 0 else "left"  # rosto aponta para onde vai
        self._dash_i += 1
        self._lane_y = self.arena.centery
        self.hidden = True  # some e reaparece do lado de fora
        self._set(St.DASH_WARN)

    def _lane_for(self, py: float) -> float:
        a, hh = self.arena, self.hit_h / 2
        top = a.top if self._dash_half == "top" else a.centery
        bot = a.centery if self._dash_half == "top" else a.bottom
        return _clamp(py, top + hh, bot - hh)

    def _tick_dash_warn(self, player, bombs) -> None:
        if player is not None and self.timer < DASH_WARN_FRAMES - DASH_LOCK_FRAMES:
            self._lane_y = self._lane_for(player.rect.centery)
        else:
            self._lane_y = self._lane_for(self._lane_y)
        a = self.arena
        self.telegraph = [pygame.Rect(a.left, round(self._lane_y - self.hit_h / 2), a.w, self.hit_h)]
        self.telegraph_color = (255, 70, 60)
        if self.timer >= DASH_WARN_FRAMES:
            start_x = a.right + self.hit_w if self._dash_dir < 0 else a.left - self.hit_w
            self.pos = pygame.Vector2(start_x, self._lane_y)
            self.hidden = False
            self._set(St.DASH)

    def _tick_dash(self, player, bombs) -> None:
        a = self.arena
        self.pos.x += self._dash_dir * DASH_SPEED * self.speed_mult * self.rage
        self.telegraph = []
        if self._dash_dir < 0 and self.pos.x < a.left - self.hit_w:
            self.hidden = True
            self._advance_giant()
        elif self._dash_dir > 0 and self.pos.x > a.right + self.hit_w:
            self.hidden = True
            self._advance_giant()

    # --- GLOVES (luvas) ------------------------------------------------
    def _start_gloves(self) -> None:
        self._glove_side = random.choice(SIDES)
        self.facing = self._glove_side
        stand = self._stand_pos(self._glove_side)
        self.pos = self._outside(self._glove_side, stand)  # entra voando de fora
        self.hidden = False
        self._go(St.GLOVES_MOVE, stand)

    def _tick_gloves_move(self, player, bombs) -> None:
        if self._glide(GLOVES_MOVE_FRAMES):
            self._set(St.GLOVES_HOLD)

    def _launch_gloves(self) -> None:
        """As luvas saem dos ombros e cruzam a arena em linha reta até sair pelo lado oposto."""
        side = self._glove_side
        inward = -pygame.Vector2(OUT_VEC[side])
        span = (self.arena.h if side in ("top", "bottom") else self.arena.w) + T * 3
        speed = GLOVE_SPEED * self.proj_speed_mult * self.rage
        self.gloves = [Glove([tuple(h), tuple(h + inward * span)], speed) for h in self._hands(side)]
        self.gloves_state = "out"

    def _tick_gloves_hold(self, player, bombs) -> None:
        if self.timer == 1:
            self._launch_gloves()
        if self.timer >= GLOVES_HOLD_FRAMES:
            self._advance_giant()

    def _try_recall(self) -> None:
        """Quando as duas luvas já saíram do mapa, elas voltam voando de fora pelo lado onde o boss está."""
        if self.gloves_state != "out" or self.gloves:
            return
        side = self._fire_side
        speed = GLOVE_SPEED * 1.2 * self.proj_speed_mult
        self.gloves = [
            Glove([tuple(h + pygame.Vector2(OUT_VEC[side]) * T * 5), tuple(h)], speed)
            for h in self._hands(side)
        ]
        self.gloves_state = "returning"

    # --- FIRE (rajadas de fogo) --------------------------------------------
    def _start_fire(self) -> None:
        self._fire_side = random.choice([s for s in SIDES if s != self._glove_side])
        self.facing = self._fire_side
        self._burst = 0
        self._go(St.FIRE_MOVE, self._stand_pos(self._fire_side))

    def _tick_fire_move(self, player, bombs) -> None:
        if self._glide(FIRE_MOVE_FRAMES):
            self._begin_fire_charge()

    def _fire_lines(self, burst: int) -> list[pygame.Rect]:
        """Linhas de fogo desta rajada, da mais perto do boss para a mais longe (uma sim, uma não)."""
        parity = FIRE_LINE_PARITIES[min(burst, len(FIRE_LINE_PARITIES) - 1)]
        a, side = self.arena, self._fire_side
        pad = 5
        if side in ("left", "right"):  # linhas verticais, paralelas ao lado do boss
            cols = [c for c in range(a.left // T, a.right // T) if c % 2 == parity]
            if side == "right":
                cols.reverse()
            return [pygame.Rect(c * T + pad, a.top, T - 2 * pad, a.h) for c in cols]
        rows = [r for r in range(a.top // T, a.bottom // T) if r % 2 == parity]
        if side == "bottom":
            rows.reverse()
        return [pygame.Rect(a.left, r * T + pad, a.w, T - 2 * pad) for r in rows]

    def _begin_fire_charge(self) -> None:
        self._set(St.FIRE_CHARGE)
        self.telegraph = []

    def _tick_fire_charge(self, player, bombs) -> None:
        self._try_recall()
        if self.timer >= FIRE_CHARGE_FRAMES / self.rage:
            step = max(6, int(FIRE_LINE_STEP / self.rage))
            for i, rect in enumerate(self._fire_lines(self._burst)):
                self.jets.append(FireLine(rect, i * step, FIRE_WARM_FRAMES, FIRE_BURN_FRAMES))
            self._burst += 1
            self._set(St.FIRE_WAIT)

    def _tick_fire_wait(self, player, bombs) -> None:
        self._try_recall()
        if any(isinstance(j, FireLine) for j in self.jets):
            self.timer = 0  # espera o fogo apagar; o intervalo só conta depois
            return
        if self.timer < FIRE_GAP_FRAMES:
            return
        if self._burst < len(FIRE_LINE_PARITIES):
            self._begin_fire_charge()
        else:
            self._advance_giant()

    # --- TIRED (vulnerável) -------------------------------------------------
    def _tick_tired(self, player, bombs) -> None:
        self._try_recall()
        if self.timer >= TIRED_FRAMES / self.rage:
            self._advance_giant()

    # ==================================================================
    # TRANSFORMAÇÃO / MORTE
    # ==================================================================
    def _tick_transform(self, player, bombs) -> None:
        self.telegraph = []
        if self.timer >= TRANSFORM_FRAMES:
            self._begin_small()

    def _begin_small(self) -> None:
        self.form = 2
        self.hp = self.form_hp
        self.hurt_frames = 0
        self.hidden = False
        self.cross_cooldown = 90
        cols = len(self.level.grid[0]) if self.level else 15
        rows = len(self.level.grid) if self.level else 13
        self.pos = self._tile_center(cols // 2, rows // 2)
        self._walk_begin()

    def _tick_dying(self, player, bombs) -> None:
        if self.timer >= DYING_FRAMES:
            self.alive = False

    # ==================================================================
    # FORMA 2 - ROBÔ PEQUENO
    # ==================================================================
    def _walk_begin(self) -> None:
        c, r = self._tile()
        self.pos = self._tile_center(c, r)
        self._from = self.pos.copy()
        self._to = self.pos.copy()
        self.dir = (0, 0)
        self.move_t = 1.0
        self._set(St.WALK)

    def _free(self, col: int, row: int, bombs: list | None) -> bool:
        grid = self.level.grid
        if not (0 <= row < len(grid) and 0 <= col < len(grid[0])) or grid[row][col] in SOLID_TILES:
            return False
        for b in bombs or []:
            if not b.exploding and b.rect.centerx // T == col and b.rect.centery // T == row:
                return False
        return True

    def _line_clear(self, c0: int, r0: int, c1: int, r1: int) -> bool:
        grid = self.level.grid
        dc, dr = (c1 > c0) - (c1 < c0), (r1 > r0) - (r1 < r0)
        c, r = c0 + dc, r0 + dr
        while (c, r) != (c1, r1):
            if grid[r][c] in SOLID_TILES:
                return False
            c, r = c + dc, r + dr
        return True

    def _sees_player(self, player) -> bool:
        if player is None or self.level is None:
            return False
        c, r = self._tile()
        pc, pr = player.rect.centerx // T, player.rect.centery // T
        if c != pc and r != pr:
            return False
        if abs(c - pc) + abs(r - pr) > SEE_RANGE_TILES:
            return False
        return self._line_clear(c, r, pc, pr)

    def _tick_walk(self, player, bombs) -> None:
        if self.level is None:
            return
        if self.move_t >= 1.0:  # chegou no centro de um tile: decide o próximo passo
            self.pos = self._to.copy()
            if self.cross_cooldown <= 0 and self._sees_player(player):
                self._start_cross_warn()
                return
            self._pick_direction(player, bombs)
        if self.dir != (0, 0):
            self.move_t = min(1.0, self.move_t + SMALL_WALK_SPEED * self.speed_mult * self.rage / T)
            self.pos = self._from.lerp(self._to, self.move_t)

    def _pick_direction(self, player, bombs) -> None:
        c, r = self._tile(self._to)
        opts = [d for d in DIRS if self._free(c + d[0], r + d[1], bombs)]
        if not opts:
            self.dir, self.move_t = (0, 0), 1.0
            return
        back = (-self.dir[0], -self.dir[1])
        opts = [d for d in opts if d != back] or opts
        if player is not None and random.random() < 0.35:  # às vezes vai em direção ao jogador
            pc, pr = player.rect.centerx // T, player.rect.centery // T
            opts.sort(key=lambda d: abs(c + d[0] - pc) + abs(r + d[1] - pr))
            self.dir = opts[0]
        else:
            self.dir = random.choice(opts)
        self._from = self._to.copy()
        self._to = self._tile_center(c + self.dir[0], r + self.dir[1])
        self.move_t = 0.0

    def _start_cross_warn(self) -> None:
        c, r = self._tile()
        self.pos = self._tile_center(c, r)
        self.telegraph_color = (255, 40, 40)
        self.telegraph = []
        for dc, dr in DIRS:
            n = 0
            while n < CROSS_RANGE_TILES and self.level.grid[r + dr * (n + 1)][c + dc * (n + 1)] not in SOLID_TILES:
                n += 1
            if n == 0:
                continue
            if dc:
                x0 = (c + 1) * T if dc > 0 else (c - n) * T
                self.telegraph.append(pygame.Rect(x0, r * T, n * T, T))
            else:
                y0 = (r + 1) * T if dr > 0 else (r - n) * T
                self.telegraph.append(pygame.Rect(c * T, y0, T, n * T))
        self._set(St.CROSS_WARN)

    def _tick_cross_warn(self, player, bombs) -> None:
        if self.timer >= CROSS_WARN_FRAMES:
            self.telegraph = []
            for dc, dr in DIRS:
                self.jets.append(
                    FireJet(
                        self.pos.x, self.pos.y, dc, dr,
                        CROSS_JET_SPEED * self.proj_speed_mult,
                        (230, 40, 40), stop_at_walls=True, max_dist=CROSS_RANGE_TILES * T,
                    )
                )
            self._set(St.CROSS_FIRE)

    def _tick_cross_fire(self, player, bombs) -> None:
        if self.timer >= CROSS_AFTER_FRAMES:
            self._start_fly()

    def _start_fly(self) -> None:
        """Voa em L pelos corredores (assim sempre dá para soltar bombas no caminho)."""
        cols, rows = len(self.level.grid[0]), len(self.level.grid)
        corners = [(1, 1), (cols - 2, 1), (1, rows - 2), (cols - 2, rows - 2)]
        c, r = self._tile()
        corners.sort(key=lambda p: -(abs(p[0] - c) + abs(p[1] - r)))
        tc, tr = random.choice(corners[:3])  # um dos 3 cantos mais distantes
        if r % 2 == 1:  # está numa linha de corredor: anda na horizontal e depois na vertical
            mid = (tc, r)
        else:  # está numa coluna de corredor: anda na vertical e depois na horizontal
            mid = (c, tr)
        self.fly_path = [self._tile_center(*mid), self._tile_center(tc, tr)]
        self.fly_tiles = 0
        self.fly_last_tile = (-1, -1)
        self._set(St.FLY)

    def _tick_fly(self, player, bombs) -> None:
        step = FLY_SPEED * self.speed_mult * self.rage
        while step > 0 and self.fly_path:
            delta = self.fly_path[0] - self.pos
            dist = delta.length()
            if dist <= step:
                self.pos = self.fly_path.pop(0)
                step -= dist
            else:
                self.pos += delta.normalize() * step
                step = 0
        tile = self._tile()
        if tile != self.fly_last_tile:
            self.fly_last_tile = tile
            if self.fly_tiles % BOMB_EVERY_TILES == 0:
                self._drop_bomb(bombs)
            self.fly_tiles += 1
        if not self.fly_path:
            self._set(St.LAND)

    def _drop_bomb(self, bombs: list | None) -> None:
        if bombs is None or self.level is None:
            return
        c, r = self._tile()
        if not self.level.is_walkable(c, r):
            return
        if any(b.rect.centerx // T == c and b.rect.centery // T == r for b in bombs):
            return
        bomb = Bomb(c, r, MAX_FIRE_LIMIT)  # bomba normal, alcance máximo
        bombs.append(bomb)
        self.own_bombs.append(bomb)

    def _tick_land(self, player, bombs) -> None:
        if self.timer >= LAND_FRAMES / self.rage:
            self.cross_cooldown = CROSS_COOLDOWN_FRAMES
            c, r = self._tile()
            self.pos = self._tile_center(c, r)
            self._walk_begin()

    # ==================================================================
    # DESENHO
    # ==================================================================
    def _blit_sprite(self, surface: pygame.Surface, key: str, center, size: int) -> bool:
        frames = self.sprites.get(key)
        if not frames:
            return False
        frame = frames[(self.anim_tick // 8) % len(frames)]
        if frame.get_size() != (size, size):
            frame = pygame.transform.scale(frame, (size, size))
        surface.blit(frame, frame.get_rect(center=center))
        return True

    def _draw_telegraph(self, surface: pygame.Surface) -> None:
        if not self.telegraph:
            return
        pulse = 70 + int(50 * abs(math.sin(self.anim_tick * 0.18)))
        for rect in self.telegraph:
            overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
            overlay.fill((*self.telegraph_color, pulse))
            surface.blit(overlay, rect.topleft)

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive:
            return
        self._draw_telegraph(surface)
        for g in self.gloves:
            g.draw(surface)
        for j in self.jets:
            j.draw(surface)
        if self.hidden:
            return
        if self.hurt_frames > 0 and (self.hurt_frames // 3) % 2 == 0:
            return

        cx, cy = round(self.pos.x), round(self.pos.y)
        if self.state == St.TRANSFORM and (self.timer // 4) % 2 == 0:
            cx += random.randint(-3, 3)
        if self.state == St.DYING:
            cx += random.randint(-4, 4)
            cy += self.timer // 6
            if (self.timer // 5) % 2 == 0:
                pygame.draw.circle(surface, (255, 240, 180), (cx, cy), T // 2 + self.timer // 4)
        if self.form == 1:
            self._draw_giant(surface, cx, cy)
        else:
            self._draw_small(surface, cx, cy)

    def _draw_giant(self, surface: pygame.Surface, cx: int, cy: int) -> None:
        size = int(T * GIANT_SPRITE_TILES)
        key = "giant_tired" if self.state == St.TIRED else "giant"
        if self._blit_sprite(surface, key, (cx, cy), size):
            return
        tired = self.state == St.TIRED
        face = -pygame.Vector2(OUT_VEC[self.facing])  # direção para onde o rosto aponta
        side = face.rotate(90)  # direção dos ombros
        body = pygame.Rect(0, 0, int(size * 0.8), int(size * 0.8))
        body.center = (cx, cy + (3 if tired and (self.anim_tick // 10) % 2 else 0))
        pygame.draw.rect(surface, (110, 130, 180) if tired else (50, 55, 75), body, border_radius=18)
        pygame.draw.rect(surface, (235, 150, 40), body, width=4, border_radius=18)
        visor_c = pygame.Vector2(cx, cy) + face * (body.w * 0.28)
        visor = pygame.Rect(0, 0, 34 if face.y else 14, 14 if face.y else 34)
        visor.center = (round(visor_c.x), round(visor_c.y))
        pygame.draw.rect(surface, (255, 80, 70), visor, border_radius=6)
        if self.gloves_state != "out":  # luvas nos ombros (somem enquanto estão voando)
            for sgn in (-1, 1):
                p = pygame.Vector2(cx, cy) + side * sgn * (self.hit_w * 0.75)
                pygame.draw.circle(surface, (235, 150, 40), (round(p.x), round(p.y)), 13)

    def _draw_small(self, surface: pygame.Surface, cx: int, cy: int) -> None:
        size = int(T * SMALL_SPRITE_TILES)
        flying = self.state == St.FLY
        if flying:  # sombra no chão + corpo levantado
            shadow = pygame.Surface((T, T // 2), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
            surface.blit(shadow, shadow.get_rect(center=(cx, cy + T // 4)))
            cy -= 22
        key = "small_air" if flying else "small"
        if self._blit_sprite(surface, key, (cx, cy), size):
            return
        r = T // 2 - 2
        pygame.draw.circle(surface, (25, 25, 35), (cx, cy), r)
        pygame.draw.circle(surface, (255, 255, 255) if flying else (90, 200, 255), (cx, cy), r, 3)
        pygame.draw.circle(surface, (255, 90, 90), (cx, cy - 4), 6)
        if self.state == St.CROSS_WARN and (self.timer // 5) % 2 == 0:
            pygame.draw.circle(surface, (255, 60, 60), (cx, cy), r + 4, 4)