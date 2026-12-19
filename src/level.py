"""Gerenciamento da grade da arena, mapas Tiled (.tmj/.tmx), sub-salas e renderização."""

from dataclasses import dataclass, field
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
CRITTER_ANIM_INTERVAL_MS = 550
DOOR_ANIM_INTERVAL_MS = 110

DOOR_WIDTH_TILES = 2.25
DOOR_HEIGHT_TILES = 2.0

# Formato: (kind, col_expr_or_int, row_expr_or_int, offset_x_px, offset_y_px)
STAGE_PROP_SPECS: dict[str, list[tuple[str, int | str, int | str, int, int]]] = {
    "1-1": [
        ("squirrel_back", 3, "BOTTOM", 0, 2),
        ("fox_back", 5, "BOTTOM", 0, 2),
        ("squirrel_back", 8, "BOTTOM", 0, 2),
        ("fox_back", 10, "BOTTOM", 0, 2),
    ],
    "1-2": [
        ("squirrel_back", 3, "BOTTOM", 0, 2),
        ("fox_back", 5, "BOTTOM", 0, 2),
        ("squirrel_back", 8, "BOTTOM", 0, 2),
        ("fox_back", 10, "BOTTOM", 0, 2),
    ],
    "1-3": [
        ("door_item", 7, 1, 0, 0),
        ("squirrel_back", 2, "BOTTOM", 0, 2),
        ("fox_back", 4, "BOTTOM", 0, 2),
        ("squirrel_back", 8, "BOTTOM", 0, 2),
        ("fox_back", 10, "BOTTOM", 0, 2),
    ],
    "1-4": [
        ("door_save", 15, 1, 0, 0),
        ("squirrel_front", 21, 7, -8, -10),
        ("fox_front", 25, 7, 8, -10),
    ],
    "1-5": [],
    "1-6": [
        ("squirrel_back", 1, "BOTTOM", 0, 2),
        ("fox_back", 3, "BOTTOM", 0, 2),
        ("squirrel_back", 6, "BOTTOM", 0, 2),
        ("fox_back", 8, "BOTTOM", 0, 2),
        ("squirrel_back", 11, "BOTTOM", 0, 2),
        ("fox_back", 13, "BOTTOM", 0, 2),
    ],
    "w1": [
        ("squirrel_back", 3, "BOTTOM", 0, 2),
        ("fox_back", 5, "BOTTOM", 0, 2),
        ("squirrel_back", 8, "BOTTOM", 0, 2),
        ("fox_back", 10, "BOTTOM", 0, 2),
    ],
}


# Posição fixa (coluna, linha) onde o jogador reaparece ao sair da sub-sala, por tipo de porta.
# Contagem começa em 0 (igual ao Tiled). Deixe vazio para usar a busca automática.
# Exemplo: {"door_item": (7, 3), "door_save": (15, 3)}
SUBROOM_RETURN_CELLS: dict[str, tuple[int, int]] = {
    "door_item": (7, 3),   # fase 1-3
    "door_save": (15, 3),  # fase 1-4
}


@dataclass(frozen=True)
class SubroomConfig:
    room_id: str
    kind: str  # "door_item" | "door_save"
    unlock_rule: str  # "clear_enemies" | "clear_soft_blocks"
    grants_item_normal: bool
    grants_item_hardcore: bool
    has_checkpoint_hardcore: bool
    counts_for_good_ending: bool
    score_bonus_hardcore: int = 0


SUBROOM_CONFIGS: dict[str, SubroomConfig] = {
    "door_item": SubroomConfig(
        room_id="subroom1-3",
        kind="door_item",
        unlock_rule="clear_enemies",
        grants_item_normal=True,
        grants_item_hardcore=False,
        has_checkpoint_hardcore=True,
        counts_for_good_ending=False,
        score_bonus_hardcore=2500,
    ),
    "door_save": SubroomConfig(
        room_id="subroom1-4",
        kind="door_save",
        unlock_rule="clear_soft_blocks",
        grants_item_normal=False,
        grants_item_hardcore=False,
        has_checkpoint_hardcore=True,
        counts_for_good_ending=True,
        score_bonus_hardcore=3500,
    ),
}


