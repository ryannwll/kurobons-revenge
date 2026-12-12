"""Bomb placement, kicking physics, chain detonation, and multi-stage fire rendering."""

import pygame

from src.difficulty import GameRules
from src.settings import TILE_SIZE

BOMB_FUSE_MS = 2600
EXPLOSION_DURATION_MS = 480
KICK_SPEED_PX = 6

DIRS = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _build_bomb_frames() -> list[pygame.Surface]:
    """Generate 3 crisp TurboGrafx-16 style animated bomb frames."""
    frames: list[pygame.Surface] = []
    radii = [int(TILE_SIZE * 0.36), int(TILE_SIZE * 0.40), int(TILE_SIZE * 0.34)]
    spark_colors = [(255, 220, 60), (255, 90, 30), (255, 255, 255)]
    cx, cy = TILE_SIZE // 2, TILE_SIZE // 2 + 2

    for i, radius in enumerate(radii):
        surf = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)

        shadow_rect = pygame.Rect(0, 0, radius * 2, radius // 2 + 4)
        shadow_rect.center = (cx, TILE_SIZE - 5)
        pygame.draw.ellipse(surf, (15, 45, 20, 150), shadow_rect)

        pygame.draw.circle(surf, (10, 10, 18), (cx, cy), radius + 2)
        pygame.draw.circle(surf, (22, 34, 78), (cx, cy), radius)
        pygame.draw.circle(surf, (44, 68, 138), (cx - 2, cy - 2), radius - 3)
        pygame.draw.circle(
            surf,
            (235, 245, 255),
            (cx - radius // 3, cy - radius // 3),
            max(3, radius // 4),
        )

        cap_rect = pygame.Rect(cx - 4, cy - radius - 3, 8, 5)
        pygame.draw.rect(surf, (180, 185, 200), cap_rect)
        pygame.draw.line(surf, (230, 190, 120), (cx, cy - radius - 3), (cx + 5, cy - radius - 8), 2)
        pygame.draw.circle(surf, spark_colors[i], (cx + 6, cy - radius - 9), 4 if i == 1 else 3)

        frames.append(surf)
    return frames


def _build_remote_bomb_frames() -> list[pygame.Surface]:
    """Generate 3 pink/red remote-bomb frames so remote bombs stand out visually."""
    frames: list[pygame.Surface] = []
    radii = [int(TILE_SIZE * 0.36), int(TILE_SIZE * 0.40), int(TILE_SIZE * 0.34)]
    cx, cy = TILE_SIZE // 2, TILE_SIZE // 2 + 2

    for i, radius in enumerate(radii):
        surf = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        pygame.draw.circle(surf, (15, 10, 18), (cx, cy), radius + 2)
        pygame.draw.circle(surf, (175, 35, 95), (cx, cy), radius)
        pygame.draw.circle(surf, (230, 75, 140), (cx - 2, cy - 2), radius - 3)
        pygame.draw.circle(
            surf,
            (255, 235, 245),
            (cx - radius // 3, cy - radius // 3),
            max(3, radius // 4),
        )

        led_color = (80, 255, 220) if i % 2 == 0 else (255, 255, 255)
        pygame.draw.rect(surf, (200, 200, 215), (cx - 3, cy - radius - 4, 6, 5))
        pygame.draw.circle(surf, led_color, (cx, cy - radius - 7), 4)
        frames.append(surf)
    return frames


class Bomb:
    """Represents an active bomb, its sliding/kick state, and its explosion rays."""

    _normal_frames: list[pygame.Surface] = []
    _remote_frames: list[pygame.Surface] = []

    def __init__(
        self,
        col: int,
        row: int,
        fire_range: int,
        remote: bool = False,
        rules: GameRules | None = None,
    ) -> None:
        if not Bomb._normal_frames:
            Bomb._normal_frames = _build_bomb_frames()
            Bomb._remote_frames = _build_remote_bomb_frames()

        self.col = col
        self.row = row
        self.fire_range = fire_range
        self.remote = remote
        self.rules = rules

        self.rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.solid = False

        self.placed_at = pygame.time.get_ticks()
        self.exploding = False
        self.explosion_start = 0
        self.finished = False

        self.kick_dir: tuple[int, int] = (0, 0)
        self.blast_cells: list[tuple[int, int, bool, bool, str]] = []
        self.explosion_rects: list[pygame.Rect] = []

    @property
    def tile_rect(self) -> pygame.Rect:
        """Alias expected by Player collision and bomb-solidity checks."""
        return self.rect

    @property
    def explosion_tiles(self) -> list[tuple[int, int]]:
        """Return active explosion (col, row) coordinates for Player/Enemy hit checks."""
        if not self.exploding:
            return []
        return [(tc, tr) for tc, tr, _, _, _ in self.blast_cells]

    def kick(self, dx: int, dy: int) -> None:
        """Start sliding the bomb in a cardinal direction when kicked by the player."""
        if not self.exploding and (dx != 0 or dy != 0):
            self.kick_dir = (dx, dy)

    def start_kick(self, dx: int, dy: int) -> None:
        """Alias for kick() used by older player movement hooks."""
        self.kick(dx, dy)

    def _update_kick_movement(
        self,
        level,
        bombs: list["Bomb"],
        enemies: list,
    ) -> None:
        dx, dy = self.kick_dir
        if dx == 0 and dy == 0:
            return

        next_rect = self.rect.move(dx * KICK_SPEED_PX, dy * KICK_SPEED_PX)
        target_col = (next_rect.centerx + dx * (TILE_SIZE // 2 - 2)) // TILE_SIZE
        target_row = (next_rect.centery + dy * (TILE_SIZE // 2 - 2)) // TILE_SIZE

        blocked = False
        if not level.is_walkable(target_col, target_row):
            blocked = True
        else:
            for other in bombs:
                if other is not self and not other.exploding and other.rect.colliderect(next_rect):
                    blocked = True
                    break
            if not blocked:
                for enemy in enemies:
                    if getattr(enemy, "alive", False) and enemy.rect.colliderect(next_rect):
                        blocked = True
                        break

        if blocked:
            self.col = self.rect.centerx // TILE_SIZE
            self.row = self.rect.centery // TILE_SIZE
            self.rect.topleft = (self.col * TILE_SIZE, self.row * TILE_SIZE)
            self.kick_dir = (0, 0)
        else:
            self.rect = next_rect
            self.col = self.rect.centerx // TILE_SIZE
            self.row = self.rect.centery // TILE_SIZE

    def detonate(self, level, bombs: list["Bomb"], powerups: list) -> None:
        """Trigger immediate cross-shaped explosion, breaking blocks and chaining bombs."""
        if self.exploding:
            return

        self.exploding = True
        self.kick_dir = (0, 0)
        self.explosion_start = pygame.time.get_ticks()

        self.col = self.rect.centerx // TILE_SIZE
        self.row = self.rect.centery // TILE_SIZE
        self.rect.topleft = (self.col * TILE_SIZE, self.row * TILE_SIZE)

        self.blast_cells = [(self.col, self.row, True, False, "center")]
        self.explosion_rects = [self.rect.inflate(-6, -6)]

        from src.powerup import PowerUp

        for dir_name, (dc, dr) in DIRS.items():
            axis = "h" if dc != 0 else "v"
            for step in range(1, self.fire_range + 1):
                tc = self.col + dc * step
                tr = self.row + dr * step

                if not (0 <= tr < level.rows and 0 <= tc < level.cols):
                    break

                tile = level.grid[tr][tc]
                if tile == 1:  # TILE_HARD_WALL
                    break

                if tile == 2:  # TILE_SOFT_BLOCK
                    level.destroy_block(tc, tr)
                    drop_chance = self.rules.powerup_drop_chance if self.rules else 0.35
                    if (tc, tr) != level.exit_pos and pygame.time.get_ticks() % 100 < int(
                        drop_chance * 100
                    ):
                        powerups.append(PowerUp(tc, tr, rules=self.rules))
                    break

                for p in powerups:
                    if not p.collected and not p.destroyed and p.col == tc and p.row == tr:
                        p.trigger_destroy()

                for other in bombs:
                    if (
                        other is not self
                        and not other.exploding
                        and other.col == tc
                        and other.row == tr
                    ):
                        other.detonate(level, bombs, powerups)

                is_tip = step == self.fire_range
                cell_rect = pygame.Rect(tc * TILE_SIZE, tr * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                self.blast_cells.append((tc, tr, False, is_tip, axis))
                self.explosion_rects.append(cell_rect.inflate(-6, -6))

    def update(self, level, bombs: list["Bomb"], powerups: list, enemies: list) -> None:
        now = pygame.time.get_ticks()

        if not self.exploding:
            self._update_kick_movement(level, bombs, enemies)
            if not self.remote and now - self.placed_at >= BOMB_FUSE_MS:
                self.detonate(level, bombs, powerups)
        else:
            if now - self.explosion_start >= EXPLOSION_DURATION_MS:
                self.finished = True

    def draw(self, surface: pygame.Surface) -> None:
        now = pygame.time.get_ticks()

        if not self.exploding:
            frames = Bomb._remote_frames if self.remote else Bomb._normal_frames
            elapsed = now - self.placed_at
            speed_div = 90 if (not self.remote and elapsed > BOMB_FUSE_MS - 800) else 180
            idx = (now // speed_div) % len(frames)
            surface.blit(frames[idx], self.rect)
            return

        progress = (now - self.explosion_start) / EXPLOSION_DURATION_MS
        if progress < 0.25:
            scale = 0.65 + (progress / 0.25) * 0.35
        elif progress < 0.70:
            scale = 1.0
        else:
            scale = max(0.25, 1.0 - ((progress - 0.70) / 0.30) * 0.75)

        outer_pad = int((1.0 - scale) * (TILE_SIZE * 0.32)) + 2
        mid_pad = outer_pad + 5
        core_pad = mid_pad + 5

        outer_color = (235, 65, 20)
        mid_color = (255, 165, 25)
        core_color = (255, 250, 210) if (now // 40) % 2 == 0 else (255, 230, 120)

        for tc, tr, is_center, is_tip, axis in self.blast_cells:
            base_rect = pygame.Rect(tc * TILE_SIZE, tr * TILE_SIZE, TILE_SIZE, TILE_SIZE)

            if is_center:
                pygame.draw.rect(
                    surface, outer_color, base_rect.inflate(-outer_pad, -outer_pad), border_radius=8
                )
                pygame.draw.rect(
                    surface, mid_color, base_rect.inflate(-mid_pad, -mid_pad), border_radius=6
                )
                pygame.draw.rect(
                    surface, core_color, base_rect.inflate(-core_pad, -core_pad), border_radius=4
                )
            elif axis == "h":
                r_out = pygame.Rect(
                    base_rect.x, base_rect.y + outer_pad, TILE_SIZE, TILE_SIZE - outer_pad * 2
                )
                r_mid = pygame.Rect(
                    base_rect.x, base_rect.y + mid_pad, TILE_SIZE, TILE_SIZE - mid_pad * 2
                )
                r_cor = pygame.Rect(
                    base_rect.x,
                    base_rect.y + core_pad,
                    TILE_SIZE,
                    max(4, TILE_SIZE - core_pad * 2),
                )
                radius = 10 if is_tip else 0
                pygame.draw.rect(surface, outer_color, r_out, border_radius=radius)
                pygame.draw.rect(surface, mid_color, r_mid, border_radius=radius)
                pygame.draw.rect(surface, core_color, r_cor, border_radius=radius)
            else:
                r_out = pygame.Rect(
                    base_rect.x + outer_pad, base_rect.y, TILE_SIZE - outer_pad * 2, TILE_SIZE
                )
                r_mid = pygame.Rect(
                    base_rect.x + mid_pad, base_rect.y, TILE_SIZE - mid_pad * 2, TILE_SIZE
                )
                r_cor = pygame.Rect(
                    base_rect.x + core_pad,
                    base_rect.y,
                    max(4, TILE_SIZE - core_pad * 2),
                    TILE_SIZE,
                )
                radius = 10 if is_tip else 0
                pygame.draw.rect(surface, outer_color, r_out, border_radius=radius)
                pygame.draw.rect(surface, mid_color, r_mid, border_radius=radius)
                pygame.draw.rect(surface, core_color, r_cor, border_radius=radius)