"""Chefes de fase para Kurobon's Revenge (versão estável da Beta com o Dragão)."""

from __future__ import annotations

import math
import os
import random
import pygame

from src.difficulty import scale_hp_ceil
from src.enemy import EnemyProjectile
from src.settings import TILE_SIZE

PASSIVE_DURATION_FRAMES = 420  # ~7s a 60 FPS no modo passivo
MIN_SHOTS_BEFORE_PASSIVE = 2
MAX_SHOTS_BEFORE_PASSIVE = 5
MAX_PROGRESSION_HITS = 3

# Tamanho do sprite na tela (em tiles) e hitbox como fração do sprite.
# Ajuste estes 3 valores para mudar o tamanho do boss e a "justiça" da colisão.
BOSS_SPRITE_TILES = 3.5
BOSS_SPRITE_SIZE = int(TILE_SIZE * BOSS_SPRITE_TILES)
BOSS_HITBOX_W = 0.45  # largura da hitbox (só o corpo, sem as asas)
BOSS_HITBOX_H = 0.60  # altura da hitbox


class BossProjectile(EnemyProjectile):
    """Projétil do boss: bolinha vermelha do item2.png, com hitbox do tamanho do sprite."""

    _frames: list[pygame.Surface] = []
    _loaded: bool = False

    # Recorte da bolinha vermelha no item2.png (quadrado 10x10 com folga de 1px)
    _SRC_RECT = pygame.Rect(144, 38, 10, 10)
    _BG_COLOR = (112, 136, 88)  # verde de fundo da sprite sheet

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

        # Remove o fundo verde: pixels dessa cor viram transparentes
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

        # Só desativa quando sai completamente do mapa (ignora paredes/blocos)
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
    """Dragão introdutório da Beta: escala até o 3º hit e trava o teto nos hits seguintes."""

    def __init__(
        self,
        col: int,
        row: int,
        max_hp: int = 3,
        frames: list[pygame.Surface] | None = None,
        speed_mult: float = 1.0,
        proj_speed_mult: float = 1.0,
        hp_mult: float = 1.0,
    ) -> None:
        hit_w = int(BOSS_SPRITE_SIZE * BOSS_HITBOX_W)
        hit_h = int(BOSS_SPRITE_SIZE * BOSS_HITBOX_H)
        # Centro do boss: mesmo ponto de antes (canto do spawn + 1 tile)
        center_x = (col + 1) * TILE_SIZE
        center_y = (row + 1) * TILE_SIZE
        x = center_x - hit_w // 2
        y = center_y - hit_h // 2

        self.x = float(x)
        self.y = float(y)
        self.origin_x = float(x)
        self.origin_y = float(y)
        self.rect = pygame.Rect(x, y, hit_w, hit_h)  # hitbox (menor que o sprite)

        scaled_hp = scale_hp_ceil(max_hp, hp_mult)
        self.hp = scaled_hp
        self.max_hp = scaled_hp
        self.speed_mult = speed_mult
        self.proj_speed_mult = proj_speed_mult
        # Sprites vêm prontos do main.py (já escalados). Sem frames, o draw usa o retângulo de fallback.
        self.frames = frames or []
        self.passive_frames: list[pygame.Surface] = []  # versão azulada (vulnerável), setada pelo main
        self.alive = True
        self.is_boss = True

        self.hurt_frames = 0
        self.tired_frames = 0
        self.cycle_timer = 0
        self.shoot_cooldown = 85
        self.anim_tick = 0

        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()

    @property
    def progression_hits(self) -> int:
        """Retorna os hits sofridos limitados ao teto máximo de progressão (3)."""
        hits_taken = max(0, self.max_hp - self.hp)
        return min(MAX_PROGRESSION_HITS, hits_taken)

    def _roll_passive_threshold(self) -> int:
        """Sorteia entre 2 e 5 disparos antes de entrar no modo passivo."""
        return random.randint(MIN_SHOTS_BEFORE_PASSIVE, MAX_SHOTS_BEFORE_PASSIVE)

    def _enter_passive_state(self) -> None:
        """Inicia a janela vulnerável e prepara o próximo ciclo de tiros."""
        self.tired_frames = PASSIVE_DURATION_FRAMES
        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()

    @property
    def is_passive(self) -> bool:
        """Retorna True quando o boss está no estado passivo (sem atacar e vulnerável)."""
        return self.tired_frames > 0

    def take_damage(self, amount: int = 1) -> bool:
        """Aplica dano apenas no modo passivo. Retorna True se o boss morreu."""
        if not self.alive or not self.is_passive or self.hurt_frames > 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.hurt_frames = 45
        self.tired_frames = 0
        self.shots_fired = 0
        self.shots_until_passive = self._roll_passive_threshold()
        if self.hp <= 0:
            self.alive = False
            return True
        return False

    def _projectile_count(self) -> int:
        """Aumenta a quantidade de projéteis até o teto do 3º hit (1 -> 2 -> 3)."""
        return min(3, max(1, self.progression_hits + 1))

    def update(
        self,
        arena_rect: pygame.Rect,
        player=None,
        projectiles: list[EnemyProjectile] | None = None,
        **_ignored,
    ) -> None:
        if not self.alive:
            return

        self.anim_tick += 1
        self.cycle_timer += 1
        if self.hurt_frames > 0:
            self.hurt_frames -= 1
        if self.shoot_cooldown > 0:
            self.shoot_cooldown -= 1

        if self.tired_frames > 0:
            self.tired_frames -= 1
            self.rect.x = max(
                arena_rect.left, min(arena_rect.right - self.rect.w, round(self.x))
            )
            self.rect.y = max(
                arena_rect.top, min(arena_rect.bottom - self.rect.h, round(self.y))
            )
            return

        target_x = self.origin_x + math.cos(self.cycle_timer * 0.025 * self.speed_mult) * (
            arena_rect.w * 0.24
        )
        target_y = self.origin_y + math.sin(self.cycle_timer * 0.04 * self.speed_mult) * (
            arena_rect.h * 0.16
        )
        lerp = min(0.25, 0.08 * self.speed_mult)

        self.x += (target_x - self.x) * lerp
        self.y += (target_y - self.y) * lerp
        self.rect.x = max(
            arena_rect.left, min(arena_rect.right - self.rect.w, round(self.x))
        )
        self.rect.y = max(
            arena_rect.top, min(arena_rect.bottom - self.rect.h, round(self.y))
        )

        if self.shoot_cooldown <= 0 and projectiles is not None:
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
            self.shoot_cooldown = max(65, 110 - prog * 18)

            if self.shots_fired >= self.shots_until_passive:
                self._enter_passive_state()

    def check_explosion_collision(self, bombs: list) -> None:
        if not self.alive or not self.is_passive:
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

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive:
            return
        if self.hurt_frames > 0 and (self.hurt_frames // 3) % 2 == 0:
            return

        if self.frames:
            idx = (self.anim_tick // 8) % len(self.frames)
            if self.is_passive and self.passive_frames:
                frame = self.passive_frames[idx % len(self.passive_frames)]
            else:
                frame = self.frames[idx]
            # O sprite é maior que a hitbox: desenha centralizado nela.
            if frame.get_size() != (BOSS_SPRITE_SIZE, BOSS_SPRITE_SIZE):
                frame = pygame.transform.scale(frame, (BOSS_SPRITE_SIZE, BOSS_SPRITE_SIZE))
            surface.blit(frame, frame.get_rect(center=self.rect.center))
        else:
            body_color = (120, 140, 165) if self.is_passive else (185, 45, 55)
            pygame.draw.rect(surface, body_color, self.rect, border_radius=14)
            pygame.draw.rect(surface, (245, 200, 70), self.rect, width=3, border_radius=14)