"""Entidade de inimigo autônomo e progressão de fases para Kurobon's Revenge."""

from __future__ import annotations

from dataclasses import dataclass
import math
import os
import random
import pygame

from src.difficulty import scale_hp_ceil
from src.settings import ENEMY_COLOR, ENEMY_SPEED, SOLID_TILES, TILE_SIZE

ENEMY_MARGIN = 4
INTERSECTION_TURN_CHANCE = 0.03

_ENEMY_FRAMES_CACHE: dict[str, list[pygame.Surface]] = {}


def _load_archetype_frames(archetype: str) -> list[pygame.Surface]:
    """Carrega e fatia horizontalmente os frames do arquétipo (com cache e fallback)."""
    if archetype in _ENEMY_FRAMES_CACHE:
        return _ENEMY_FRAMES_CACHE[archetype]

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(base_dir, "assets", "sprites", "enemies", f"{archetype}.png"),
        os.path.join(base_dir, "assets", "sprites", f"enemy_{archetype}.png"),
    ]
    sprite_path = next((p for p in candidates if os.path.isfile(p)), None)
    if sprite_path is None:
        _ENEMY_FRAMES_CACHE[archetype] = []
        return []

    sheet = pygame.image.load(sprite_path).convert_alpha()
    w, h = sheet.get_size()
    if w <= 0 or h <= 0:
        _ENEMY_FRAMES_CACHE[archetype] = []
        return []

    # Se for uma tira horizontal (ex: 32x16, 48x16, 64x16), divide em quadros quadrados
    frame_count = max(1, round(w / h)) if w >= h * 1.5 else 1
    frame_w = w // frame_count

    frames: list[pygame.Surface] = []
    for i in range(frame_count):
        rect = pygame.Rect(i * frame_w, 0, frame_w, h)
        frames.append(sheet.subsurface(rect).copy())

    _ENEMY_FRAMES_CACHE[archetype] = frames
    return frames


ARCHETYPE_SETTINGS: dict[str, dict] = {
    "patroller": {
        "speed_mult": 1.0,
        "hp": 1,
        "aggro_tiles": 0.0,
        "shoot_cd_frames": 999999,
        "special_cd_frames": 999999,
        "color": ENEMY_COLOR,
    },
    "chaser": {
        "speed_mult": 1.1,
        "hp": 1,
        "aggro_tiles": 4.5,
        "shoot_cd_frames": 999999,
        "special_cd_frames": 999999,
        "color": (235, 130, 45),
    },
    "shooter": {
        "speed_mult": 0.9,
        "hp": 1,
        "aggro_tiles": 5.5,
        "shoot_cd_frames": 110,
        "special_cd_frames": 999999,
        "color": (165, 85, 230),
    },
    "elite": {
        "speed_mult": 1.05,
        "hp": 3,
        "aggro_tiles": 6.0,
        "shoot_cd_frames": 999999,
        "special_cd_frames": 180,
        "color": (245, 195, 45),
    },
}


