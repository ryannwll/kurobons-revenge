"""Gerenciador global de chefes de fase para Kurobon's Revenge.

Arquitetura modular:
- Concentra apenas as regras globais de detecção de boss battle (`is_boss_stage`),
  limites globais de balanceamento (HP e tempo) e a fábrica `create_stage_boss(...)`.
- Cada chefe vive em seu próprio módulo:
  - `src/boss_dragon.py` -> DragonBoss (fases *-6, ex.: 1-6)
  - `src/boss_black.py`  -> BlackBomberBoss (fases de rival / Mundo 2, ex.: 2-6)
"""

from __future__ import annotations

import pygame

from src.boss_black import BlackBomberBoss, load_black_boss_sprites
from src.boss_dragon import (
    BOSS_HITBOX_H,
    BOSS_HITBOX_W,
    BOSS_SPRITE_SIZE,
    BOSS_SPRITE_TILES,
    BOSS_TOTAL_HP,
    BossProjectile,
    DragonBoss,
)

try:
    from src.boss_dragon import load_dragon_boss_frames
except ImportError:
    def load_dragon_boss_frames() -> tuple[list[pygame.Surface] | None, list[pygame.Surface] | None]:
        return None, None

BOSS_HP_CEIL = BOSS_TOTAL_HP
BOSS_TIME_LIMIT_SECONDS = 480
STAGE_TIME_LIMIT_SECONDS = 360

STAGE_BOSS_MAP: dict[str, str] = {
    "1-6": "dragon",
    "2-6": "black",
}

__all__ = [
    "BOSS_SPRITE_TILES",
    "BOSS_SPRITE_SIZE",
    "BOSS_HITBOX_W",
    "BOSS_HITBOX_H",
    "BOSS_TOTAL_HP",
    "BOSS_HP_CEIL",
    "BOSS_TIME_LIMIT_SECONDS",
    "STAGE_TIME_LIMIT_SECONDS",
    "STAGE_BOSS_MAP",
    "BossProjectile",
    "DragonBoss",
    "BlackBomberBoss",
    "load_black_boss_sprites",
    "load_dragon_boss_frames",
    "is_boss_stage",
    "resolve_boss_kind",
    "create_stage_boss",
]


def is_boss_stage(stage_code: str | None, is_boss_flag: bool = False, has_spawns: bool = False) -> bool:
    """Regra global: toda fase *-6 (independente do mundo) ou marcada como boss é uma boss battle."""
    if is_boss_flag or has_spawns:
        return True
    if not stage_code:
        return False
    return stage_code.strip().endswith("-6")


def resolve_boss_kind(stage_code: str | None, boss_key: str | None = None) -> str:
    """Resolve qual chefe deve ser instanciado para a fase."""
    if boss_key:
        normalized_key = boss_key.strip().lower()
        if normalized_key in ("dragon", "black", "kurobon"):
            return "black" if normalized_key == "kurobon" else normalized_key

    if stage_code:
        normalized_code = stage_code.strip().lower()
        if normalized_code in STAGE_BOSS_MAP:
            return STAGE_BOSS_MAP[normalized_code]
        if normalized_code.startswith("2-") and normalized_code.endswith("-6"):
            return "black"

    return "dragon"


def create_stage_boss(
    stage_code: str | None,
    col: int,
    row: int,
    *,
    boss_key: str | None = None,
    boss_frames: list[pygame.Surface] | None = None,
    boss_passive_frames: list[pygame.Surface] | None = None,
    speed_mult: float = 1.0,
    proj_speed_mult: float = 1.0,
    hp_mult: float = 1.0,
) -> DragonBoss | BlackBomberBoss:
    """Fábrica global de chefes: instancia o chefe correspondente ao código da fase."""
    kind = resolve_boss_kind(stage_code, boss_key=boss_key)

    if kind == "black":
        return BlackBomberBoss(
            col,
            row,
            sprites=load_black_boss_sprites(),
            speed_mult=speed_mult,
            proj_speed_mult=proj_speed_mult,
            hp_mult=hp_mult,
        )

    boss = DragonBoss(
        col,
        row,
        max_hp=BOSS_TOTAL_HP,
        frames=boss_frames or [],
        speed_mult=speed_mult,
        proj_speed_mult=proj_speed_mult,
        hp_mult=hp_mult,
    )
    if boss_passive_frames:
        boss.passive_frames = boss_passive_frames
    return boss