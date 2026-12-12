"""Arena grid management, fixed/endless map loading, and tile rendering."""

import os
import random
import pygame

from src.settings import (
    EXIT_COLOR,
    FLOOR_COLOR,
    HARD_WALL_COLOR,
    SOFT_BLOCK_COLOR,
    TILE_SIZE,
)
from src.stages import StageDefinition, WORLD_1_STAGES

TILE_FLOOR = 0
TILE_HARD_WALL = 1
TILE_SOFT_BLOCK = 2

SRC_TILE_SIZE = 16
BREAK_ANIM_DURATION = 260


class Level:
    """Represents the active arena grid, spawn coordinates, exit portal, and tileset."""

    def __init__(
        self,
        stage: StageDefinition | None = None,
        endless_level: int | None = None,
    ) -> None:
        self.endless_level = endless_level
        self.is_boss = False
        self.stage_code = ""
        self.stage_title = ""

        self.player_spawn: tuple[int, int] = (1, 1)
        self.enemy_spawns: list[tuple[int, int]] = []
        self.boss_spawns: list[tuple[int, int]] = []
        self.save_spot: tuple[int, int] | None = None
        self.exit_pos: tuple[int, int] | None = None
        self.exit_revealed: bool = False

        self.grid: list[list[int]] = []
        self.cols: int = 13
        self.rows: int = 11
        self.breaking_blocks: dict[tuple[int, int], int] = {}

        if endless_level is not None:
            self._build_endless_level(endless_level)
        else:
            target_stage = stage if stage is not None else WORLD_1_STAGES[0]
            self._load_fixed_stage(target_stage)

        self.tileset_loaded = False
        self.floor_tile: pygame.Surface | None = None
        self.hard_wall_tile: pygame.Surface | None = None
        self.pillar_tile: pygame.Surface | None = None
        self.soft_block_tile: pygame.Surface | None = None
        self.sudden_death_tile: pygame.Surface | None = None
        self.break_frames: list[pygame.Surface] = []
        self._load_tileset()

    def _load_fixed_stage(self, stage: StageDefinition) -> None:
        self.stage_code = stage.code
        self.stage_title = f"{stage.code} - {stage.name}"
        self.is_boss = stage.is_boss
        self.rows = len(stage.layout)
        self.cols = len(stage.layout[0])
        self.grid = []

        soft_candidates: list[tuple[int, int]] = []

        for r, row_str in enumerate(stage.layout):
            row_tiles: list[int] = []
            for c, ch in enumerate(row_str):
                if ch == "#":
                    row_tiles.append(TILE_HARD_WALL)
                elif ch == "B":
                    row_tiles.append(TILE_SOFT_BLOCK)
                    soft_candidates.append((c, r))
                elif ch == "S":
                    row_tiles.append(TILE_SOFT_BLOCK)
                    self.save_spot = (c, r)
                elif ch == "P":
                    row_tiles.append(TILE_FLOOR)
                    self.player_spawn = (c, r)
                elif ch == "E":
                    row_tiles.append(TILE_FLOOR)
                    self.enemy_spawns.append((c, r))
                elif ch == "X":
                    row_tiles.append(TILE_FLOOR)
                    self.boss_spawns.append((c, r))
                else:
                    row_tiles.append(TILE_FLOOR)
            self.grid.append(row_tiles)

        if soft_candidates:
            self.exit_pos = random.choice(soft_candidates)

    def _build_endless_level(self, level_num: int) -> None:
        self.stage_code = f"LEVEL {level_num}"
        self.stage_title = f"LEVEL {level_num}"
        self.is_boss = False

        growth = min((level_num - 1) // 3, 4)
        self.cols = 13 + (growth * 2)
        self.rows = 11 + ((growth // 2) * 2)
        self.player_spawn = (1, 1)

        safe_zone = {(1, 1), (2, 1), (1, 2)}
        soft_candidates: list[tuple[int, int]] = []
        floor_candidates: list[tuple[int, int]] = []

        self.grid = []
        for r in range(self.rows):
            row_tiles: list[int] = []
            for c in range(self.cols):
                is_border = r == 0 or r == self.rows - 1 or c == 0 or c == self.cols - 1
                is_pillar = (r % 2 == 0) and (c % 2 == 0)
                if is_border or is_pillar:
                    row_tiles.append(TILE_HARD_WALL)
                elif (c, r) in safe_zone:
                    row_tiles.append(TILE_FLOOR)
                elif random.random() < min(0.35 + level_num * 0.02, 0.60):
                    row_tiles.append(TILE_SOFT_BLOCK)
                    soft_candidates.append((c, r))
                else:
                    row_tiles.append(TILE_FLOOR)
                    floor_candidates.append((c, r))
            self.grid.append(row_tiles)

        if soft_candidates:
            self.exit_pos = random.choice(soft_candidates)

        enemy_total = min(2 + (level_num // 2), 8)
        random.shuffle(floor_candidates)
        self.enemy_spawns = floor_candidates[:enemy_total]

    def _load_tileset(self) -> None:
        """Load 16x16 tiles using verified coordinates from beta_stage2.png."""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprites_dir = os.path.join(base_dir, "assets", "sprites")

        sprite_path = os.path.join(sprites_dir, "beta_stage2.png")
        if not os.path.exists(sprite_path):
            sprite_path = os.path.join(sprites_dir, "beta_stage1.png")
        if not os.path.exists(sprite_path):
            return

        sheet = pygame.image.load(sprite_path).convert_alpha()
        w, h = sheet.get_width(), sheet.get_height()

        def slice_tile(col: int, row: int) -> pygame.Surface:
            rect = pygame.Rect(
                col * SRC_TILE_SIZE, row * SRC_TILE_SIZE, SRC_TILE_SIZE, SRC_TILE_SIZE
            )
            if rect.right > w or rect.bottom > h:
                return pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
            raw = sheet.subsurface(rect).copy()
            return pygame.transform.scale(raw, (TILE_SIZE, TILE_SIZE))

        # Coordenadas conferidas na grade 16px (col, row):
        self.floor_tile = slice_tile(2, 1)           # Grama verde limpa
        self.hard_wall_tile = slice_tile(1, 0)       # Parede externa
        self.pillar_tile = slice_tile(3, 2)          # Pilar interno
        self.soft_block_tile = slice_tile(0, 13)     # Soft Block (tijolo cinza)
        self.sudden_death_tile = slice_tile(0, 14)   # Sudden Death Block
        self.break_frames = [slice_tile(c, 13) for c in range(1, 8)]  # 7 frames de quebra
        self.tileset_loaded = True

    def is_walkable(self, col: int, row: int) -> bool:
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return False
        return self.grid[row][col] == TILE_FLOOR

    def destroy_block(self, col: int, row: int) -> None:
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return
        if self.grid[row][col] == TILE_SOFT_BLOCK:
            self.grid[row][col] = TILE_FLOOR
            self.breaking_blocks[(col, row)] = pygame.time.get_ticks()
            if (col, row) == self.exit_pos:
                self.exit_revealed = True

    def get_exit_rect(self) -> pygame.Rect | None:
        if not self.exit_revealed or self.exit_pos is None:
            return None
        col, row = self.exit_pos
        return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def update(self) -> None:
        now = pygame.time.get_ticks()
        expired = [
            pos
            for pos, start_ms in self.breaking_blocks.items()
            if now - start_ms >= BREAK_ANIM_DURATION
        ]
        for pos in expired:
            del self.breaking_blocks[pos]

    def draw(self, surface: pygame.Surface) -> None:
        now = pygame.time.get_ticks()

        for r in range(self.rows):
            for c in range(self.cols):
                rect = pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                tile = self.grid[r][c]

                if self.tileset_loaded and self.floor_tile:
                    surface.blit(self.floor_tile, rect)
                else:
                    pygame.draw.rect(surface, FLOOR_COLOR, rect)

                if self.exit_revealed and (c, r) == self.exit_pos:
                    pygame.draw.rect(surface, EXIT_COLOR, rect.inflate(-12, -12))

                if tile == TILE_HARD_WALL:
                    is_border = r == 0 or r == self.rows - 1 or c == 0 or c == self.cols - 1
                    if self.tileset_loaded and self.hard_wall_tile and self.pillar_tile:
                        wall_surf = self.hard_wall_tile if is_border else self.pillar_tile
                        surface.blit(wall_surf, rect)
                    else:
                        pygame.draw.rect(surface, HARD_WALL_COLOR, rect)

                elif tile == TILE_SOFT_BLOCK:
                    if self.tileset_loaded and self.soft_block_tile:
                        surface.blit(self.soft_block_tile, rect)
                    else:
                        pygame.draw.rect(surface, SOFT_BLOCK_COLOR, rect)

        if self.tileset_loaded and self.break_frames:
            frame_count = len(self.break_frames)
            for (c, r), start_ms in self.breaking_blocks.items():
                elapsed = now - start_ms
                idx = min(int((elapsed / BREAK_ANIM_DURATION) * frame_count), frame_count - 1)
                rect = pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                surface.blit(self.break_frames[idx], rect)