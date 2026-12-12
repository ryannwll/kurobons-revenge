"""Enemy entity and grid-navigation AI for Kurobon's Revenge.

Handles cardinal patrol movement, anti-backtracking path selection at intersections,
wall and bomb collision resolution, and explosion damage checks.
"""

import random
import pygame

from src.settings import ENEMY_COLOR, ENEMY_SPEED, TILE_SIZE

# Solid tile codes that block enemy traversal
SOLID_TILES = (1, 2)
ENEMY_MARGIN = 4
INTERSECTION_TURN_CHANCE = 0.03


class Enemy:
    """Autonomous enemy entity that patrols walkable grid corridors."""

    DIRECTIONS: list[tuple[int, int]] = [(0, -1), (0, 1), (-1, 0), (1, 0)]

    def __init__(
        self,
        col: int,
        row: int,
        speed: float = ENEMY_SPEED,
        color: tuple[int, int, int] = ENEMY_COLOR,
    ) -> None:
        """Initialize an enemy centered inside the target grid cell.

        Args:
            col: Starting grid column index.
            row: Starting grid row index.
            speed: Movement velocity in pixels per frame.
            color: RGB color tuple used for placeholder primitive rendering.
        """
        size = TILE_SIZE - (ENEMY_MARGIN * 2)
        x = (col * TILE_SIZE) + ENEMY_MARGIN
        y = (row * TILE_SIZE) + ENEMY_MARGIN

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, size, size)

        self.speed = speed
        self.color = color
        self.alive = True
        self.dir_x, self.dir_y = random.choice(self.DIRECTIONS)

    def _is_tile_free(
        self, col: int, row: int, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Check whether a grid cell is within bounds and free of walls or active bombs."""
        rows = len(level_grid)
        cols = len(level_grid[0])
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if level_grid[row][col] in SOLID_TILES:
            return False
        for bomb in bombs:
            if not bomb.exploding and bomb.col == col and bomb.row == row:
                return False
        return True

    def _choose_new_direction(self, level_grid: list[list[int]], bombs: list) -> None:
        """Pick a new valid cardinal direction, avoiding immediate 180-degree reversals."""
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

        # Prefer continuing forward or turning 90 degrees over reversing into a dead-end path
        opposite = (-self.dir_x, -self.dir_y)
        non_reverse = [d for d in valid_dirs if d != opposite]
        choices = non_reverse if non_reverse else valid_dirs

        self.dir_x, self.dir_y = random.choice(choices)

    def _check_collision(self, level_grid: list[list[int]], bombs: list) -> bool:
        """Return True if the enemy's hitbox overlaps any solid wall or unexploded bomb."""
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
            if not bomb.exploding and self.rect.colliderect(bomb.tile_rect):
                return True

        return False

    def _move_axis(
        self, axis: str, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Advance position along a single axis and revert + re-route on collision.

        Returns:
            True if a collision occurred along the axis, False otherwise.
        """
        if axis == "x":
            delta = self.dir_x * self.speed
            self.x += delta
            self.rect.x = round(self.x)
            if self._check_collision(level_grid, bombs):
                self.x -= delta
                self.rect.x = round(self.x)
                self._choose_new_direction(level_grid, bombs)
                return True
        else:
            delta = self.dir_y * self.speed
            self.y += delta
            self.rect.y = round(self.y)
            if self._check_collision(level_grid, bombs):
                self.y -= delta
                self.rect.y = round(self.y)
                self._choose_new_direction(level_grid, bombs)
                return True
        return False

    def update(self, level_grid: list[list[int]], bombs: list) -> None:
        """Update enemy AI navigation, intersection turns, and axis-separated movement."""
        if not self.alive:
            return

        if self.dir_x == 0 and self.dir_y == 0:
            self._choose_new_direction(level_grid, bombs)
            return

        # Occasionally pick a new direction when centered on a grid tile
        aligned_x = abs((self.x - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        aligned_y = abs((self.y - ENEMY_MARGIN) % TILE_SIZE) < self.speed
        if aligned_x and aligned_y and random.random() < INTERSECTION_TURN_CHANCE:
            self._choose_new_direction(level_grid, bombs)

        if self._move_axis("x", level_grid, bombs):
            return
        self._move_axis("y", level_grid, bombs)

    def check_explosion_collision(self, bombs: list) -> None:
        """Mark enemy as defeated if its hitbox intersects any active explosion tile."""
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
                        self.alive = False
                        return

    def draw(self, surface: pygame.Surface) -> None:
        """Render the enemy sprite/shape onto the target game surface."""
        if self.alive:
            pygame.draw.rect(surface, self.color, self.rect, border_radius=12)