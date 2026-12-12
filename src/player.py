"""Player entity, sprite animation pipeline, and input/collision logic for Kurobon's Revenge."""

import os
import pygame

from src.settings import (
    COLS,
    INITIAL_BOMBS,
    INITIAL_FIRE,
    INITIAL_SPEED,
    PLAYER_COLOR,
    ROWS,
    SOLID_TILES,
    TILE_SIZE,
)

SPRITE_SHEET_FILE = "kurobon_sheet.png"
SPRITE_CELL = 32         # Grade real da sheet original: cada frame ocupa 32x32
SPRITE_SRC_W = 24        # Parte util da celula
SPRITE_PAD_X = 8         # Centraliza o personagem no frame de 32px
SPRITE_SCALE = 3         # Escala inteira (16px -> 48px)
BUBBLE_SCALE = 2         # Escala do balao de ZZZ
SLEEP_STAGE_FRAMES = 20  # Duracao de cada etapa ate dormir de vez

PLAYER_MARGIN = 4
CORNER_SLIDE_TOLERANCE = 16

IDLE_SLEEP_DELAY_FRAMES = 300
DEATH_STEP_RATE = 0.075
DEATH_HOLD_FRAMES = 55
VICTORY_STEP_RATE = 0.09
VICTORY_MAX_FRAMES = 90
ZZZ_STEP_RATE = 0.04
ZZZ_STAGES = ("z", "zZ", "zZz", "Zzz")

TILE_EXIT = 3


