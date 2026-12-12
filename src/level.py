"""Stage layout, procedural grid generation, and sprite rendering for Kurobon's Revenge.

Handles tile-map generation, soft-block destruction, animated block-breaking
debris using 'beta_stage1.png' (exact 16x16 coordinate mapping), hidden exit
portal discovery, and stage ID progression.
"""

import os
import random
import pygame

from src.settings import (
    COLS,
    ROWS,
    TILE_FLOOR,
    TILE_SIZE,
)

TILE_WALL = 1
TILE_BLOCK = 2
TILE_EXIT = 3

SRC_TILE_SIZE = 16
BLOCK_BREAK_STEP_RATE = 0.25

FALLBACK_WALL_COLOR = (90, 95, 110)
FALLBACK_FLOOR_COLOR = (34, 115, 46)
FALLBACK_BLOCK_COLOR = (180, 110, 60)
FALLBACK_EXIT_COLOR = (40, 150, 255)


class Level:
    """Grid-based arena managing walls, destructible blocks, break effects, and exit."""

    def __init__(self, stage_id: str = "1-1") -> None:
        """Initialize stage identifier, tile sprites, and generate starting layout."""
        self.stage_id: str = stage_id
        self.grid: list[list[int]] = []
        self.exit_pos: tuple[int, int] | None = None
        self.exit_revealed: bool = False
        self.breaking_blocks: list[dict] = []
        self._portal_pulse: float = 0.0

        self.sprites = self._load_sprites()
        self.generate_stage()

    def _load_sprites(self) -> dict | None:
        """Slice textured floor, wall, pillar, soft-block, and burn sprites from beta_stage1.png."""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = os.path.join(base_dir, "assets", "sprites", "beta_stage1.png")
        if not os.path.exists(sprite_path):
            return None

        sheet = pygame.image.load(sprite_path).convert_alpha()
        w, h = sheet.get_width(), sheet.get_height()

        start_x = 0
        for x in range(min(32, w)):
            pixel = sheet.get_at((x, 4))
            if pixel.a > 0 and pixel.r > 80:
                start_x = x
                break

        def get_tile(col: int, row: int, origin_x: int = start_x) -> pygame.Surface:
            rect = pygame.Rect(
                origin_x + (col * SRC_TILE_SIZE),
                row * SRC_TILE_SIZE,
                SRC_TILE_SIZE,
                SRC_TILE_SIZE,
            )
            if rect.right > w or rect.bottom > h:
                return pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
            tile = sheet.subsurface(rect).copy()
            return pygame.transform.scale(tile, (TILE_SIZE, TILE_SIZE))

        soft_block_row = 11
        break_frames = [get_tile(col, soft_block_row, origin_x=0) for col in range(1, 7)]

        return {
            "wall": get_tile(1, 0),
            "pillar": get_tile(2, 2),
            "floor": get_tile(3, 2),
            "block": get_tile(0, soft_block_row, origin_x=0),
            "break": break_frames,
        }

    def generate_stage(self) -> None:
        """Build the 13x11 arena with border walls, checkerboard pillars, and soft blocks."""
        self.grid = []
        self.exit_revealed = False
        self.breaking_blocks = []
        soft_blocks: list[tuple[int, int]] = []

        for row in range(ROWS):
            current_row: list[int] = []
            for col in range(COLS):
                if row == 0 or row == ROWS - 1 or col == 0 or col == COLS - 1:
                    current_row.append(TILE_WALL)
                elif row % 2 == 0 and col % 2 == 0:
                    current_row.append(TILE_WALL)
                else:
                    if (row, col) in ((1, 1), (1, 2), (2, 1)):
                        current_row.append(TILE_FLOOR)
                    elif random.random() < 0.65:
                        current_row.append(TILE_BLOCK)
                        soft_blocks.append((col, row))
                    else:
                        current_row.append(TILE_FLOOR)
            self.grid.append(current_row)

        if soft_blocks:
            self.exit_pos = random.choice(soft_blocks)
        else:
            self.exit_pos = (COLS - 2, ROWS - 2)
            self.grid[ROWS - 2][COLS - 2] = TILE_BLOCK

    def destroy_block(self, col: int, row: int) -> bool:
        """Destroy a soft block, queue its break animation, and reveal the exit if hidden there."""
        if not (0 <= row < ROWS and 0 <= col < COLS):
            return False
        if self.grid[row][col] != TILE_BLOCK:
            return False

        self.breaking_blocks.append({"col": col, "row": row, "timer": 0.0, "index": 0})

        if self.exit_pos == (col, row):
            self.grid[row][col] = TILE_EXIT
            self.exit_revealed = True
        else:
            self.grid[row][col] = TILE_FLOOR

        return True

    def update(self) -> None:
        """Advance active soft-block burning/crumbling animations and exit pulse."""
        self._portal_pulse = (self._portal_pulse + 0.12) % 6.28
        max_frames = len(self.sprites["break"]) if self.sprites else 6
        active: list[dict] = []
        for entry in self.breaking_blocks:
            entry["timer"] += BLOCK_BREAK_STEP_RATE
            if entry["timer"] >= 1.0:
                entry["timer"] = 0.0
                entry["index"] += 1
            if entry["index"] < max_frames:
                active.append(entry)
        self.breaking_blocks = active

    def get_exit_rect(self) -> pygame.Rect | None:
        """Return the active exit portal hitbox if revealed, otherwise None."""
        if not self.exit_revealed or not self.exit_pos:
            return None
        col, row = self.exit_pos
        return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def next_stage(self) -> None:
        """Increment stage sub-number (e.g., '1-1' -> '1-2') and generate a fresh layout."""
        world, stage = self.stage_id.split("-")
        self.stage_id = f"{world}-{int(stage) + 1}"
        self.generate_stage()

    def reset(self) -> None:
        """Reset progression back to stage '1-1' and regenerate the arena."""
        self.stage_id = "1-1"
        self.generate_stage()

    def _draw_exit_portal(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        """Render the glowing blue/cyan dimensional exit gate over the floor tile."""
        margin = 5
        portal_rect = rect.inflate(-margin * 2, -margin * 2)
        pygame.draw.rect(surface, (20, 60, 130), portal_rect, border_radius=6)
        pygame.draw.rect(surface, FALLBACK_EXIT_COLOR, portal_rect.inflate(-4, -4), border_radius=5)
        pygame.draw.rect(surface, (210, 245, 255), portal_rect, 3, border_radius=6)
        inner_rect = portal_rect.inflate(-14, -14)
        pygame.draw.rect(surface, (140, 225, 255), inner_rect, border_radius=4)

    def draw(self, surface: pygame.Surface) -> None:
        """Render all arena tiles, revealed exit portal, and breaking block effects."""
        for row_index, row in enumerate(self.grid):
            for col_index, tile in enumerate(row):
                rect = pygame.Rect(
                    col_index * TILE_SIZE,
                    row_index * TILE_SIZE,
                    TILE_SIZE,
                    TILE_SIZE,
                )

                if self.sprites:
                    if tile == TILE_WALL:
                        is_inner = (
                            0 < row_index < ROWS - 1 and 0 < col_index < COLS - 1
                        )
                        sprite = (
                            self.sprites["pillar"]
                            if is_inner
                            else self.sprites["wall"]
                        )
                        surface.blit(sprite, rect)
                    elif tile == TILE_BLOCK:
                        surface.blit(self.sprites["block"], rect)
                    elif tile == TILE_EXIT:
                        surface.blit(self.sprites["floor"], rect)
                        self._draw_exit_portal(surface, rect)
                    else:
                        surface.blit(self.sprites["floor"], rect)
                else:
                    if tile == TILE_WALL:
                        pygame.draw.rect(surface, FALLBACK_WALL_COLOR, rect)
                    elif tile == TILE_BLOCK:
                        pygame.draw.rect(surface, FALLBACK_BLOCK_COLOR, rect)
                        pygame.draw.rect(surface, (140, 82, 42), rect, 2)
                    elif tile == TILE_EXIT:
                        pygame.draw.rect(surface, FALLBACK_FLOOR_COLOR, rect)
                        self._draw_exit_portal(surface, rect)
                    else:
                        pygame.draw.rect(surface, FALLBACK_FLOOR_COLOR, rect)

        # Guarantee exit portal draws cleanly even if grid tile was overwritten
        if self.exit_revealed and self.exit_pos:
            ex_col, ex_row = self.exit_pos
            ex_rect = pygame.Rect(
                ex_col * TILE_SIZE, ex_row * TILE_SIZE, TILE_SIZE, TILE_SIZE
            )
            self._draw_exit_portal(surface, ex_rect)

        if self.sprites:
            for entry in self.breaking_blocks:
                rect = pygame.Rect(
                    entry["col"] * TILE_SIZE,
                    entry["row"] * TILE_SIZE,
                    TILE_SIZE,
                    TILE_SIZE,
                )
                frame = self.sprites["break"][entry["index"]]
                surface.blit(frame, rect)