@dataclass
class EnemyProjectile:
    """Projétil disparado por inimigos à distância."""

    x: float
    y: float
    vx: float
    vy: float
    radius: int = 7
    active: bool = True

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(
            round(self.x - self.radius),
            round(self.y - self.radius),
            self.radius * 2,
            self.radius * 2,
        )

    def update(self, level_grid: list[list[int]]) -> None:
        if not self.active:
            return
        self.x += self.vx
        self.y += self.vy
        r = self.rect
        rows = len(level_grid)
        cols = len(level_grid[0]) if rows else 0
        if r.left < 0 or r.top < 0:
            self.active = False
            return
        min_c = max(0, r.left // TILE_SIZE)
        max_c = min(cols - 1, r.right // TILE_SIZE)
        min_r = max(0, r.top // TILE_SIZE)
        max_r = min(rows - 1, r.bottom // TILE_SIZE)
        if max_c < 0 or max_r < 0 or min_c >= cols or min_r >= rows:
            self.active = False
            return
        for row_i in range(min_r, max_r + 1):
            for col_i in range(min_c, max_c + 1):
                if level_grid[row_i][col_i] in SOLID_TILES:
                    tile_rect = pygame.Rect(
                        col_i * TILE_SIZE, row_i * TILE_SIZE, TILE_SIZE, TILE_SIZE
                    )
                    if r.colliderect(tile_rect):
                        self.active = False
                        return

    def draw(self, surface: pygame.Surface) -> None:
        if self.active:
            pygame.draw.circle(surface, (255, 110, 175), self.rect.center, self.radius)


class Enemy:
    """Inimigo com suporte aos arquétipos patroller, chaser, shooter e elite."""

    DIRECTIONS: list[tuple[int, int]] = [(0, -1), (0, 1), (-1, 0), (1, 0)]

    def __init__(
        self,
        col: int,
        row: int,
        speed: float = ENEMY_SPEED,
        color: tuple[int, int, int] | None = None,
        archetype: str = "patroller",
        frames: list[pygame.Surface] | None = None,
        speed_mult: float = 1.0,
        proj_speed_mult: float = 1.0,
        hp_mult: float = 1.0,
    ) -> None:
        self.archetype = archetype if archetype in ARCHETYPE_SETTINGS else "patroller"
        arch = ARCHETYPE_SETTINGS[self.archetype]

        size = TILE_SIZE - (ENEMY_MARGIN * 2)
        x = (col * TILE_SIZE) + ENEMY_MARGIN
        y = (row * TILE_SIZE) + ENEMY_MARGIN

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, size, size)

        self.speed = speed * arch["speed_mult"] * speed_mult
        self.proj_speed_mult = proj_speed_mult
        self.hp = max(1, scale_hp_ceil(arch["hp"], hp_mult))
        self.aggro_px = arch["aggro_tiles"] * TILE_SIZE
        self.color = color if color is not None else arch["color"]
        self.frames = frames if frames is not None else _load_archetype_frames(self.archetype)

        self.alive = True
        self.hurt_frames = 0
        self.windup_frames = 0
        self.lunge_frames = 0
        self.shoot_cd = arch["shoot_cd_frames"]
        self.special_cd = arch["special_cd_frames"]
        self.anim_tick = 0

        self.dir_x, self.dir_y = random.choice(self.DIRECTIONS)

    def _is_tile_free(
        self, col: int, row: int, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Verifica se a célula está nos limites e livre de paredes ou bombas no chão."""
        rows = len(level_grid)
        cols = len(level_grid[0])
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if level_grid[row][col] in SOLID_TILES:
            return False
        for bomb in bombs:
            if (
                not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and bomb.col == col
                and bomb.row == row
            ):
                return False
        return True

    def _choose_new_direction(
        self,
        level_grid: list[list[int]],
        bombs: list,
        target_pos: tuple[float, float] | None = None,
    ) -> None:
        """Escolhe direção cardinal válida; se houver alvo em alcance, prioriza aproximação."""
        col = self.rect.centerx // TILE_SIZE
        row = self.rect.centery // TILE_SIZE

        valid_dirs = [
            (dx, dy)
            for dx, dy in self.DIRECTIONS
            if self._is_tile_free(col + dx, row + dy, level_grid, bombs)
        ]

        if not valid_dirs:
            self.dir_x, self.dir_y = 0, 0
            return

        if target_pos is not None:
            tx, ty = target_pos
            scored = sorted(
                valid_dirs,
                key=lambda d: math.hypot(
                    (self.x + d[0] * TILE_SIZE) - tx,
                    (self.y + d[1] * TILE_SIZE) - ty,
                ),
            )
            if random.random() < 0.82:
                self.dir_x, self.dir_y = scored[0]
                return

        opposite = (-self.dir_x, -self.dir_y)
        non_reverse = [d for d in valid_dirs if d != opposite]
        choices = non_reverse if non_reverse else valid_dirs

        self.dir_x, self.dir_y = random.choice(choices)

    def _check_collision(self, level_grid: list[list[int]], bombs: list) -> bool:
        """Retorna True se a caixa de colisão tocar parede sólida ou bomba no chão."""
        for row_index, row in enumerate(level_grid):
            for col_index, tile in enumerate(row):
                if tile in SOLID_TILES:
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE,
                        row_index * TILE_SIZE,
                        TILE_SIZE,
                        TILE_SIZE,
                    )
                    if self.rect.colliderect(wall_rect):
                        return True

        for bomb in bombs:
            if (
                not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and self.rect.colliderect(bomb.tile_rect)
            ):
                return True

        return False

    def _has_clear_line(
        self, target_pos: tuple[float, float], level_grid: list[list[int]]
    ) -> tuple[bool, tuple[int, int]]:
        """Retorna (alinhado_sem_parede, direcao_unitaria) na mesma linha ou coluna."""
        col_a = self.rect.centerx // TILE_SIZE
        row_a = self.rect.centery // TILE_SIZE
        col_b = int(target_pos[0] // TILE_SIZE)
        row_b = int(target_pos[1] // TILE_SIZE)

        if row_a == row_b and col_a != col_b:
            step = 1 if col_b > col_a else -1
            for c in range(col_a + step, col_b, step):
                if level_grid[row_a][c] in SOLID_TILES:
                    return False, (0, 0)
            return True, (step, 0)

        if col_a == col_b and row_a != row_b:
            step = 1 if row_b > row_a else -1
            for r in range(row_a + step, row_b, step):
                if level_grid[r][col_a] in SOLID_TILES:
                    return False, (0, 0)
            return True, (0, step)

        return False, (0, 0)

    def _move_axis(
        self,
        axis: str,
        level_grid: list[list[int]],
        bombs: list,
        step_override: float | None = None,
        target_pos: tuple[float, float] | None = None,
    ) -> bool:
        """Avança o inimigo em um eixo e sorteia nova rota caso ocorra colisão."""
        if axis == "x":
            delta = (
                self.dir_x * step_override
                if step_override is not None
                else self.dir_x * self.speed
            )
            self.x += delta
            self.rect.x = round(self.x)
            if self._check_collision(level_grid, bombs):
                self.x -= delta
                self.rect.x = round(self.x)
                self._choose_new_direction(level_grid, bombs, target_pos=target_pos)
                return True
        else:
            delta = (
                self.dir_y * step_override
                if step_override is not None
                else self.dir_y * self.speed
            )
            self.y += delta
            self.rect.y = round(self.y)
            if self._check_collision(level_grid, bombs):
                self.y -= delta
                self.rect.y = round(self.y)
                self._choose_new_direction(level_grid, bombs, target_pos=target_pos)
                return True
        return False

    def take_damage(self, amount: int = 1) -> None:
        """Aplica dano com invulnerabilidade breve para evitar perder várias vidas num hit."""
        if not self.alive or self.hurt_frames > 0:
            return
        self.hp -= amount
        self.hurt_frames = 24
        if self.hp <= 0:
            self.alive = False

    def update(
        self,
        level_grid: list[list[int]],
        bombs: list,
        player=None,
        projectiles: list[EnemyProjectile] | None = None,
    ) -> None:
        """Atualiza movimentação, percepção e habilidades do inimigo."""
        if not self.alive:
            return

        self.anim_tick += 1
        if self.hurt_frames > 0:
            self.hurt_frames -= 1
        if self.shoot_cd > 0:
            self.shoot_cd -= 1
        if self.special_cd > 0:
            self.special_cd -= 1

        target_pos: tuple[float, float] | None = None
        dist = float("inf")
        if player is not None and getattr(player, "alive", True):
            px = float(getattr(player, "x", player.rect.centerx))
            py = float(getattr(player, "y", player.rect.centery))
            dist = math.hypot(px - self.rect.centerx, py - self.rect.centery)
            if dist <= self.aggro_px:
                target_pos = (px, py)

        if self.lunge_frames > 0:
            self.lunge_frames -= 1
            lunge_step = self.speed * 2.1
            if self.dir_x != 0:
                self._move_axis("x", level_grid, bombs, step_override=lunge_step)
            elif self.dir_y != 0:
                self._move_axis("y", level_grid, bombs, step_override=lunge_step)
            return

        if self.archetype == "elite" and target_pos is not None and self.special_cd <= 0:
            aligned, shot_dir = self._has_clear_line(target_pos, level_grid)
            if aligned and dist <= self.aggro_px * 0.7:
                self.dir_x, self.dir_y = shot_dir
                self.lunge_frames = 12
                self.special_cd = ARCHETYPE_SETTINGS["elite"]["special_cd_frames"]
                return

        if self.archetype == "shooter" and target_pos is not None and projectiles is not None:
            aligned, shot_dir = self._has_clear_line(target_pos, level_grid)
            if aligned and self.shoot_cd <= 0:
                if self.windup_frames <= 0:
                    self.windup_frames = 16
                    self.dir_x, self.dir_y = shot_dir
                    return
                self.windup_frames -= 1
                if self.windup_frames <= 0:
                    proj_spd = 4.2 * self.proj_speed_mult
                    projectiles.append(
                        EnemyProjectile(
                            x=float(self.rect.centerx),
                            y=float(self.rect.centery),
                            vx=shot_dir[0] * proj_spd,
                            vy=shot_dir[1] * proj_spd,
                        )
                    )
                    self.shoot_cd = ARCHETYPE_SETTINGS["shooter"]["shoot_cd_frames"]
                return

        if self.dir_x == 0 and self.dir_y == 0:
            self._choose_new_direction(level_grid, bombs, target_pos=target_pos)
            return

        chase_target = target_pos if self.archetype == "chaser" else None
        aligned_x = abs((self.x - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        aligned_y = abs((self.y - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        turn_chance = INTERSECTION_TURN_CHANCE * (4.0 if chase_target is not None else 1.0)
        if aligned_x and aligned_y and random.random() < turn_chance:
            self._choose_new_direction(level_grid, bombs, target_pos=chase_target)

        if self._move_axis("x", level_grid, bombs, target_pos=chase_target):
            return
        self._move_axis("y", level_grid, bombs, target_pos=chase_target)

    def check_explosion_collision(self, bombs: list) -> None:
        """Aplica dano ao inimigo caso toque em alguma célula de explosão ativa."""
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
                    if self.rect.colliderect(fire_rect):
                        self.take_damage(1)
                        return

    def draw(self, surface: pygame.Surface, sprite: pygame.Surface | None = None) -> None:
        """Desenha o sprite (se carregado) ou o retângulo de fallback do inimigo."""
        if not self.alive:
            return
        if self.hurt_frames > 0 and (self.hurt_frames // 2) % 2 == 0:
            return

        chosen = sprite
        if chosen is None and self.frames:
            chosen = self.frames[(self.anim_tick // 8) % len(self.frames)]

        if chosen is not None:
            scaled = pygame.transform.scale(chosen, (self.rect.w, self.rect.h))
            if self.dir_x < 0:
                scaled = pygame.transform.flip(scaled, True, False)
            surface.blit(scaled, self.rect.topleft)
        else:
            pygame.draw.rect(surface, self.color, self.rect, border_radius=12)


STAGE_ROSTERS: dict[int, list[str]] = {
    1: ["patroller", "patroller", "patroller", "patroller"],
    2: ["patroller", "patroller", "chaser", "chaser"],
    3: ["patroller", "chaser", "shooter", "shooter"],
    4: ["chaser", "shooter", "elite", "elite"],
    5: ["patroller", "chaser", "shooter", "elite", "chaser", "elite"],
}


def build_stage_enemies(
    stage_number: int,
    spawn_cells: list[tuple[int, int]],
    speed: float = ENEMY_SPEED,
    speed_mult: float = 1.0,
    proj_speed_mult: float = 1.0,
    hp_mult: float = 1.0,
) -> list[Enemy]:
    """Cria a lista de inimigos de forma progressiva conforme a fase."""
    if stage_number <= 1:
        roster = STAGE_ROSTERS[1]
    elif stage_number in STAGE_ROSTERS:
        roster = STAGE_ROSTERS[stage_number]
    else:
        roster = STAGE_ROSTERS[5] + ["chaser", "shooter", "elite"]

    enemies: list[Enemy] = []
    for idx, archetype in enumerate(roster):
        if not spawn_cells:
            break
        col, row = spawn_cells[idx % len(spawn_cells)]
        enemies.append(
            Enemy(
                col=col,
                row=row,
                speed=speed,
                archetype=archetype,
                speed_mult=speed_mult,
                proj_speed_mult=proj_speed_mult,
                hp_mult=hp_mult,
            )
        )
    return enemies