"""Player entity, sprite animation pipeline, and item/collision logic for Kurobon's Revenge."""

import os
import random
import pygame
from src.louies import LouieMount, PIXEL_SCALE
from src.difficulty import GameRules
from src.settings import (
    INITIAL_BOMBS,
    INITIAL_FIRE,
    INITIAL_LIVES,
    INITIAL_SPEED,
    PLAYER_COLOR,
    SOLID_TILES,
    TILE_HARD_WALL,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
)

DEFAULT_CHARACTER = "black"  # Kurobon (black_sheet.png)
SPRITE_CELL = 32
SPRITE_SRC_W = 24
SPRITE_PAD_X = 7
SPRITE_SCALE = PIXEL_SCALE
BUBBLE_SCALE = 2
SLEEP_STAGE_FRAMES = 20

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
RIDING_EMOTES = ("win", "sleep", "breakdance")


class Player:
    """Controllable protagonist entity with separate on-foot and Louie-riding animation states."""

    def __init__(
        self,
        col: int,
        row: int,
        character: str = DEFAULT_CHARACTER,
        rules: GameRules | None = None,
    ) -> None:
        size = TILE_SIZE - (PLAYER_MARGIN * 2)
        self.character = character
        self.rules = rules

        self.lives: int = INITIAL_LIVES
        self.max_bombs: int = INITIAL_BOMBS
        self.fire_range: int = INITIAL_FIRE
        self.speed_level: int = INITIAL_SPEED

        # Item flags
        self.bomb_pass: bool = False
        self.wall_pass: bool = False
        self.has_remote: bool = False
        self.can_kick: bool = False
        self.louie: LouieMount | None = None
        self.parked_louies: list[LouieMount] = []
        self.has_heart: bool = False
        self.invincible_until: int = 0
        self.dismount_hop_until: int = 0
        self.skull_curse: str | None = None
        self._saved_fire_before_skull: int | None = None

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

        self.zzz_font = pygame.font.SysFont("monospace", 13, bold=True)
        self.animations = self._load_animations()

    def _load_animations(self) -> dict | None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sheet_file = f"{self.character}_sheet.png"
        sprite_path = os.path.join(base_dir, "assets", "sprites", sheet_file)
        if not os.path.exists(sprite_path):
            return None

        sheet = pygame.image.load(sprite_path).convert_alpha()
        out_size = SPRITE_CELL * SPRITE_SCALE

        def get_frame(
            col: int,
            row: int,
            flip_x: bool = False,
            src_w: int = SPRITE_SRC_W,
            pad_x: int = SPRITE_PAD_X,
        ) -> pygame.Surface:
            src = pygame.Rect(col * SPRITE_CELL, row * SPRITE_CELL, src_w, SPRITE_CELL)
            if src.right > sheet.get_width() or src.bottom > sheet.get_height():
                return pygame.Surface((out_size, out_size), pygame.SRCALPHA)
            frame = pygame.Surface((SPRITE_CELL, SPRITE_CELL), pygame.SRCALPHA)
            frame.blit(sheet, (pad_x, 0), src)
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

        blank = pygame.Surface((out_size, out_size), pygame.SRCALPHA)

        def walk(row: int, flip_x: bool = False) -> dict:
            return {
                "idle": get_frame(0, row, flip_x),
                "walk": [
                    get_frame(1, row, flip_x),
                    get_frame(0, row, flip_x),
                    get_frame(2, row, flip_x),
                    get_frame(0, row, flip_x),
                ],
            }

        def bomber_map() -> dict:
            # Sprites exclusivos do Bomberman sentado montado no Louie (Coluna 5, Linhas 0..2)
            riding = {
                "down": [get_frame(5, 0)],
                "up": [get_frame(5, 1)],
                "left": [get_frame(5, 2)],
                "right": [get_frame(5, 2, flip_x=True)],
            }
            # Sprites direcionais perdendo o Louie / tomando hit montado (Coluna 4, Linhas 0..2)
            dismount_hit = {
                "down": get_frame(4, 0),
                "up": get_frame(4, 1),
                "left": get_frame(4, 2),
                "right": get_frame(4, 2, flip_x=True),
            }
            # Comemorando / passando de fase montado no Louie (Linha 4, Cols 4..7)
            riding_win = [
                get_frame(4, 4),
                get_frame(5, 4),
                get_frame(6, 4),
                get_frame(7, 4),
            ]
            # Vitoria ao passar de fase a pe (Linha 4, Cols 0..2 - circulo vermelho)
            stage_win = [
                get_frame(0, 4),
                get_frame(1, 4),
                get_frame(2, 4),
                get_frame(1, 4),
            ]
            # Emote antigo do Shift + Cima a pe
            emote_win = [
                get_frame(0, 0),
                get_frame(4, 4),
                get_frame(0, 0),
                get_frame(4, 4),
            ]
            # Emote a pe da Linha 5, Cols 0..3
            special_dance = [
                get_frame(0, 5),
                get_frame(1, 5, src_w=32, pad_x=7),
                get_frame(2, 5),
                get_frame(3, 5),
            ]
            rings = [
                get_trim(134, 202, 153, 222, row=6),
                get_trim(165, 204, 186, 223, row=6),
                get_trim(197, 203, 218, 224, row=6),
            ]
            hurt_a = get_trim(1, 281, 16, 304)
            hurt_b = get_trim(33, 281, 48, 304)
            knocked = get_trim(65, 281, 83, 304)
            return {
                "down": walk(0),
                "up": walk(1),
                "left": walk(2),
                "right": walk(2, flip_x=True),
                "riding": riding,
                "dismount_hit": dismount_hit,
                "riding_win": riding_win,
                "stage_win": stage_win,
                "death": [hurt_a, hurt_b, hurt_a, hurt_b, knocked],
                "sleep": [get_frame(0, 7), get_frame(1, 7), get_frame(2, 7)],
                "win": emote_win,
                "explode": [
                    get_frame(0, 6),
                    get_frame(1, 6),
                    get_frame(0, 6),
                    get_frame(1, 6),
                    get_frame(3, 6),
                ]
                + rings
                + [blank],
                "breakdance": special_dance,
                "bubble_y": 40,
            }

        def kabuki_map() -> dict:
            rings = [
                get_trim(102, 140, 121, 158, row=4),
                get_trim(133, 140, 154, 159, row=4),
                get_trim(165, 139, 186, 160, row=4),
            ]
            win_frames = [get_frame(5, 0), get_frame(0, 5), get_frame(5, 0), get_frame(0, 5)]
            return {
                "down": walk(0),
                "up": walk(1),
                "left": walk(2),
                "right": walk(3),
                "riding": {
                    "down": [get_frame(0, 0)],
                    "up": [get_frame(0, 1)],
                    "left": [get_frame(0, 2)],
                    "right": [get_frame(0, 3)],
                },
                "dismount_hit": {
                    "down": get_frame(0, 4),
                    "up": get_frame(1, 4),
                    "left": get_frame(2, 4),
                    "right": get_frame(2, 4, flip_x=True),
                },
                "riding_win": win_frames,
                "stage_win": win_frames,
                "death": [
                    get_frame(0, 4),
                    get_frame(1, 4),
                    get_frame(2, 4),
                    get_frame(1, 5),
                    get_frame(2, 5),
                ],
                "sleep": [get_frame(0, 0), get_frame(0, 4), get_frame(2, 4)],
                "win": win_frames,
                "explode": [get_frame(5, 0), get_frame(2, 4), get_frame(5, 0), get_frame(2, 4)]
                + rings
                + [blank],
                "breakdance": [get_frame(0, r) for r in (0, 3, 1, 2)] * 2,
                "bubble_y": 16,
            }

        anims = kabuki_map() if self.character.startswith("kabuki") else bomber_map()
        anims["zzz"] = self._load_zzz_bubbles(base_dir)
        return anims

    @staticmethod
    def _load_zzz_bubbles(base_dir: str) -> list:
        path = os.path.join(base_dir, "assets", "sprites", "black_sheet.png")
        if not os.path.exists(path):
            return []
        sheet = pygame.image.load(path).convert_alpha()
        frames = []
        for bx0, by0, bx1, by1 in ((96, 224, 112, 240), (129, 225, 143, 240)):
            bub = sheet.subsurface(pygame.Rect(bx0, by0, bx1 - bx0, by1 - by0)).copy()
            frames.append(
                pygame.transform.scale(
                    bub, (bub.get_width() * BUBBLE_SCALE, bub.get_height() * BUBBLE_SCALE)
                )
            )
        return frames

    @property
    def is_riding(self) -> bool:
        return self.louie is not None and not self.louie.dismounting

    def _can_emote(self) -> bool:
        if self.louie is None:
            return True
        return not (self.louie.dismounting or self.louie.is_busy_action)

    @property
    def effective_fire_range(self) -> int:
        return 1 if self.skull_curse == "min_fire" else self.fire_range

    @property
    def speed(self) -> float:
        if self.skull_curse == "slow":
            return 1.6
        return 2.5 + (self.speed_level - 1) * 0.45

    @property
    def is_invincible(self) -> bool:
        return pygame.time.get_ticks() < self.invincible_until

    @property
    def is_busy(self) -> bool:
        return not self.alive or self.dying or self.winning

    def apply_skull_curse(self) -> None:
        self.skull_curse = random.choice(["slow", "auto_bomb", "min_fire"])

    def clear_skull_curse(self) -> None:
        self.skull_curse = None

    def set_spawn(self, col: int, row: int) -> None:
        self.start_x = (col * TILE_SIZE) + PLAYER_MARGIN
        self.start_y = (row * TILE_SIZE) + PLAYER_MARGIN
        self.x = float(self.start_x)
        self.y = float(self.start_y)
        self.rect.x = self.start_x
        self.rect.y = self.start_y

    def take_damage(self) -> None:
        if self.is_busy or self.is_invincible:
            return
        if self.louie is not None and not self.louie.dismounting:
            self.louie.trigger_dismount()
            self.dismount_hop_until = pygame.time.get_ticks() + 340
            self.invincible_until = pygame.time.get_ticks() + 1800
            self.active_emote = None
            return
        if self.has_heart:
            self.has_heart = False
            self.invincible_until = pygame.time.get_ticks() + 2000
            return
        self.lives = max(0, self.lives - 1)
        self.start_death()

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

        if self.louie is not None:
            self.louie.update_animation(self.moving, active_emote=self.active_emote)
            self.louie.update_actions(
                self,
                getattr(self, "_last_grid", None),
                getattr(self, "_last_bombs", None),
            )
            if self.louie.is_vanish_finished():
                self.louie = None
            elif self.louie.dashing:
                if pygame.time.get_ticks() >= self.louie.dash_until:
                    self.louie.dashing = False
                elif hasattr(self, "_last_grid"):
                    old_x, old_y = self.x, self.y
                    dx, dy = self.louie.dash_dir
                    self.move(dx * 4.5, dy * 4.5, self._last_grid, self._last_bombs)
                    if self.x == old_x and self.y == old_y:
                        self.louie.dashing = False

        if self.active_emote and self._can_emote():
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

        if not self.moving and not self.is_riding:
            self.idle_time += 1
            if self.idle_time >= IDLE_SLEEP_DELAY_FRAMES:
                self._advance_zzz_timer()
        else:
            self.idle_time = 0
            self.zzz_timer = 0.0
            self.zzz_index = 0
            self.sleep_ticks = 0

        if self.louie is None and not self.is_busy:
            now = pygame.time.get_ticks()
            for parked in self.parked_louies[:]:
                if now >= parked.remount_cooldown_until and self.rect.colliderect(parked.rect):
                    self.parked_louies.remove(parked)
                    self.louie = parked
                    break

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
        if self.louie is not None and not self.louie.dismounting:
            self.louie.update_animation(False, active_emote="win")
        win_len = len(self.animations["stage_win"]) if self.animations else 4
        if self.victory_index < win_len * 2:
            self.victory_timer += VICTORY_STEP_RATE
            if self.victory_timer >= 1.0:
                self.victory_timer = 0.0
                self.victory_index += 1
        if self.victory_total_frames >= VICTORY_MAX_FRAMES:
            self.winning = False
            self.victory_finished = True

    def _is_tile_blocking(self, tile: int) -> bool:
        if tile == TILE_HARD_WALL:
            return True
        if tile == TILE_SOFT_BLOCK:
            return not self.wall_pass
        return tile in SOLID_TILES and tile != TILE_EXIT

    def _try_corner_slide_x(self, dx: float, level_grid: list[list[int]], bombs: list) -> None:
        if self.rules and not self.rules.enable_corner_sliding:
            return
        rows = len(level_grid)
        cols = len(level_grid[0])
        center_row = self.rect.centery // TILE_SIZE
        target_col = (self.rect.right + 2) // TILE_SIZE if dx > 0 else (self.rect.left - 2) // TILE_SIZE
        if not (0 <= center_row < rows and 0 <= target_col < cols):
            return
        if self._is_tile_blocking(level_grid[center_row][target_col]):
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
        if self.rules and not self.rules.enable_corner_sliding:
            return
        rows = len(level_grid)
        cols = len(level_grid[0])
        center_col = self.rect.centerx // TILE_SIZE
        target_row = (self.rect.bottom + 2) // TILE_SIZE if dy > 0 else (self.rect.top - 2) // TILE_SIZE
        if not (0 <= target_row < rows and 0 <= center_col < cols):
            return
        if self._is_tile_blocking(level_grid[target_row][center_col]):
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

    def _try_kick_bomb(self, dx: float, dy: float, bombs: list) -> None:
        if not self.can_kick:
            return
        dir_x = 1 if dx > 0 else (-1 if dx < 0 else 0)
        dir_y = 1 if dy > 0 else (-1 if dy < 0 else 0)
        for bomb in bombs:
            if bomb.solid and not bomb.exploding and self.rect.colliderect(bomb.tile_rect):
                bomb.kick(dir_x, dir_y)

    def move(self, dx: float, dy: float, level_grid: list[list[int]], bombs: list) -> None:
        if self.is_busy:
            return
        if dx != 0:
            self.x += dx
            self.rect.x = round(self.x)
            if self.check_collision(level_grid, bombs):
                self._try_kick_bomb(dx, 0.0, bombs)
                self.x -= dx
                self.rect.x = round(self.x)
                if dy == 0:
                    self._try_corner_slide_x(dx, level_grid, bombs)
        if dy != 0:
            self.y += dy
            self.rect.y = round(self.y)
            if self.check_collision(level_grid, bombs):
                self._try_kick_bomb(0.0, dy, bombs)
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
                if self._is_tile_blocking(tile):
                    wall_rect = pygame.Rect(
                        col_index * TILE_SIZE, row_index * TILE_SIZE, TILE_SIZE, TILE_SIZE
                    )
                    if self.rect.colliderect(wall_rect):
                        return True
        if not self.bomb_pass:
            for bomb in bombs:
                if bomb.solid and not bomb.exploding:
                    if self.rect.colliderect(bomb.tile_rect):
                        return True
        return False

    def check_explosion_collision(self, bombs: list) -> None:
        if self.is_busy or self.is_invincible:
            return
        for bomb in bombs:
            if bomb.exploding:
                for col, row in bomb.explosion_tiles:
                    fire_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                    if self.rect.colliderect(fire_rect):
                        self.take_damage()
                        return

    def reset(self, full_game_over: bool = False) -> None:
        self.x = float(self.start_x)
        self.y = float(self.start_y)
        self.rect.x = self.start_x
        self.rect.y = self.start_y
        self.alive = True
        self.dying = False
        self.winning = False
        self.victory_finished = False
        self.active_emote = None
        self.skull_curse = None
        self.invincible_until = 0
        self.dismount_hop_until = 0
        self.parked_louies.clear()

        if full_game_over:
            self.lives = INITIAL_LIVES
            self.bomb_pass = False
            self.wall_pass = False
            self.has_remote = False
            self.can_kick = False
            self.has_heart = False
            self.max_bombs = INITIAL_BOMBS
            self.fire_range = INITIAL_FIRE
            self.speed_level = INITIAL_SPEED
            self.louie = None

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

    def mount_louie(self, variant: str = "green") -> None:
        self.louie = LouieMount(variant=variant)
        self.active_emote = None

    def dismount_louie(self) -> None:
        if self.louie is None or self.louie.dismounting:
            return
        parked = self.louie
        parked.dashing = False
        parked.rect = self.rect.copy()
        parked.direction = self.direction
        parked.remount_cooldown_until = pygame.time.get_ticks() + 1200
        self.parked_louies.append(parked)

        self.louie = None
        self.active_emote = None
        self.dismount_hop_until = pygame.time.get_ticks() + 260

    def handle_input(self, level_grid: list[list[int]], bombs: list) -> None:
        self._last_grid = level_grid
        self._last_bombs = bombs
        if self.is_busy:
            return
        if self.louie is not None and self.louie.is_busy_action:
            self.moving = False
            return

        keys = pygame.key.get_pressed()
        shift_held = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        up = keys[pygame.K_UP] or keys[pygame.K_w]
        down = keys[pygame.K_DOWN] or keys[pygame.K_s]
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]

        if shift_held and self._can_emote():
            self.moving = False
            self.idle_time = 0
            chosen_emote = None
            if up:
                chosen_emote = "win"
            elif down:
                chosen_emote = "sleep"
            elif left and not self.is_riding:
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
            if not self.is_riding:
                self.anim_timer += 0.18 + (self.speed_level * 0.02)
                if self.anim_timer >= 1.0:
                    self.anim_timer = 0.0
                    self.anim_index = (self.anim_index + 1) % 4
        elif self.moving:
            self.moving = False
            self.anim_timer = 0.0
            self.anim_index = 0

    def _render_zzz_indicator(
        self, surface: pygame.Surface, sprite_rect: pygame.Rect, extra_y: int = 0
    ) -> None:
        bubbles = self.animations.get("zzz") if self.animations else None
        stages = len(self.animations["sleep"]) if self.animations else 0
        if not bubbles or self.sleep_ticks < SLEEP_STAGE_FRAMES * (stages - 1):
            return
        bubble = bubbles[self.zzz_index % len(bubbles)]
        rise = self.zzz_index * 2
        bubble_y = self.animations.get("bubble_y", 40) + extra_y
        pos = bubble.get_rect(midbottom=(sprite_rect.centerx + 16, sprite_rect.top + bubble_y - rise))
        surface.blit(bubble, pos)

    def _draw_riding(self, surface: pygame.Surface) -> None:
        """Render the mounted state using the dedicated riding sprites on the Louie's saddle."""
        emote = self.active_emote if self.active_emote in RIDING_EMOTES else None

        if self.winning or emote == "win":
            win_frames = self.animations["riding_win"]
            idx = self.victory_index if self.winning else self.anim_index
            rider_sprite = win_frames[idx % len(win_frames)]
            facing = "down"
        elif emote == "explode":
            exp_frames = self.animations["explode"]
            rider_sprite = exp_frames[self.anim_index % len(exp_frames)]
            facing = "down"
        elif emote == "sleep":
            frames = self.animations["riding"]["down"]
            rider_sprite = frames[0]
            facing = "down"
        elif emote == "breakdance":
            dance_dirs = ("down", "left", "up", "right")
            facing = dance_dirs[self.anim_index % len(dance_dirs)]
            frames = self.animations["riding"][facing]
            rider_sprite = frames[0]
        else:
            facing = self.direction
            frames = self.animations["riding"][facing]
            rider_sprite = frames[self.louie.anim_index % len(frames)]

        saddle_dx, saddle_dy = self.louie.get_saddle_offset(facing)
        rider_rect = rider_sprite.get_rect(
            midbottom=(self.rect.centerx + saddle_dx, self.rect.bottom + saddle_dy)
        )

        if facing == "down" and emote != "explode":
            surface.blit(rider_sprite, rider_rect)
            self.louie.draw(surface, self.rect, facing, self.moving)
        else:
            self.louie.draw(surface, self.rect, facing, self.moving)
            surface.blit(rider_sprite, rider_rect)

        if emote == "sleep":
            self._render_zzz_indicator(surface, rider_rect)

    def draw(self, surface: pygame.Surface) -> None:
        for parked in self.parked_louies:
            parked.draw_parked(surface)

        if not self.animations:
            pygame.draw.rect(surface, PLAYER_COLOR, self.rect)
            return

        if self.is_invincible and not self.is_busy and not self.is_riding:
            if (pygame.time.get_ticks() // 80) % 2 == 0:
                return

        if self.is_riding:
            self._draw_riding(surface)
            return

        is_sleeping = (
            not self.moving and self.idle_time >= IDLE_SLEEP_DELAY_FRAMES
        ) or self.active_emote == "sleep"

        if self.dying:
            idx = min(self.death_index, len(self.animations["death"]) - 1)
            sprite = self.animations["death"][idx]
        elif self.winning:
            win_frames = self.animations["stage_win"]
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

        sprite_rect = sprite.get_rect(midbottom=(self.rect.centerx, self.rect.bottom))

        now_ticks = pygame.time.get_ticks()
        if now_ticks < self.dismount_hop_until:
            progress = 1.0 - ((self.dismount_hop_until - now_ticks) / 340.0)
            arc = int(24 * (1.0 - (2.0 * progress - 1.0) ** 2))
            sprite_rect.y -= arc
            dismount_frames = self.animations.get("dismount_hit", {})
            if self.direction in dismount_frames:
                sprite = dismount_frames[self.direction]

        if self.louie is not None:
            self.louie.draw(surface, self.rect, self.direction, self.moving)

        surface.blit(sprite, sprite_rect)

        if is_sleeping and not self.dying and not self.winning:
            self._render_zzz_indicator(surface, sprite_rect)