@dataclass
class SubroomDoor:
    kind: str
    col: int
    row: int
    target_room: str
    unlock_rule: str
    rect: pygame.Rect
    prop: "AnimatedProp"
    state: str = "locked"  # "locked" | "melting" | "open"
    melt_started_ms: int | None = None
    melt_duration_ms: int = DOOR_ANIM_INTERVAL_MS * 5
    visited: bool = False
    extra: dict = field(default_factory=dict)

    def start_melt(self, now_ms: int) -> None:
        if self.state != "locked":
            return
        self.state = "melting"
        self.melt_started_ms = now_ms
        self.prop.trigger_door(now_ms, opening=True)

    def update(self, now_ms: int) -> None:
        if self.state == "melting" and self.melt_started_ms is not None:
            if now_ms - self.melt_started_ms >= self.melt_duration_ms:
                self.state = "open"
                self.prop.open_state = True
                self.prop.playing = False
                self.prop.visible = False

    def is_open(self) -> bool:
        return self.state == "open"

    def can_enter(self, player_rect: pygame.Rect, pressing_up: bool) -> bool:
        if self.state != "open" or not pressing_up:
            return False
        # Só entra se o jogador estiver bem NA FRENTE da porta (metade central da largura)
        # e encostado nela por baixo; passar na diagonal/perto não dispara a entrada.
        trigger_rect = pygame.Rect(
            self.rect.x + self.rect.width // 4,
            self.rect.bottom - 6,
            max(8, self.rect.width // 2),
            TILE_SIZE // 2 + 6,
        )
        return trigger_rect.collidepoint(player_rect.centerx, player_rect.top + 4) or (
            player_rect.colliderect(trigger_rect)
            and self.rect.left <= player_rect.centerx <= self.rect.right
        )


def _alternate_critter_kinds(kinds: list[str]) -> list[str]:
    """Garante alternância entre esquilo e raposa preservando o sufixo _front/_back."""
    if len(kinds) <= 1:
        return list(kinds)
    result = list(kinds)
    for i in range(1, len(result)):
        prev_suffix = "_front" if result[i - 1].endswith("_front") else "_back"
        curr_suffix = "_front" if result[i].endswith("_front") else "_back"
        if prev_suffix != curr_suffix:
            continue
        prev_species = "squirrel" if "squirrel" in result[i - 1] else "fox"
        curr_species = "squirrel" if "squirrel" in result[i] else "fox"
        if prev_species == curr_species:
            swap_idx = next(
                (
                    j
                    for j in range(i + 1, len(result))
                    if ("squirrel" in result[j]) != ("squirrel" in result[i])
                    and result[j].endswith(curr_suffix)
                ),
                None,
            )
            if swap_idx is not None:
                result[i], result[swap_idx] = result[swap_idx], result[i]
            else:
                alt_species = "fox" if prev_species == "squirrel" else "squirrel"
                result[i] = alt_species + curr_suffix
    return result


class AnimatedProp:
    """Sprite animado de mapa: loop contínuo (bichinhos) ou dispara uma vez (porta)."""

    def __init__(
        self,
        col: int,
        row: int,
        frames: list[pygame.Surface],
        interval_ms: int = CRITTER_ANIM_INTERVAL_MS,
        loop: bool = True,
        kind: str = "critter",
        phase_offset_ms: int = 0,
        offset_x: int = 0,
        offset_y: int = 0,
        center_x: bool = False,
    ) -> None:
        self.col = col
        self.row = row
        self.frames = frames
        self.interval_ms = max(1, interval_ms)
        self.loop = loop
        self.kind = kind
        self.phase_offset_ms = phase_offset_ms
        self.offset_x = offset_x
        self.offset_y = offset_y
        self.center_x = center_x
        self.playing = loop
        self.anim_start_ms: int | None = None
        self.open_state = False
        self.visible = True

    def trigger_door(self, now_ms: int, opening: bool = True) -> None:
        self.open_state = opening
        self.anim_start_ms = now_ms
        self.playing = True
        self.visible = True

    def get_frame(self, now_ms: int) -> pygame.Surface | None:
        if not self.visible or not self.frames:
            return None
        if self.loop:
            idx = ((now_ms + self.phase_offset_ms) // self.interval_ms) % len(self.frames)
            return self.frames[idx]

        if not self.playing or self.anim_start_ms is None:
            return None if self.open_state else self.frames[0]

        elapsed = max(0, now_ms - self.anim_start_ms)
        idx = elapsed // self.interval_ms
        if idx >= len(self.frames):
            self.playing = False
            return None if self.open_state else self.frames[0]
        return self.frames[idx if self.open_state else (len(self.frames) - 1 - idx)]

    def draw(self, surface: pygame.Surface, now_ms: int, tile_size: int = TILE_SIZE) -> None:
        frame = self.get_frame(now_ms)
        if frame is not None:
            base_x = self.col * tile_size
            if self.center_x:
                base_x = base_x + (tile_size // 2) - (frame.get_width() // 2)
            x = base_x + self.offset_x
            y = self.row * tile_size + self.offset_y
            surface.blit(frame, (x, y))


class Level:
    """Representa a arena ativa ou sub-sala, spawns, portas de sub-sala e saída."""

    def __init__(
        self,
        stage: StageDefinition | None = None,
        endless_level: int | None = None,
        tmj_override: str | Path | None = None,
        is_subroom: bool = False,
        difficulty: str = "normal",
    ) -> None:
        self.endless_level = endless_level
        self.is_subroom = is_subroom
        self.difficulty = difficulty.strip().lower()
        self.is_boss = False
        self.stage_code = ""
        self.stage_title = ""

        self.player_spawn: tuple[int, int] = (1, 1)
        self.enemy_spawns: list[tuple[int, int]] = []
        self.boss_spawns: list[tuple[int, int]] = []
        self.save_spot: tuple[int, int] | None = None
        self.exit_pos: tuple[int, int] | None = None
        self.exit_revealed: bool = False

        self.subroom_entries: list[tuple[int, int]] = []
        self.subroom_item_entry: tuple[int, int] | None = None
        self.subroom_save_entry: tuple[int, int] | None = None
        self.subroom_exit: tuple[int, int] | None = None
        self.cage_pos: tuple[int, int] | None = None
        self.cage_broken: bool = False
        self.rescue_saved: bool = False

        self.animated_props: list[AnimatedProp] = []
        self.door_props: dict[tuple[int, int], AnimatedProp] = {}
        self.subroom_doors: list[SubroomDoor] = []
        self._occupied_prop_cells: set[tuple[int, int]] = set()
        self._logged_missing_props: set[str] = set()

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

        self._parent_state: dict[str, object] | None = None
        self._return_pos: tuple[int, int] | None = None
        self._subroom_exit_armed: bool = False

        self._load_exit_sprite()

        if endless_level is not None:
            self._load_legacy_tileset()
            self._build_endless_level(endless_level)
        else:
            target_stage = stage if stage is not None else WORLD_1_STAGES[0]
            tmj_path = self._resolve_tmj_path(target_stage, tmj_override)
            if tmj_path is not None:
                self._load_tiled_stage(target_stage, tmj_path)
            elif target_stage.layout:
                self._load_legacy_tileset()
                self._load_fixed_stage(target_stage)
            else:
                self._load_legacy_tileset()
                self._build_fallback_grid(target_stage, cols=16, rows=13)

            self._load_stage_break_frames(self.stage_code)

    def is_hardcore_difficulty(self) -> bool:
        return self.difficulty in ("nightmare", "true_nightmare", "true-nightmare", "hard")

    def remaining_soft_blocks(self) -> int:
        return sum(
            1
            for r in range(self.rows)
            for c in range(self.cols)
            if self.grid[r][c] == TILE_SOFT_BLOCK
        )

    def get_subroom_reward_spec(self, door: SubroomDoor) -> dict[str, object]:
        cfg = SUBROOM_CONFIGS.get(door.kind)
        if cfg is None:
            return {
                "room_id": door.target_room,
                "grants_item": False,
                "checkpoint": True,
                "good_ending": False,
                "score_bonus": 0,
            }
        hardcore = self.is_hardcore_difficulty()
        return {
            "room_id": cfg.room_id,
            "grants_item": cfg.grants_item_hardcore if hardcore else cfg.grants_item_normal,
            "checkpoint": cfg.has_checkpoint_hardcore if hardcore else True,
            "good_ending": cfg.counts_for_good_ending,
            "score_bonus": cfg.score_bonus_hardcore if hardcore else 0,
        }

    def evaluate_door_conditions(self, enemies_alive: int, now_ms: int | None = None) -> list[SubroomDoor]:
        """Avalia gatilhos universais das portas e retorna as que acabaram de iniciar abertura."""
        tick = pygame.time.get_ticks() if now_ms is None else now_ms
        newly_melting: list[SubroomDoor] = []
        soft_left = self.remaining_soft_blocks()

        for door in self.subroom_doors:
            door.update(tick)
            if door.state != "locked":
                continue
            if door.unlock_rule == "clear_enemies" and enemies_alive <= 0:
                door.start_melt(tick)
                newly_melting.append(door)
            elif door.unlock_rule == "clear_soft_blocks" and soft_left == 0:
                door.start_melt(tick)
                newly_melting.append(door)

        return newly_melting

    def get_enterable_subroom_door(
        self,
        player_rect: pygame.Rect,
        pressing_up: bool,
    ) -> SubroomDoor | None:
        if not pressing_up or self.is_subroom:
            return None
        for door in self.subroom_doors:
            if door.can_enter(player_rect, pressing_up):
                return door
        return None

    def _sprites_dir(self) -> Path:
        return Path(__file__).resolve().parent.parent / "assets" / "sprites"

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
            alt_suffix = ".tmx" if p.suffix.lower() == ".tmj" else ".tmj"
            alt = p.with_suffix(alt_suffix)
            if alt.exists():
                return alt

        code = stage.code.strip().lower()
        for candidate in (
            base_dir / "assets" / "maps" / f"w{code}.tmj",
            base_dir / "assets" / "maps" / f"{code}.tmj",
            base_dir / "assets" / "maps" / f"w{code}.tmx",
            base_dir / "assets" / "maps" / f"{code}.tmx",
        ):
            if candidate.exists():
                return candidate
        return None

    def _load_strip_frames(
        self,
        path: Path,
        frame_count: int,
        target_size: tuple[int, int] | None = None,
    ) -> list[pygame.Surface]:
        if not path.is_file() or frame_count <= 0:
            return []
        sheet = pygame.image.load(str(path)).convert_alpha()
        w, h = sheet.get_size()
        if w <= 0 or h <= 0:
            return []

        size = target_size if target_size is not None else (TILE_SIZE, TILE_SIZE)
        vertical = h > w and (h // frame_count) > 0
        frames: list[pygame.Surface] = []
        if vertical:
            frame_h = h // frame_count
            for i in range(frame_count):
                sub = sheet.subsurface(pygame.Rect(0, i * frame_h, w, frame_h)).copy()
                frames.append(pygame.transform.scale(sub, size))
        else:
            frame_w = w // frame_count
            if frame_w <= 0:
                return []
            for i in range(frame_count):
                sub = sheet.subsurface(pygame.Rect(i * frame_w, 0, frame_w, h)).copy()
                frames.append(pygame.transform.scale(sub, size))

        print(f"[PROP] {path.name} ({w}x{h}) -> {len(frames)} frames @ {size}")
        return frames

    def _slice_break_sheet(self, path: Path, frame_size: int = SRC_TILE_SIZE) -> list[pygame.Surface]:
        sheet = pygame.image.load(str(path)).convert_alpha()
        w, h = sheet.get_size()
        if w <= 0 or h <= 0:
            return []

        if h <= frame_size * 1.5 and w >= frame_size * 2:
            cols = max(1, w // h)
            frames: list[pygame.Surface] = []
            for i in range(cols):
                sub = sheet.subsurface(pygame.Rect(i * h, 0, h, h)).copy()
                frames.append(pygame.transform.scale(sub, (TILE_SIZE, TILE_SIZE)))
            return frames

        cols = max(1, w // frame_size)
        rows = max(1, h // frame_size)
        frames = []
        for r in range(rows):
            for c in range(cols):
                sub = sheet.subsurface(
                    pygame.Rect(c * frame_size, r * frame_size, frame_size, frame_size)
                ).copy()
                if sub.get_bounding_rect().width > 0:
                    frames.append(pygame.transform.scale(sub, (TILE_SIZE, TILE_SIZE)))
        return frames

    def _load_stage_break_frames(self, stage_code: str) -> None:
        if not stage_code:
            return
        sprites_dir = self._sprites_dir()
        code = stage_code.strip().lower()
        world = code.split("-")[0] if "-" in code else ""

        candidates = [
            sprites_dir / f"break_{code}.png",
            sprites_dir / f"soft_break_{code}.png",
            sprites_dir / f"soft_break_w{world}.png" if world else None,
            sprites_dir / f"break_w{world}.png" if world else None,
        ]
        for candidate in candidates:
            if candidate and candidate.is_file():
                frames = self._slice_break_sheet(candidate)
                if frames:
                    self.break_frames = frames
                    return

    def _find_file_ci(self, world_dirs: list[Path], filename: str) -> Path | None:
        target_low = filename.lower()
        for folder in world_dirs:
            if not folder.is_dir():
                continue
            direct = folder / filename
            if direct.is_file():
                return direct
            for entry in folder.iterdir():
                if entry.is_file() and entry.name.lower() == target_low:
                    return entry
        return None

    def _load_prop_frames(self, world: str, prop_key: str) -> list[pygame.Surface]:
        sprites_dir = self._sprites_dir()
        assets_dir = Path(__file__).resolve().parent.parent / "assets"
        world_dirs = [
            sprites_dir / f"world{world}" / "sprite",
            sprites_dir / f"world{world}" / "sprites",
            sprites_dir / f"world{world}",
            assets_dir / f"world{world}" / "sprite",
            sprites_dir,
        ]

        if prop_key == "door":
            door_names = [
                "snowdoor.png",
                "snow_door.png",
                f"door_w{world}.png",
                "door_subroom.png",
                "subroom_door.png",
                "door.png",
                "porta.png",
            ]
            door_height = int(TILE_SIZE * DOOR_HEIGHT_TILES)
            door_width = int(TILE_SIZE * DOOR_WIDTH_TILES)
            for name in door_names:
                found = self._find_file_ci(world_dirs, name)
                if found is not None:
                    raw_sheet = pygame.image.load(str(found)).convert_alpha()
                    sw, sh = raw_sheet.get_size()
                    frame_w = max(1, sw // 5)
                    frame_h = max(1, sh)
                    # Mantém proporção real do frame sem esticar excessivamente na largura
                    ratio = frame_w / frame_h
                    scaled_h = door_height
                    scaled_w = max(TILE_SIZE, min(door_width, int(round(scaled_h * ratio))))
                    door_size = (scaled_w, scaled_h)
                    frames = self._load_strip_frames(found, frame_count=5, target_size=door_size)
                    if frames:
                        return frames
            key_log = f"door_w{world}"
            if key_log not in self._logged_missing_props:
                self._logged_missing_props.add(key_log)
                print(f"[AVISO] snowdoor.png não encontrado para w{world}.")
            return []

        name_map = {
            "squirrel_front": f"SquirrelFront-w{world}.png",
            "squirrel_back": f"SquirrelBack-w{world}.png",
            "fox_front": f"FoxFront-w{world}.png",
            "fox_back": f"FoxBack-w{world}.png",
        }
        filename = name_map.get(prop_key)
        if not filename:
            return []

        found = self._find_file_ci(world_dirs, filename)
        if found is not None:
            return self._load_strip_frames(
                found, frame_count=2, target_size=(TILE_SIZE, TILE_SIZE)
            )
        return []

    def trigger_door(self, col: int, row: int, opening: bool = True) -> None:
        now = pygame.time.get_ticks()
        for door in self.subroom_doors:
            if (door.col, door.row) == (col, row):
                if opening:
                    door.start_melt(now)
                else:
                    door.state = "locked"
                    door.prop.trigger_door(now, opening=False)
                return
        door_prop = self.door_props.get((col, row))
        if door_prop is not None:
            door_prop.trigger_door(now, opening=opening)

    def _resolve_coord(self, val: int | str, axis: str) -> int:
        if isinstance(val, int):
            return val
        token = val.upper()
        if axis == "col":
            if token == "MID_X":
                return max(1, self.cols // 2)
        else:
            if token == "TOP":
                return 0
            if token == "BOTTOM":
                return max(0, self.rows - 1)
        return 0

    def _register_subroom_door(self, kind: str, col: int, row: int, prop: AnimatedProp) -> None:
        cfg = SUBROOM_CONFIGS.get(kind)
        target_room = cfg.room_id if cfg else f"subroom_{kind}"
        unlock_rule = cfg.unlock_rule if cfg else "clear_enemies"
        first_frame = prop.frames[0] if prop.frames else None
        door_w = first_frame.get_width() if first_frame else int(TILE_SIZE * DOOR_WIDTH_TILES)
        door_h = first_frame.get_height() if first_frame else int(TILE_SIZE * DOOR_HEIGHT_TILES)
        center_x = col * TILE_SIZE + (TILE_SIZE // 2) + prop.offset_x
        top_y = row * TILE_SIZE + prop.offset_y
        rect = pygame.Rect(center_x - door_w // 2, top_y, door_w, door_h)

        door = SubroomDoor(
            kind=kind,
            col=col,
            row=row,
            target_room=target_room,
            unlock_rule=unlock_rule,
            rect=rect,
            prop=prop,
        )
        self.subroom_doors.append(door)
        self.door_props[(col, row)] = prop
        if kind == "door_item":
            self.subroom_item_entry = (col, row)
        elif kind == "door_save":
            self.subroom_save_entry = (col, row)
        if (col, row) not in self.subroom_entries:
            self.subroom_entries.append((col, row))

    def _add_prop_from_spec(
        self,
        kind: str,
        col: int,
        row: int,
        get_prop_frames,
        critter_idx: int,
        offset_x: int = 0,
        offset_y: int = 0,
    ) -> int:
        if not (0 <= col < self.cols and 0 <= row < self.rows):
            return critter_idx
        if (col, row) in self._occupied_prop_cells:
            return critter_idx

        if kind in ("squirrel_front", "squirrel_back", "fox_front", "fox_back"):
            frames = get_prop_frames(kind)
            if frames:
                self.animated_props.append(
                    AnimatedProp(
                        col=col,
                        row=row,
                        frames=frames,
                        interval_ms=CRITTER_ANIM_INTERVAL_MS,
                        loop=True,
                        kind=kind,
                        phase_offset_ms=critter_idx * 190,
                        offset_x=offset_x,
                        offset_y=offset_y,
                    )
                )
                self._occupied_prop_cells.add((col, row))
                return critter_idx + 1
            return critter_idx

        if kind in ("door_item", "door_save", "door"):
            door_frames = get_prop_frames("door")
            if door_frames:
                prop = AnimatedProp(
                    col=col,
                    row=row,
                    frames=door_frames,
                    interval_ms=DOOR_ANIM_INTERVAL_MS,
                    loop=False,
                    kind=kind,
                    offset_x=offset_x,
                    offset_y=offset_y,
                    center_x=True,
                )
                self.animated_props.append(prop)
                self._occupied_prop_cells.add((col, row))
                self._register_subroom_door(kind, col, row, prop)
        return critter_idx

    def _apply_fallback_props(self, stage: StageDefinition, world: str, get_prop_frames) -> None:
        if self.is_subroom:
            return
        specs = STAGE_PROP_SPECS.get(stage.code)
        if specs is None:
            specs = STAGE_PROP_SPECS.get(f"w{world}", [])
        if not specs:
            return

        resolved: list[tuple[str, int, int, int, int]] = [
            (
                kind,
                self._resolve_coord(raw_col, "col"),
                self._resolve_coord(raw_row, "row"),
                ox,
                oy,
            )
            for kind, raw_col, raw_row, ox, oy in specs
        ]

        rows_present = sorted({r for k, _, r, _, _ in resolved if "squirrel" in k or "fox" in k})
        for r in rows_present:
            idxs = [
                i
                for i, (k, _, row, _, _) in enumerate(resolved)
                if row == r and ("squirrel" in k or "fox" in k)
            ]
            alternated = _alternate_critter_kinds([resolved[i][0] for i in idxs])
            for pos_i, new_kind in zip(idxs, alternated):
                _, c, row, ox, oy = resolved[pos_i]
                resolved[pos_i] = (new_kind, c, row, ox, oy)

        critter_idx = sum(1 for p in self.animated_props if p.kind != "door")
        for kind, col, row, ox, oy in resolved:
            critter_idx = self._add_prop_from_spec(
                kind, col, row, get_prop_frames, critter_idx, offset_x=ox, offset_y=oy
            )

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
        self._last_layer_names = list(tile_layers.keys())
        self._last_objects = [
            (o.get("name", ""), o.get("type", ""), o.get("x"), o.get("y")) for o in loaded["objects"]
        ]
        tiles_by_gid: dict[int, pygame.Surface] = loaded["tiles_by_gid"]

        self.tiled_base_surface = pygame.Surface(
            (self.cols * TILE_SIZE, self.rows * TILE_SIZE), pygame.SRCALPHA
        )
        self.tiled_soft_surfaces = {}
        self.animated_props = []
        self.door_props = {}
        self.subroom_doors = []
        self._occupied_prop_cells = set()
        soft_candidates: list[tuple[int, int]] = []

        world = stage.code.split("-")[0] if "-" in stage.code else "1"
        prop_cache: dict[tuple[str, str], list[pygame.Surface]] = {}

        def get_prop_frames(key: str) -> list[pygame.Surface]:
            cache_key = (stage.code, key) if key == "door" else (world, key)
            if cache_key not in prop_cache:
                prop_cache[cache_key] = self._load_prop_frames(world, key)
            return prop_cache[cache_key]

        def is_soft_layer(name: str) -> bool:
            n = name.lower()
            return any(
                k in n
                for k in (
                    "soft", "break", "quebr", "bloco", "block",
                    "destru", "brick", "caixa", "crate", "obstac",
                )
            )

        def is_solid_layer(name: str) -> bool:
            n = name.lower()
            return any(k in n for k in ("solid", "wall", "parede", "borda", "hard", "pilar", "pillar"))

        def is_exit_layer(name: str) -> bool:
            n = name.lower()
            return any(k in n for k in ("exit", "saida", "saída", "return", "voltar", "portal"))

        for layer_name, raw_grid in tile_layers.items():
            soft = is_soft_layer(layer_name)
            solid = (not soft) and is_solid_layer(layer_name)
            exit_layer = (not soft) and (not solid) and is_exit_layer(layer_name)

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
                        if exit_layer:
                            if self.is_subroom and self.subroom_exit is None:
                                self.subroom_exit = (c, r)
                            elif not self.is_subroom and self.exit_pos is None:
                                self.exit_pos = (c, r)
                        if base_tile is not None:
                            self.tiled_base_surface.blit(
                                _apply_flip(base_tile, raw_gid),
                                (c * TILE_SIZE, r * TILE_SIZE),
                            )

        critter_idx = 0
        for obj in loaded["objects"]:
            obj_name = obj.get("name", "").lower()
            obj_type = obj.get("type", "").lower()
            label = f"{obj_name} {obj_type}"
            raw_x = float(obj.get("x", -1))
            raw_y = float(obj.get("y", -1))
            col = int(raw_x // TILE_SIZE)
            row = int(raw_y // TILE_SIZE)
            if not (0 <= col < self.cols and 0 <= row < self.rows):
                continue

            critter_key: str | None = None
            if "squirrel_front" in label or "esquilo_frente" in label:
                critter_key = "squirrel_front"
            elif "squirrel_back" in label or "esquilo_costas" in label or "esquilo_tras" in label:
                critter_key = "squirrel_back"
            elif "fox_front" in label or "raposa_frente" in label:
                critter_key = "fox_front"
            elif "fox_back" in label or "raposa_costas" in label or "raposa_tras" in label:
                critter_key = "fox_back"

            if critter_key is not None:
                critter_idx = self._add_prop_from_spec(
                    critter_key, col, row, get_prop_frames, critter_idx
                )
                continue

            if "subroom_exit" in obj_name or "exit_subroom" in obj_name:
                self.subroom_exit = (col, row)
            elif "subroom_item" in label or "door_item" in label:
                critter_idx = self._add_prop_from_spec("door_item", col, row, get_prop_frames, critter_idx)
            elif "subroom_save" in label or "door_save" in label:
                critter_idx = self._add_prop_from_spec("door_save", col, row, get_prop_frames, critter_idx)
            elif "subroom" in obj_name or "door" in label or "porta" in label:
                critter_idx = self._add_prop_from_spec("door", col, row, get_prop_frames, critter_idx)
            elif "cage" in obj_name or "jaula" in obj_name or "cage" in obj_type:
                self.cage_pos = (col, row)
                self.grid[row][col] = TILE_SOFT_BLOCK
            elif "player" in obj_name or obj_name == "p":
                self.player_spawn = (col, row)
            elif "boss" in obj_name or obj_name == "x":
                if not self.is_subroom:
                    self.boss_spawns.append((col, row))
            elif "enemy" in obj_name or "inimigo" in obj_name:
                if not self.is_subroom:
                    self.enemy_spawns.append((col, row))
            elif "save" in obj_name:
                self.save_spot = (col, row)
            elif any(k in label for k in ("exit", "saida", "saída", "return", "voltar", "portal")):
                if self.is_subroom:
                    self.subroom_exit = (col, row)
                else:
                    self.exit_pos = (col, row)

        self._apply_fallback_props(stage, world, get_prop_frames)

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

    def _load_legacy_tileset(self) -> None:
        """Fallback apenas para modos não-Tiled (endless / layouts fixos)."""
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
        # Dentro da sub-sala a saída da fase pai não vale (evita "vencer" a fase de dentro dela)
        if self.is_subroom:
            return None
        if not self.exit_revealed or self.exit_pos is None:
            return None
        col, row = self.exit_pos
        return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def get_ally_pos(self) -> tuple[int, int] | None:
        if not self.is_subroom:
            return None
        return self.cage_pos or (6, 5)

    def get_subroom_exit_rect(self) -> pygame.Rect | None:
        if not self.is_subroom:
            return None
        if self.subroom_exit is not None:
            col, row = self.subroom_exit
            return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        for r in range(self.rows):
            for c in range(self.cols):
                val = self.grid[r][c]
                if val not in (TILE_FLOOR, TILE_HARD_WALL, TILE_SOFT_BLOCK):
                    self.subroom_exit = (c, r)
                    return pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        # Fallback final para sub-salas sem objeto/tile de saída marcado no Tiled:
        # borda inferior centralizada para nunca prender o jogador na sala.
        fallback_col = max(1, min(self.cols - 2, self.cols // 2))
        fallback_row = max(1, self.rows - 2)
        self.subroom_exit = (fallback_col, fallback_row)
        return pygame.Rect(
            fallback_col * TILE_SIZE, fallback_row * TILE_SIZE, TILE_SIZE, TILE_SIZE
        )

    def should_exit_subroom(self, player_rect: pygame.Rect) -> bool:
        """Só permite sair depois que o jogador saiu de cima da saída ao menos uma vez."""
        if not self.is_subroom:
            return False
        exit_rect = self.get_subroom_exit_rect()
        if exit_rect is None:
            return False
        touching = exit_rect.colliderect(player_rect.inflate(14, 14))
        if not touching:
            self._subroom_exit_armed = True
            return False
        return self._subroom_exit_armed

    def _resolve_subroom_tmj(self, room_id: str) -> Path | None:
        base_dir = Path(__file__).resolve().parent.parent
        for candidate in (
            base_dir / "assets" / "maps" / f"{room_id}.tmj",
            base_dir / "assets" / "maps" / f"{room_id}.tmx",
        ):
            if candidate.exists():
                return candidate
        return None

    def _snapshot_state(self) -> dict[str, object]:
        return {
            "is_subroom": self.is_subroom,
            "is_boss": self.is_boss,
            "stage_code": self.stage_code,
            "stage_title": self.stage_title,
            "player_spawn": self.player_spawn,
            "enemy_spawns": list(self.enemy_spawns),
            "boss_spawns": list(self.boss_spawns),
            "save_spot": self.save_spot,
            "exit_pos": self.exit_pos,
            "exit_revealed": self.exit_revealed,
            "subroom_entries": list(self.subroom_entries),
            "subroom_item_entry": self.subroom_item_entry,
            "subroom_save_entry": self.subroom_save_entry,
            "subroom_exit": self.subroom_exit,
            "cage_pos": self.cage_pos,
            "cage_broken": self.cage_broken,
            "rescue_saved": self.rescue_saved,
            "animated_props": list(self.animated_props),
            "door_props": dict(self.door_props),
            "subroom_doors": list(self.subroom_doors),
            "grid": [list(r) for r in self.grid],
            "cols": self.cols,
            "rows": self.rows,
            "breaking_blocks": dict(self.breaking_blocks),
            "is_tiled": self.is_tiled,
            "tiled_base_surface": self.tiled_base_surface,
            "tiled_soft_surfaces": dict(self.tiled_soft_surfaces),
        }

    def _find_return_cell(self, door: SubroomDoor) -> tuple[int, int]:
        """Acha a célula livre mais próxima ABAIXO da porta para o jogador reaparecer.

        Prefere uma célula de piso em área aberta (piso também nos lados e embaixo), para não
        reaparecer dentro da alcova da porta (onde ficava preso). Funciona sobre a grade da fase pai.
        """

        def is_floor(c: int, r: int) -> bool:
            return 0 <= r < self.rows and 0 <= c < self.cols and self.grid[r][c] == TILE_FLOOR

        manual = SUBROOM_RETURN_CELLS.get(door.kind)
        if manual is not None:
            if is_floor(*manual):
                return manual
            print(f"[AVISO] SUBROOM_RETURN_CELLS[{door.kind}]={manual} não é piso livre; usando busca automática.")

        offsets = (0, -1, 1, -2, 2)

        # 1ª tentativa: piso em área aberta
        for r in range(door.row + 1, self.rows - 1):
            for dc in offsets:
                c = door.col + dc
                if (
                    is_floor(c, r)
                    and is_floor(c - 1, r)
                    and is_floor(c + 1, r)
                    and is_floor(c, r + 1)
                ):
                    return c, r

        # 2ª tentativa: qualquer piso abaixo da porta
        for r in range(door.row + 1, self.rows - 1):
            for dc in offsets:
                c = door.col + dc
                if is_floor(c, r):
                    return c, r

        # Último recurso: spawn do jogador na fase pai
        return self.player_spawn

    def enter_subroom(self, room_id: str, player, door: SubroomDoor) -> bool:
        if self.is_subroom:
            return False
        tmj_path = self._resolve_subroom_tmj(room_id)
        if tmj_path is None:
            print(f"[AVISO] Mapa da sub-sala não encontrado: {room_id}.tmj/.tmx")
            return False

        self._parent_state = self._snapshot_state()
        ret_col, ret_row = self._find_return_cell(door)
        print(f"[SUBROOM] porta {door.kind} em ({door.col}, {door.row}) -> retorno em ({ret_col}, {ret_row})")
        self._return_pos = (ret_col * TILE_SIZE, ret_row * TILE_SIZE)
        self.is_subroom = True
        self.subroom_exit = None
        self.exit_pos = None
        self.exit_revealed = False
        self._subroom_exit_armed = False
        self.cage_pos = None
        self.cage_broken = False
        self.rescue_saved = False

        sub_stage = StageDefinition(
            code=room_id,
            name=room_id,
            tmj_path=str(tmj_path),
        )
        try:
            self._load_tiled_stage(sub_stage, tmj_path)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERRO] Falha ao carregar sub-sala {room_id}: {exc}")
            parent = self._parent_state
            if parent is not None:
                for key, value in parent.items():
                    setattr(self, key, value)
            self._parent_state = None
            return False

        if room_id == "subroom1-4":
            self.player_spawn = (6, 7)
            if self.cage_pos is None:
                self.cage_pos = (6, 5)
            ac, ar = self.cage_pos
            if 0 <= ar < self.rows and 0 <= ac < self.cols:
                self.grid[ar][ac] = TILE_FLOOR

        # Garante que o spawn do jogador e a saída da sub-sala sejam piso livre (evita softlock)
        spawn_col, spawn_row = self.player_spawn
        if 0 <= spawn_row < self.rows and 0 <= spawn_col < self.cols:
            self.grid[spawn_row][spawn_col] = TILE_FLOOR

        exit_rect = self.get_subroom_exit_rect()
        if exit_rect is not None:
            ec, er = exit_rect.x // TILE_SIZE, exit_rect.y // TILE_SIZE
            if 0 <= er < self.rows and 0 <= ec < self.cols:
                self.grid[er][ec] = TILE_FLOOR

        print(
            f"[SUBROOM] {room_id}: mapa {self.cols}x{self.rows}, spawn={self.player_spawn}, "
            f"saida={self.subroom_exit}"
        )
        print(f"[SUBROOM] camadas de tiles: {getattr(self, '_last_layer_names', [])}")
        print(f"[SUBROOM] objetos (nome, tipo, x, y): {getattr(self, '_last_objects', [])}")
        print(f"[SUBROOM] retângulo de saída: {self.get_subroom_exit_rect()}")
        player.rect.topleft = (spawn_col * TILE_SIZE, spawn_row * TILE_SIZE)
        player.x = float(player.rect.x)
        player.y = float(player.rect.y)
        return True

    def exit_subroom(self, player) -> bool:
        parent = getattr(self, "_parent_state", None)
        if not self.is_subroom or parent is None:
            return False

        for key, value in parent.items():
            setattr(self, key, value)

        ret_x, ret_y = getattr(
            self,
            "_return_pos",
            (self.player_spawn[0] * TILE_SIZE, self.player_spawn[1] * TILE_SIZE),
        )
        player.rect.topleft = (ret_x, ret_y)
        player.x = float(player.rect.x)
        player.y = float(player.rect.y)
        self._parent_state = None
        self._subroom_exit_armed = False
        return True

    def update(self, enemies_alive: int | None = None) -> None:
        self._sync_exit_reveal()
        now = pygame.time.get_ticks()
        expired = [
            pos
            for pos, start_ms in self.breaking_blocks.items()
            if now - start_ms >= BREAK_ANIM_DURATION
        ]
        for pos in expired:
            del self.breaking_blocks[pos]

        if enemies_alive is not None:
            self.evaluate_door_conditions(enemies_alive, now)
        else:
            for door in self.subroom_doors:
                door.update(now)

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

            for prop in self.animated_props:
                prop.draw(surface, now, TILE_SIZE)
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

            for prop in self.animated_props:
                prop.draw(surface, now, TILE_SIZE)

        if self.tileset_loaded and self.break_frames:
            frame_count = len(self.break_frames)
            for (c, r), start_ms in self.breaking_blocks.items():
                elapsed = now - start_ms
                idx = min(int((elapsed / BREAK_ANIM_DURATION) * frame_count), frame_count - 1)
                rect = pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                surface.blit(self.break_frames[idx], rect)