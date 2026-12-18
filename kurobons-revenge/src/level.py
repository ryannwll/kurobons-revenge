"""Gerenciamento da grade da arena, mapas Tiled (.tmj), sub-salas e renderização."""

import os
import random
from pathlib import Path
import pygame

from src.settings import (
    EXIT_COLOR,
    FLOOR_COLOR,
    HARD_WALL_COLOR,
    SOFT_BLOCK_COLOR,
    TILE_FLOOR,
    TILE_HARD_WALL,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
)
from src.stages import StageDefinition, WORLD_1_STAGES
from src.tiled_loader import GID_MASK, _apply_flip, load_tiled_map

SRC_TILE_SIZE = 16
BREAK_ANIM_DURATION = 260
EXIT_ANIM_INTERVAL_MS = 220


class Level:
    """Representa a arena ativa ou sub-sala, spawns, jaula/salvamento e saída padrão."""

    def __init__(
        self,
        stage: StageDefinition | None = None,
        endless_level: int | None = None,
        tmj_override: str | Path | None = None,
        is_subroom: bool = False,
    ) -> None:
        self.endless_level = endless_level
        self.is_subroom = is_subroom
        self.is_boss = False
        self.stage_code = ""
        self.stage_title = ""

        self.player_spawn: tuple[int, int] = (1, 1)
        self.enemy_spawns: list[tuple[int, int]] = []
        self.boss_spawns: list[tuple[int, int]] = []
        self.save_spot: tuple[int, int] | None = None
        self.exit_pos: tuple[int, int] | None = None
        self.exit_revealed: bool = False

        # Pontos de sub-sala e jaula de salvamento/resgate
        self.subroom_entries: list[tuple[int, int]] = []
        self.subroom_exit: tuple[int, int] | None = None
        self.cage_pos: tuple[int, int] | None = None
        self.cage_broken: bool = False
        self.rescue_saved: bool = False

        self.grid: list[list[int]] = []
        self.cols: int = 16
        self.rows: int = 13
        self.breaking_blocks: dict[tuple[int, int], int] = {}

        self.is_tiled = False
        self.tiled_base_surface: pygame.Surface | None = None
        self.tiled_soft_surfaces: dict[tuple[int, int], pygame.Surface] = {}

        self.tileset_loaded = False
        self.floor_tile: pygame.Surface | None = None
        self.hard_wall_tile: pygame.Surface | None = None
        self.pillar_tile: pygame.Surface | None = None
        self.soft_block_tile: pygame.Surface | None = None
        self.sudden_death_tile: pygame.Surface | None = None
        self.break_frames: list[pygame.Surface] = []
        self.exit_frames: list[pygame.Surface] = []

        self._load_tileset()
        self._load_exit_sprite()

        if endless_level is not None:
            self._build_endless_level(endless_level)
        else:
            target_stage = stage if stage is not None else WORLD_1_STAGES[0]
            tmj_path = self._resolve_tmj_path(target_stage, tmj_override)
            if tmj_path is not None:
                self._load_tiled_stage(target_stage, tmj_path)
            elif target_stage.layout:
                self._load_fixed_stage(target_stage)
            else:
                self._build_fallback_grid(target_stage, cols=16, rows=13)

    def _resolve_tmj_path(
        self,
        stage: StageDefinition,
        tmj_override: str | Path | None = None,
    ) -> Path | None:
        base_dir = Path(__file__).resolve().parent.parent
        raw = tmj_override or stage.tmj_path
        if raw:
            p = Path(raw)
            if not p.is_absolute():
                p = base_dir / p
            if p.exists():
                return p

        code = stage.code.strip().lower()
        for candidate in (
            base_dir / "assets" / "maps" / f"w{code}.tmj",
            base_dir / "assets" / "maps" / f"{code}.tmj",
        ):
            if candidate.exists():
                return candidate
        return None

    def _build_fallback_grid(self, stage: StageDefinition, cols: int, rows: int) -> None:
        self.stage_code = stage.code
        self.stage_title = f"{stage.code} - {stage.name}"
        self.is_boss = stage.is_boss and not self.is_subroom
        self.cols = cols
        self.rows = rows
        self.player_spawn = (1, 1)
        self.grid = []
        for r in range(rows):
            row_tiles: list[int] = []
            for c in range(cols):
                is_border = r == 0 or r == rows - 1 or c == 0 or c == cols - 1
                is_pillar = (not self.is_subroom) and (r % 2 == 0) and (c % 2 == 0)
                row_tiles.append(TILE_HARD_WALL if (is_border or is_pillar) else TILE_FLOOR)
            self.grid.append(row_tiles)

    def _load_tiled_stage(self, stage: StageDefinition, tmj_path: Path) -> None:
        loaded = load_tiled_map(tmj_path)

        self.is_tiled = True
        self.stage_code = stage.code
        suffix = " (SUB-SALA)" if self.is_subroom else ""
        self.stage_title = f"{stage.code} - {stage.name}{suffix}"
        self.is_boss = bool(stage.is_boss) and not self.is_subroom
        self.cols = int(loaded["cols"])
        self.rows = int(loaded["rows"])
        self.grid = [[TILE_FLOOR for _ in range(self.cols)] for _ in range(self.rows)]

        tile_layers: dict[str, list[list[int]]] = loaded["tile_layers"]
        tiles_by_gid: dict[int, pygame.Surface] = loaded["tiles_by_gid"]

        self.tiled_base_surface = pygame.Surface(
            (self.cols * TILE_SIZE, self.rows * TILE_SIZE), pygame.SRCALPHA
        )
        self.tiled_soft_surfaces = {}
        soft_candidates: list[tuple[int, int]] = []

        def is_soft_layer(name: str) -> bool:
            n = name.lower()
            return any(
                k in n
                for k in (
                    "soft",
                    "break",
                    "quebr",
                    "bloco",
                    "block",
                    "destru",
                    "brick",
                    "caixa",
                    "crate",
                    "obstac",
                )
            )

        def is_solid_layer(name: str) -> bool:
            n = name.lower()
            return any(
                k in n
                for k in ("solid", "wall", "parede", "borda", "hard", "pilar", "pillar")
            )

        def is_exit_layer(name: str) -> bool:
            n = name.lower()
            return any(k in n for k in ("exit", "saida", "saída"))

        print(f"[TILED] Carregando {tmj_path.name} ({self.cols}x{self.rows}):")

        for layer_name, raw_grid in tile_layers.items():
            soft = is_soft_layer(layer_name)
            solid = (not soft) and is_solid_layer(layer_name)
            exit_layer = (not soft) and (not solid) and is_exit_layer(layer_name)

            kind = "SOFT" if soft else ("SOLID" if solid else ("EXIT" if exit_layer else "FLOOR/DECOR"))
            print(f"  - camada '{layer_name}' -> {kind}")

            for r in range(self.rows):
                for c in range(self.cols):
                    raw_gid = raw_grid[r][c]
                    if raw_gid == 0:
                        continue
                    clean_gid = raw_gid & GID_MASK
                    base_tile = tiles_by_gid.get(clean_gid)

                    if soft:
                        self.grid[r][c] = TILE_SOFT_BLOCK
                        soft_candidates.append((c, r))
                        if base_tile is not None:
                            self.tiled_soft_surfaces[(c, r)] = _apply_flip(base_tile, raw_gid)
                    else:
                        if solid:
                            self.grid[r][c] = TILE_HARD_WALL
                        if exit_layer and not self.is_subroom and self.exit_pos is None:
                            self.exit_pos = (c, r)
                        if base_tile is not None:
                            self.tiled_base_surface.blit(
                                _apply_flip(base_tile, raw_gid),
                                (c * TILE_SIZE, r * TILE_SIZE),
                            )

        for obj in loaded["objects"]:
            obj_name = obj.get("name", "").lower()
            obj_type = obj.get("type", "").lower()
            col = max(0, min(self.cols - 1, int(obj["x"] // TILE_SIZE)))
            row = max(0, min(self.rows - 1, int(obj["y"] // TILE_SIZE)))

            if "subroom_exit" in obj_name or "exit_subroom" in obj_name:
                self.subroom_exit = (col, row)
            elif "subroom" in obj_name or "subroom" in obj_type:
                self.subroom_entries.append((col, row))
            elif "cage" in obj_name or "jaula" in obj_name or "cage" in obj_type:
                self.cage_pos = (col, row)
                self.grid[row][col] = TILE_SOFT_BLOCK
            elif "player" in obj_name or "player" in obj_type or obj_name == "p":
                self.player_spawn = (col, row)
            elif "boss" in obj_name or "boss" in obj_type or obj_name == "x":
                if not self.is_subroom:
                    self.boss_spawns.append((col, row))
            elif "enemy" in obj_name or "inimigo" in obj_name or "enemy" in obj_type:
                if not self.is_subroom:
                    self.enemy_spawns.append((col, row))
            elif "save" in obj_name or "save" in obj_type:
                self.save_spot = (col, row)
            elif "exit" in obj_name or "saida" in obj_name or "saída" in obj_name or "exit" in obj_type:
                if not self.is_subroom:
                    self.exit_pos = (col, row)

        if (
            not self.is_subroom
            and self.exit_pos is None
            and soft_candidates
            and not self.is_boss
            and not self.stage_code.endswith("-6")
        ):
            self.exit_pos = random.choice(soft_candidates)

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

        if soft_candidates and not self.is_boss and not self.stage_code.endswith("-6"):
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

    def _load_exit_sprite(self) -> None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        exit_path = os.path.join(base_dir, "assets", "sprites", "exit.png")
        if not os.path.isfile(exit_path):
            return

        sheet = pygame.image.load(exit_path).convert_alpha()
        w, h = sheet.get_size()
        if w <= 0 or h <= 0:
            return

        frame_count = 2 if w >= h * 1.8 else 1
        frame_w = w // frame_count

        frames: list[pygame.Surface] = []
        for i in range(frame_count):
            sub = sheet.subsurface(pygame.Rect(i * frame_w, 0, frame_w, h)).copy()
            bbox = sub.get_bounding_rect()
            if bbox.width >= max(4, frame_w // 3) and bbox.height >= max(4, h // 3):
                frames.append(pygame.transform.scale(sub, (TILE_SIZE, TILE_SIZE)))

        if not frames:
            return

        if len(frames) >= 2:
            self.exit_frames = [frames[0], frames[1]]
        else:
            bright = frames[0]
            dimmed = bright.copy()
            dimmed.fill((130, 130, 130, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.exit_frames = [bright, dimmed]

    def _load_tileset(self) -> None:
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

        self.floor_tile = slice_tile(2, 1)
        self.hard_wall_tile = slice_tile(1, 0)
        self.pillar_tile = slice_tile(3, 2)
        self.soft_block_tile = slice_tile(0, 13)
        self.sudden_death_tile = slice_tile(0, 14)
        self.break_frames = [slice_tile(c, 13) for c in range(1, 8)]
        self.tileset_loaded = True

    def is_walkable(self, col: int, row: int) -> bool:
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return False
        return self.grid[row][col] == TILE_FLOOR

    def on_soft_block_displaced(self, col: int, row: int) -> None:
        self.tiled_soft_surfaces.pop((col, row), None)
        if self.cage_pos is not None and (col, row) == self.cage_pos:
            self.cage_broken = True
            self.rescue_saved = True
        if self.exit_pos is not None and (col, row) == self.exit_pos:
            self.exit_revealed = True

    def _sync_exit_reveal(self) -> None:
        if self.exit_revealed or self.exit_pos is None:
            return
        col, row = self.exit_pos
        if self.grid[row][col] != TILE_SOFT_BLOCK:
            self.exit_revealed = True

    def destroy_block(self, col: int, row: int) -> None:
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return
        if self.grid[row][col] == TILE_SOFT_BLOCK:
            self.grid[row][col] = TILE_FLOOR
            self.tiled_soft_surfaces.pop((col, row), None)
            self.breaking_blocks[(col, row)] = pygame.time.get_ticks()
            if self.cage_pos is not None and (col, row) == self.cage_pos:
                self.cage_broken = True
                self.rescue_saved = True
            if self.exit_pos is not None and (col, row) == self.exit_pos:
                self.exit_revealed = True

    def get_exit_rect(self) -> pygame.Rect | None:
        if not self.exit_revealed or self.exit_pos is None:
            return None
        col, row = self.exit_pos
        return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def update(self) -> None:
        self._sync_exit_reveal()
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

        if self.is_tiled and self.tiled_base_surface is not None:
            surface.blit(self.tiled_base_surface, (0, 0))

            if self.exit_revealed and self.exit_pos is not None:
                ec, er = self.exit_pos
                exit_rect = pygame.Rect(ec * TILE_SIZE, er * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                if self.exit_frames:
                    exit_idx = (now // EXIT_ANIM_INTERVAL_MS) % len(self.exit_frames)
                    surface.blit(self.exit_frames[exit_idx], exit_rect)
                else:
                    pygame.draw.rect(surface, EXIT_COLOR, exit_rect.inflate(-12, -12))

            for r in range(self.rows):
                for c in range(self.cols):
                    if self.grid[r][c] == TILE_SOFT_BLOCK:
                        rect = pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                        soft_surf = self.tiled_soft_surfaces.get((c, r))
                        if soft_surf is not None:
                            surface.blit(soft_surf, rect)
                        elif self.tileset_loaded and self.soft_block_tile:
                            surface.blit(self.soft_block_tile, rect)
                        else:
                            pygame.draw.rect(surface, SOFT_BLOCK_COLOR, rect)
        else:
            for r in range(self.rows):
                for c in range(self.cols):
                    rect = pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                    tile = self.grid[r][c]

                    if self.tileset_loaded and self.floor_tile:
                        surface.blit(self.floor_tile, rect)
                    else:
                        pygame.draw.rect(surface, FLOOR_COLOR, rect)

                    if self.exit_revealed and self.exit_pos is not None and (c, r) == self.exit_pos:
                        if self.exit_frames:
                            exit_idx = (now // EXIT_ANIM_INTERVAL_MS) % len(self.exit_frames)
                            surface.blit(self.exit_frames[exit_idx], rect)
                        else:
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