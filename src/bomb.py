"""Bomb entity and cross-shaped explosion propagation for Kurobon's Revenge.

Manages fuse timers, cardinal explosion raycasting, destructible wall clearing,
power-up spawning/destruction, and recursive chain detonations.
"""

import random
import pygame

from src.powerup import PowerUp
from src.settings import (
    BOMB_COLOR,
    BOMB_FUSE_TIME,
    EXPLOSION_COLOR,
    EXPLOSION_DURATION,
    POWERUP_DROP_CHANCE,
    TILE_SIZE,
)

# Grid tile codes matching level layout definitions
TILE_FLOOR = 0
TILE_HARD_WALL = 1
TILE_SOFT_BLOCK = 2

# Cardinal propagation vectors: Up, Down, Left, Right
CARDINAL_DIRECTIONS = [(0, -1), (0, 1), (-1, 0), (1, 0)]


class Bomb:
    """Represents a placed bomb with fuse countdown and chain-reaction explosion."""

    def __init__(self, col: int, row: int, fire_range: int = 1) -> None:
        """Initialize a bomb on the specified grid cell.

        Args:
            col: Grid column index where the bomb is planted.
            row: Grid row index where the bomb is planted.
            fire_range: Blast radius in tiles along each cardinal direction.
        """
        self.col = col
        self.row = row
        self.fire_range = fire_range

        margin = 8
        size = TILE_SIZE - (margin * 2)
        x = (col * TILE_SIZE) + margin
        y = (row * TILE_SIZE) + margin

        self.rect = pygame.Rect(x, y, size, size)
        self.tile_rect = pygame.Rect(
            col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE
        )
        self.spawn_time = pygame.time.get_ticks()

        self.solid = False
        self.exploding = False
        self.explosion_start = 0
        self.finished = False
        self.explosion_tiles: list[tuple[int, int]] = []

    def detonate(self, level, bombs: list["Bomb"], powerups: list[PowerUp]) -> None:
        """Trigger immediate explosion and propagate blast rays in four directions.

        Destroys the first soft block hit per ray (potentially spawning a power-up),
        destroys exposed power-ups on floor tiles, and triggers chain detonations
        when hitting unexploded bombs.

        Args:
            level: Current Level instance containing the tile grid and exit position.
            bombs: Active list of Bomb instances in the stage.
            powerups: Active list of PowerUp instances on the stage.
        """
        self.exploding = True
        self.explosion_start = pygame.time.get_ticks()
        self.explosion_tiles = [(self.col, self.row)]

        rows = len(level.grid)
        cols = len(level.grid[0])

        for d_col, d_row in CARDINAL_DIRECTIONS:
            for step in range(1, self.fire_range + 1):
                target_col = self.col + (d_col * step)
                target_row = self.row + (d_row * step)

                if not (0 <= target_row < rows and 0 <= target_col < cols):
                    break

                tile = level.grid[target_row][target_col]

                if tile == TILE_HARD_WALL:
                    break

                if tile == TILE_SOFT_BLOCK:
                    self.explosion_tiles.append((target_col, target_row))
                    level.destroy_block(target_col, target_row)

                    is_exit = (target_col, target_row) == level.exit_pos
                    if not is_exit and random.random() < POWERUP_DROP_CHANCE:
                        powerups.append(PowerUp(target_col, target_row))
                    break

                self.explosion_tiles.append((target_col, target_row))

                # Destroy existing power-ups caught in the blast wave
                for item in powerups[:]:
                    if item.col == target_col and item.row == target_row:
                        powerups.remove(item)

                # Trigger chain reaction on adjacent unexploded bombs
                if self._trigger_chain_detonation(
                    target_col, target_row, level, bombs, powerups
                ):
                    break

    def _trigger_chain_detonation(
        self,
        target_col: int,
        target_row: int,
        level,
        bombs: list["Bomb"],
        powerups: list[PowerUp],
    ) -> bool:
        """Detonate another unexploded bomb located at the target grid cell.

        Returns:
            True if a bomb was detonated at the target cell, False otherwise.
        """
        for other in bombs:
            if other is not self and not other.exploding:
                if other.col == target_col and other.row == target_row:
                    other.detonate(level, bombs, powerups)
                    return True
        return False

    def update(self, level, bombs: list["Bomb"], powerups: list[PowerUp]) -> None:
        """Advance fuse countdown or track active explosion duration."""
        current_time = pygame.time.get_ticks()
        if not self.exploding:
            if current_time - self.spawn_time >= BOMB_FUSE_TIME:
                self.detonate(level, bombs, powerups)
        elif current_time - self.explosion_start >= EXPLOSION_DURATION:
            self.finished = True

    def draw(self, surface: pygame.Surface) -> None:
        """Render either the bomb sprite/shape or its active explosion tiles."""
        if not self.exploding:
            pygame.draw.ellipse(surface, BOMB_COLOR, self.rect)
        else:
            for col, row in self.explosion_tiles:
                fire_rect = pygame.Rect(
                    col * TILE_SIZE,
                    row * TILE_SIZE,
                    TILE_SIZE,
                    TILE_SIZE,
                )
                pygame.draw.rect(surface, EXPLOSION_COLOR, fire_rect)