class Player:
    """Controllable protagonist entity with sprite animations and power-up stats."""

    def __init__(self, col: int, row: int) -> None:
        size = TILE_SIZE - (PLAYER_MARGIN * 2)

        self.max_bombs: int = INITIAL_BOMBS
        self.fire_range: int = INITIAL_FIRE
        self.speed_level: int = INITIAL_SPEED
        self.bomb_pass: bool = False

        self.alive: bool = True
        self.dying: bool = False
        self.winning: bool = False
        self.victory_finished: bool = False
        self.active_emote: str | None = None

        x = (col * TILE_SIZE) + PLAYER_MARGIN
        y = (row * TILE_SIZE) + PLAYER_MARGIN

        self.start_x: int = x
        self.start_y: int = y
        self.x: float = float(x)
        self.y: float = float(y)
        self.rect: pygame.Rect = pygame.Rect(x, y, size, size)

        self.direction: str = "down"
        self.moving: bool = False
        self.idle_time: int = 0
        self.anim_timer: float = 0.0
        self.anim_index: int = 0
        self.zzz_timer: float = 0.0
        self.zzz_index: int = 0
        self.sleep_ticks: int = 0

        self.death_timer: float = 0.0
        self.death_index: int = 0
        self.death_hold_timer: int = 0

        self.victory_timer: float = 0.0
        self.victory_index: int = 0
        self.victory_total_frames: int = 0

        self.animations = self._load_animations()

    def _load_animations(self) -> dict | None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = os.path.join(base_dir, "assets", "sprites", SPRITE_SHEET_FILE)
        if not os.path.exists(sprite_path):
            return None

        sheet = pygame.image.load(sprite_path).convert_alpha()
        out_size = SPRITE_CELL * SPRITE_SCALE

        def get_frame(col: int, row: int, flip_x: bool = False) -> pygame.Surface:
            src = pygame.Rect(col * SPRITE_CELL, row * SPRITE_CELL, SPRITE_SRC_W, SPRITE_CELL)
            if src.right > sheet.get_width() or src.bottom > sheet.get_height():
                return pygame.Surface((out_size, out_size), pygame.SRCALPHA)
            frame = pygame.Surface((SPRITE_CELL, SPRITE_CELL), pygame.SRCALPHA)
            frame.blit(sheet, (SPRITE_PAD_X, 0), src)
            frame = pygame.transform.scale(frame, (out_size, out_size))
            if flip_x:
                frame = pygame.transform.flip(frame, True, False)
            return frame

        def get_trim(x0: int, y0: int, x1: int, y1: int, row: int | None = None) -> pygame.Surface:
            region = pygame.Rect(x0, y0, x1 - x0, y1 - y0)
            frame = pygame.Surface((SPRITE_CELL, SPRITE_CELL), pygame.SRCALPHA)
            dest_y = SPRITE_CELL - region.h if row is None else y0 - row * SPRITE_CELL
            frame.blit(sheet, (SPRITE_CELL // 2 - region.w // 2, dest_y), region)
            return pygame.transform.scale(frame, (out_size, out_size))

        down_frames = [get_frame(1, 0), get_frame(0, 0), get_frame(2, 0), get_frame(0, 0)]
        up_frames = [get_frame(1, 1), get_frame(0, 1), get_frame(2, 1), get_frame(0, 1)]
        left_frames = [get_frame(1, 2), get_frame(0, 2), get_frame(2, 2), get_frame(0, 2)]
        right_frames = [
            get_frame(1, 2, flip_x=True),
            get_frame(0, 2, flip_x=True),
            get_frame(2, 2, flip_x=True),
            get_frame(0, 2, flip_x=True),
        ]

        spin = [get_frame(c, 3) for c in (0, 1, 2, 3, 4, 6, 7)]
        breakdance_frames = spin

        rings = [
            get_trim(134, 202, 153, 222, row=6),
            get_trim(165, 204, 186, 223, row=6),
            get_trim(197, 203, 218, 224, row=6),
        ]
        blank = pygame.Surface((out_size, out_size), pygame.SRCALPHA)
        explode_frames = [
            get_frame(0, 6), get_frame(1, 6), get_frame(0, 6), get_frame(1, 6),
            get_frame(3, 6),
        ] + rings + [blank]

        hurt_a = get_trim(1, 281, 16, 304)
        hurt_b = get_trim(33, 281, 48, 304)
        knocked = get_trim(65, 281, 83, 304)
        death_frames = [hurt_a, hurt_b, hurt_a, hurt_b, knocked]

        sleep_frames = [get_frame(0, 7), get_frame(1, 7), get_frame(2, 7)]
        zzz_frames = []
        for bx0, by0, bx1, by1 in ((96, 224, 112, 240), (129, 225, 143, 240)):
            bub = sheet.subsurface(pygame.Rect(bx0, by0, bx1 - bx0, by1 - by0)).copy()
            zzz_frames.append(
                pygame.transform.scale(
                    bub, (bub.get_width() * BUBBLE_SCALE, bub.get_height() * BUBBLE_SCALE)
                )
            )

        win_frames = [get_frame(6, 4), get_frame(7, 5), get_frame(8, 5), get_frame(7, 4)]

        return {
            "down": {"idle": get_frame(0, 0), "walk": down_frames},
            "up": {"idle": get_frame(0, 1), "walk": up_frames},
            "left": {"idle": get_frame(0, 2), "walk": left_frames},
            "right": {"idle": get_frame(0, 2, flip_x=True), "walk": right_frames},
            "death": death_frames,
            "sleep": sleep_frames,
            "zzz": zzz_frames,
            "win": win_frames,
            "explode": explode_frames,
            "breakdance": breakdance_frames,
        }

    @property
    def speed(self) -> float:
        return 2.5 + (self.speed_level - 1) * 0.45

    @property
    def is_busy(self) -> bool:
        return not self.alive or self.dying or self.winning

    def start_death(self) -> None:
        if not self.dying and self.alive and not self.winning:
            self.dying = True
            self.moving = False
            self.active_emote = None
            self.death_timer = 0.0
            self.death_index = 0
            self.death_hold_timer = 0

    def start_victory(self) -> None:
        if not self.winning and not self.victory_finished and not self.dying and self.alive:
            self.winning = True
            self.victory_finished = False
            self.moving = False
            self.active_emote = None
            self.victory_timer = 0.0
            self.victory_index = 0
            self.victory_total_frames = 0

    def _advance_zzz_timer(self) -> None:
        self.sleep_ticks += 1
        self.zzz_timer += ZZZ_STEP_RATE
        if self.zzz_timer >= 1.0:
            self.zzz_timer = 0.0
            self.zzz_index = (self.zzz_index + 1) % len(ZZZ_STAGES)

    def update(self) -> None:
        if self.dying:
            self._update_death_animation()
            return
        if self.winning:
            self._update_victory_animation()
            return
        if self.active_emote:
            if self.active_emote == "sleep":
                self._advance_zzz_timer()
            else:
                self.anim_timer += 0.12
                if self.anim_timer >= 1.0:
                    self.anim_timer = 0.0
                    frames = self.animations[self.active_emote] if self.animations else [None]
                    if self.active_emote == "explode":
                        self.anim_index = min(self.anim_index + 1, len(frames) - 1)
                    else:
                        self.anim_index = (self.anim_index + 1) % len(frames)
            return
        if not self.moving:
            self.idle_time += 1
            if self.idle_time >= IDLE_SLEEP_DELAY_FRAMES:
                self._advance_zzz_timer()
        else:
            self.idle_time = 0
            self.zzz_timer = 0.0
            self.zzz_index = 0
            self.sleep_ticks = 0

    def _update_death_animation(self) -> None:
        last_idx = len(self.animations["death"]) - 1 if self.animations else 0
        if self.death_index < last_idx:
            self.death_timer += DEATH_STEP_RATE
            if self.death_timer >= 1.0:
                self.death_timer = 0.0
                self.death_index += 1
        else:
            self.death_hold_timer += 1
            if self.death_hold_timer >= DEATH_HOLD_FRAMES:
                self.dying = False
                self.alive = False

    def _update_victory_animation(self) -> None:
        self.victory_total_frames += 1
        win_len = len(self.animations["win"]) if self.animations else 4
        if self.victory_index < win_len * 2:
            self.victory_timer += VICTORY_STEP_RATE
            if self.victory_timer >= 1.0:
                self.victory_timer = 0.0
                self.victory_index += 1
        if self.victory_total_frames >= VICTORY_MAX_FRAMES:
            self.winning = False
            self.victory_finished = True

    def _try_corner_slide_x(self, dx: float, level_grid: list[list[int]], bombs: list) -> None:
        center_row = self.rect.centery // TILE_SIZE
        target_col = (self.rect.right + 2) // TILE_SIZE if dx > 0 else (self.rect.left - 2) // TILE_SIZE
        if not (0 <= center_row < ROWS and 0 <= target_col < COLS):
            return
        target_tile = level_grid[center_row][target_col]
        if target_tile in SOLID_TILES and target_tile != TILE_EXIT:
            return
        ideal_y = (center_row * TILE_SIZE) + PLAYER_MARGIN
        diff = ideal_y - self.y
        if 0 < abs(diff) <= CORNER_SLIDE_TOLERANCE:
            step = min(abs(dx), abs(diff)) * (1 if diff > 0 else -1)
            self.y += step
            self.rect.y = round(self.y)
            if self.check_collision(level_grid, bombs):
                self.y -= step
                self.rect.y = round(self.y)

    def _try_corner_slide_y(self, dy: float, level_grid: list[list[int]], bombs: list) -> None:
        center_col = self.rect.centerx // TILE_SIZE
        target_row = (self.rect.bottom + 2) // TILE_SIZE if dy > 0 else (self.rect.top - 2) // TILE_SIZE
        if not (0 <= target_row < ROWS and 0 <= center_col < COLS):
            return
        target_tile = level_grid[target_row][center_col]
        if target_tile in SOLID_TILES and target_tile != TILE_EXIT:
            return
        ideal_x = (center_col * TILE_SIZE) + PLAYER_MARGIN
        diff = ideal_x - self.x
        if 0 < abs(diff) <= CORNER_SLIDE_TOLERANCE:
            step = min(abs(dy), abs(diff)) * (1 if diff > 0 else -1)
            self.x += step
            self.rect.x = round(self.x)
            if self.check_collision(level_grid, bombs):
                self.x -= step
                self.rect.x = round(self.x)

    def move(self, dx: float, dy: float, level_grid: list[list[int]], bombs: list) -> None:
        if self.is_busy:
            return
        if dx != 0:
            self.x += dx
            self.rect.x = round(self.x)
            if self.check_collision(level_grid, bombs):
                self.x -= dx
                self.rect.x = round(self.x)
                if dy == 0:
                    self._try_corner_slide_x(dx, level_grid, bombs)
        if dy != 0:
            self.y += dy
            self.rect.y = round(self.y)
            if self.check_collision(level_grid, bombs):
                self.y -= dy
                self.rect.y = round(self.y)
                if dx == 0:
                    self._try_corner_slide_y(dy, level_grid, bombs)

    def update_bomb_solidity(self, bombs: list) -> None:
        for bomb in bombs:
            if not bomb.solid and not bomb.exploding:
                if not self.rect.colliderect(bomb.tile_rect):
                    bomb.solid = True

    def check_collision(self, level_grid: list[list[int]], bombs: list) -> bool:
        for row_index, row in enumerate(level_grid):
            for col_index, tile in enumerate(row):
                if tile in SOLID_TILES and tile != TILE_EXIT:
                    wall_rect = pygame.Rect(col_index * TILE_SIZE, row_index * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                    if self.rect.colliderect(wall_rect):
                        return True
        if not self.bomb_pass:
            for bomb in bombs:
                if bomb.solid and not bomb.exploding:
                    if self.rect.colliderect(bomb.tile_rect):
                        return True
        return False

    def check_explosion_collision(self, bombs: list) -> None:
        if self.is_busy:
            return
        for bomb in bombs:
            if bomb.exploding:
                for col, row in bomb.explosion_tiles:
                    fire_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                    if self.rect.colliderect(fire_rect):
                        self.start_death()
                        return

    def reset(self) -> None:
        self.x = float(self.start_x)
        self.y = float(self.start_y)
        self.rect.x = self.start_x
        self.rect.y = self.start_y
        self.alive = True
        self.dying = False
        self.winning = False
        self.victory_finished = False
        self.active_emote = None
        self.bomb_pass = False
        self.max_bombs = INITIAL_BOMBS
        self.fire_range = INITIAL_FIRE
        self.speed_level = INITIAL_SPEED
        self.direction = "down"
        self.moving = False
        self.idle_time = 0
        self.anim_timer = 0.0
        self.anim_index = 0
        self.zzz_timer = 0.0
        self.zzz_index = 0
        self.sleep_ticks = 0
        self.death_timer = 0.0
        self.death_index = 0
        self.death_hold_timer = 0
        self.victory_timer = 0.0
        self.victory_index = 0
        self.victory_total_frames = 0

    def handle_input(self, level_grid: list[list[int]], bombs: list) -> None:
        if self.is_busy:
            return
        keys = pygame.key.get_pressed()
        shift_held = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        up = keys[pygame.K_UP] or keys[pygame.K_w]
        down = keys[pygame.K_DOWN] or keys[pygame.K_s]
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]

        if shift_held:
            self.moving = False
            self.idle_time = 0
            chosen_emote = None
            if up:
                chosen_emote = "win"
            elif down:
                chosen_emote = "sleep"
            elif left:
                chosen_emote = "explode"
            elif right:
                chosen_emote = "breakdance"
            if chosen_emote != self.active_emote:
                self.active_emote = chosen_emote
                self.anim_timer = 0.0
                self.anim_index = 0
                self.zzz_timer = 0.0
                self.zzz_index = 0
                self.sleep_ticks = 0
            return

        if self.active_emote is not None:
            self.active_emote = None
            self.anim_timer = 0.0
            self.anim_index = 0
            self.zzz_timer = 0.0
            self.zzz_index = 0
            self.sleep_ticks = 0

        dx = 0.0
        dy = 0.0
        if left:
            dx = -self.speed
            self.direction = "left"
        if right:
            dx = self.speed
            self.direction = "right"
        if up:
            dy = -self.speed
            self.direction = "up"
        if down:
            dy = self.speed
            self.direction = "down"

        if dx != 0 or dy != 0:
            self.moving = True
            self.idle_time = 0
            self.move(dx, dy, level_grid, bombs)
            self.anim_timer += 0.18 + (self.speed_level * 0.02)
            if self.anim_timer >= 1.0:
                self.anim_timer = 0.0
                self.anim_index = (self.anim_index + 1) % 4
        elif self.moving:
            self.moving = False
            self.anim_timer = 0.0
            self.anim_index = 0

    def _render_zzz_indicator(self, surface: pygame.Surface, sprite_rect: pygame.Rect) -> None:
        bubbles = self.animations.get("zzz") if self.animations else None
        stages = len(self.animations["sleep"]) if self.animations else 0
        if not bubbles or self.sleep_ticks < SLEEP_STAGE_FRAMES * (stages - 1):
            return
        bubble = bubbles[self.zzz_index % len(bubbles)]
        rise = self.zzz_index * 2
        pos = bubble.get_rect(midbottom=(sprite_rect.centerx + 16, sprite_rect.top + 40 - rise))
        surface.blit(bubble, pos)

    def draw(self, surface: pygame.Surface) -> None:
        if not self.animations:
            pygame.draw.rect(surface, PLAYER_COLOR, self.rect)
            return
        is_sleeping = (not self.moving and self.idle_time >= IDLE_SLEEP_DELAY_FRAMES) or self.active_emote == "sleep"
        if self.dying:
            idx = min(self.death_index, len(self.animations["death"]) - 1)
            sprite = self.animations["death"][idx]
        elif self.winning:
            win_frames = self.animations["win"]
            sprite = win_frames[self.victory_index % len(win_frames)]
        elif is_sleeping:
            sleep_frames = self.animations["sleep"]
            stage = min(self.sleep_ticks // SLEEP_STAGE_FRAMES, len(sleep_frames) - 1)
            sprite = sleep_frames[stage]
        elif self.active_emote:
            emote_frames = self.animations[self.active_emote]
            sprite = emote_frames[self.anim_index % len(emote_frames)]
        else:
            anim_set = self.animations[self.direction]
            sprite = anim_set["walk"][self.anim_index] if self.moving else anim_set["idle"]

        sprite_rect = sprite.get_rect(midbottom=(self.rect.centerx, self.rect.bottom + 3))
        surface.blit(sprite, sprite_rect)
        if is_sleeping and not self.dying and not self.winning:
            self._render_zzz_indicator(surface, sprite_rect)