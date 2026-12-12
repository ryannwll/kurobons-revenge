"""Louie mount sprites, riding/parked animations, and special abilities."""

import os
import pygame

from src.settings import TILE_SIZE

LOUIE_CELL_SIZE = 32
LOUIE_SCALE = int(TILE_SIZE * 1.45)

LOUIE_BLOCK_OFFSETS: dict[str, tuple[int, int]] = {
    "blue":   (0, 0),
    "pink":   (7, 0),
    "green":  (14, 0),
    "yellow": (0, 7),
    "purple": (7, 7),
    "metal":  (14, 7),
}


class LouieMount:
    """Represents a Louie mount (either ridden by the player or parked on the map)."""

    _cache: dict[str, dict[str, list[pygame.Surface]]] = {}

    def __init__(self, variant: str = "green") -> None:
        self.variant = variant if variant in LOUIE_BLOCK_OFFSETS else "green"
        self.sprites = self._load_variant_sprites(self.variant)

        # Animation sync state (shared with rider)
        self.anim_index: int = 0
        self.anim_timer: float = 0.0

        # Special ability state (Green Louie: long dash)
        self.dashing: bool = False
        self.dash_dir: tuple[int, int] = (0, 0)
        self.dash_until: int = 0
        self.cooldown_until: int = 0
        self.afterimages: list[tuple[pygame.Surface, pygame.Rect, int]] = []

        # Damage-absorption vanish state
        self.dismounting: bool = False
        self.dismount_start: int = 0

        # Parked world state (when manually dismounted)
        self.rect: pygame.Rect = pygame.Rect(0, 0, TILE_SIZE, TILE_SIZE)
        self.direction: str = "down"
        self.remount_cooldown_until: int = 0

    @classmethod
    def _load_variant_sprites(cls, variant: str) -> dict[str, list[pygame.Surface]]:
        if variant in cls._cache:
            return cls._cache[variant]

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = os.path.join(base_dir, "assets", "sprites", "louies.png")

        empty: dict[str, list[pygame.Surface]] = {
            "down": [],
            "up": [],
            "left": [],
            "right": [],
            "dash_left": [],
            "dash_right": [],
            "idle_parked": [],
            "vanish": [],
        }
        if not os.path.exists(sprite_path):
            return empty

        raw_sheet = pygame.image.load(sprite_path)
        sheet = raw_sheet.convert_alpha()
        bg_color = sheet.get_at((0, 0))
        if bg_color.a == 255:
            sheet.set_colorkey((bg_color.r, bg_color.g, bg_color.b))

        col_off, row_off = LOUIE_BLOCK_OFFSETS[variant]

        def slice_cell(local_col: int, local_row: int, trim_top: int = 1) -> pygame.Surface:
            rect = pygame.Rect(
                (col_off + local_col) * LOUIE_CELL_SIZE,
                (row_off + local_row) * LOUIE_CELL_SIZE + trim_top,
                LOUIE_CELL_SIZE,
                LOUIE_CELL_SIZE - trim_top,
            )
            sub = pygame.Surface((LOUIE_CELL_SIZE, LOUIE_CELL_SIZE), pygame.SRCALPHA)
            sub.blit(sheet, (0, trim_top), rect)
            return pygame.transform.scale(sub, (LOUIE_SCALE, LOUIE_SCALE))

        down_frames = [slice_cell(c, 0) for c in range(3)]
        up_frames = [slice_cell(c, 1) for c in range(3)]
        left_frames = [slice_cell(c, 2) for c in range(3)]
        right_frames = [pygame.transform.flip(f, True, False) for f in left_frames]

        dash_left = [slice_cell(c, 2) for c in range(3, 6)]
        dash_right = [pygame.transform.flip(f, True, False) for f in dash_left]

        idle_parked = [down_frames[0], down_frames[1], down_frames[0], down_frames[2]]
        vanish_frames = [slice_cell(c, 3, trim_top=2) for c in range(1, 5)]

        result = {
            "down": down_frames,
            "up": up_frames,
            "left": left_frames,
            "right": right_frames,
            "dash_left": dash_left,
            "dash_right": dash_right,
            "idle_parked": idle_parked,
            "vanish": vanish_frames,
        }
        cls._cache[variant] = result
        return result

    def update_animation(self, moving: bool) -> None:
        """Advance the Louie's hop cycle so rider and mount stay locked in sync."""
        if self.dismounting:
            return
        if self.dashing:
            self.anim_timer += 0.35
        elif moving:
            self.anim_timer += 0.22
        else:
            self.anim_timer += 0.06

        if self.anim_timer >= 1.0:
            self.anim_timer = 0.0
            self.anim_index = (self.anim_index + 1) % 4

    def get_saddle_offset(self, direction: str) -> tuple[int, int]:
        """Return exact (dx, dy) saddle offset synchronized with current hop frame."""
        hop_bob = -3 if (self.anim_index % 2 == 1) else 0
        if direction == "left":
            return (8, -14 + hop_bob)
        if direction == "right":
            return (-8, -14 + hop_bob)
        if direction == "up":
            return (0, -16 + hop_bob)
        return (0, -13 + hop_bob)

    def trigger_ability(self, direction: str) -> None:
        """Activate the Louie's special ability (Green Louie: long high-speed dash)."""
        now = pygame.time.get_ticks()
        if self.dismounting or self.dashing or now < self.cooldown_until:
            return

        dir_vectors = {
            "down": (0, 1),
            "up": (0, -1),
            "left": (-1, 0),
            "right": (1, 0),
        }
        if self.variant == "green":
            self.dashing = True
            self.dash_dir = dir_vectors.get(direction, (0, 1))
            self.dash_until = now + 520
            self.cooldown_until = now + 950

    def trigger_dismount(self) -> None:
        """Start the teleport vanish animation when absorbing a hit for the player."""
        if not self.dismounting:
            self.dismounting = True
            self.dashing = False
            self.dismount_start = pygame.time.get_ticks()

    def is_vanish_finished(self) -> bool:
        return self.dismounting and (pygame.time.get_ticks() - self.dismount_start >= 360)

    def draw_parked(self, surface: pygame.Surface) -> None:
        """Render the Louie waiting on the map after manual dismount."""
        now = pygame.time.get_ticks()
        frames = self.sprites.get("idle_parked") or self.sprites.get("down", [])
        if not frames:
            return
        idx = (now // 220) % len(frames)
        frame = frames[idx]
        draw_rect = frame.get_rect(midbottom=(self.rect.centerx, self.rect.bottom + 6))
        surface.blit(frame, draw_rect)

    def draw(
        self,
        surface: pygame.Surface,
        player_rect: pygame.Rect,
        direction: str,
        moving: bool,
    ) -> None:
        """Render the Louie mount and dash afterimages."""
        now = pygame.time.get_ticks()

        self.afterimages = [
            (img, r, exp) for (img, r, exp) in self.afterimages if exp > now
        ]
        for img, r, exp in self.afterimages:
            ghost = img.copy()
            ghost.set_alpha(int(((exp - now) / 160) * 130))
            surface.blit(ghost, r)

        if self.dismounting:
            vanish = self.sprites.get("vanish", [])
            if vanish:
                elapsed = now - self.dismount_start
                idx = min(int((elapsed / 360) * len(vanish)), len(vanish) - 1)
                draw_rect = vanish[idx].get_rect(
                    midbottom=(player_rect.centerx, player_rect.bottom + 6)
                )
                surface.blit(vanish[idx], draw_rect)
            return

        if self.dashing and direction in ("left", "right"):
            frames = self.sprites.get(f"dash_{direction}") or self.sprites.get(direction, [])
        else:
            frames = self.sprites.get(direction) or self.sprites.get("down", [])

        if not frames:
            return

        cycle = (0, 1, 2, 1)
        idx = cycle[self.anim_index % len(cycle)] % len(frames)
        frame = frames[idx]
        draw_rect = frame.get_rect(midbottom=(player_rect.centerx, player_rect.bottom + 6))

        if self.dashing and (now % 35 < 18):
            self.afterimages.append((frame, draw_rect.copy(), now + 160))

        surface.blit(frame, draw_rect)