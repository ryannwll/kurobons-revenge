"""Sprites, emotes simplificados, alinhamento de sela e habilidades das 6 variantes de Louie."""

import os
import random
import pygame

from src.settings import (
    FPS,
    TILE_EXIT,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
)

LOUIE_CELL_SIZE = 32
PIXEL_SCALE = 3
LOUIE_SCALE = LOUIE_CELL_SIZE * PIXEL_SCALE
LOUIE_GROUND_OFFSET = 0
LOUIE_DRAW_OFFSET_X = 5 * PIXEL_SCALE  # Desloca o Louie inteiro sem cortar o rabo na célula

STRIP_W, STRIP_H = 20, 4
DEFAULT_DT_MS = int(1000 / FPS)
BLOCK_SLIDE_SPEED_PX_PER_SEC = 450.0

# Posição do Kurobon na sela alinhada em todas as 4 direções
SADDLE_OFFSETS: dict[str, tuple[int, int]] = {
    "down": (-3, -10),
    "up": (-3, -10),
    "left": (8, -10),
    "right": (-1, -10),
}
HOP_BOB = 1

LOUIE_VARIANTS: tuple[str, ...] = ("green", "blue", "pink", "yellow", "purple", "metal")

LOUIE_BLOCK_OFFSETS: dict[str, tuple[int, int]] = {
    "blue":   (0, 0),
    "pink":   (7, 0),
    "green":  (14, 0),
    "yellow": (0, 7),
    "purple": (7, 7),
    "metal":  (14, 7),
}


def get_next_louie_variant(current_variant: str | None) -> str:
    """Retorna a próxima cor de Louie no ciclo de alternância rápida."""
    if current_variant not in LOUIE_VARIANTS:
        return LOUIE_VARIANTS[0]
    idx = LOUIE_VARIANTS.index(current_variant)
    return LOUIE_VARIANTS[(idx + 1) % len(LOUIE_VARIANTS)]


class LouieMount:
    """Representa uma montaria Louie com habilidades interpoladas, emotes e animações."""

    _cache: dict[str, dict[str, list[pygame.Surface]]] = {}

    def __init__(self, variant: str = "green") -> None:
        if variant == "random":
            variant = random.choice(LOUIE_VARIANTS)
        self.variant = variant if variant in LOUIE_BLOCK_OFFSETS else "green"
        self.sprites = self._load_variant_sprites(self.variant)

        self.anim_index: int = 0
        self.anim_timer: float = 0.0
        self.active_emote: str | None = None

        # Green Louie: investida em linha reta
        self.dashing: bool = False
        self.dash_dir: tuple[int, int] = (0, 0)
        self.dash_until: int = 0

        # Pink Louie: preparação agachada + salto direcional
        self.jump_windup_until: int = 0
        self.jump_pending_dir: str = "down"
        self.jumping: bool = False
        self.jump_out_of_bounds: bool = False
        self.jump_start: int = 0
        self.jump_duration: int = 320
        self.jump_from: tuple[float, float] = (0.0, 0.0)
        self.jump_to: tuple[float, float] = (0.0, 0.0)

        # Animação de chute/arremesso (Blue Louie e Yellow Louie)
        self.kick_anim_start: int = 0
        self.kick_anim_duration: int = 320
        self.thrown_bombs: list[dict] = []
        self.sliding_blocks: list[dict] = []

        # Metal Louie: escudo prolongado
        self.shield_until: int = 0
        self.cooldown_until: int = 0
        self.afterimages: list[tuple[pygame.Surface, pygame.Rect, int]] = []

        # Estado de desaparecimento ao absorver dano pelo jogador
        self.dismounting: bool = False
        self.dismount_start: int = 0

        # Estado estacionado no mapa após desmontar manualmente
        self.rect: pygame.Rect = pygame.Rect(0, 0, TILE_SIZE, TILE_SIZE)
        self.direction: str = "down"
        self.remount_cooldown_until: int = 0

    @classmethod
    def _load_variant_sprites(cls, variant: str) -> dict[str, list[pygame.Surface]]:
        """Recorta a grade completa 32x32 de louies.png sem cortar nenhuma borda."""
        if variant in cls._cache:
            return cls._cache[variant]

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = os.path.join(base_dir, "assets", "sprites", "louies.png")

        empty: dict[str, list[pygame.Surface]] = {
            "idle_down": [],
            "idle_up": [],
            "idle_left": [],
            "idle_right": [],
            "down": [],
            "up": [],
            "left": [],
            "right": [],
            "win": [],
            "sleep": [],
            "explode": [],
            "breakdance": [],
            "throw_kick": [],
            "throw_kick_down": [],
            "throw_kick_up": [],
            "throw_kick_left": [],
            "throw_kick_right": [],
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

        sheet.fill(
            (0, 0, 0, 0),
            pygame.Rect(col_off * LOUIE_CELL_SIZE, row_off * LOUIE_CELL_SIZE, STRIP_W, STRIP_H),
        )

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

        idle_down = [slice_cell(c, 0) for c in range(3, 6)]
        idle_up = [slice_cell(c, 1) for c in range(3, 6)]
        idle_left = [slice_cell(c, 2) for c in range(3, 6)]
        idle_right = [pygame.transform.flip(f, True, False) for f in idle_left]

        # Emotes limpos direto da louies.png
        win_frames = [slice_cell(2, 5), slice_cell(3, 5)]
        sleep_frames = [idle_down[0], idle_down[2]]
        blink_frames = [idle_down[1], down_frames[0]]
        simple_pose_frames = [down_frames[0], down_frames[1]]

        throw_kick_down = [down_frames[1], down_frames[0], down_frames[2], down_frames[1]]
        throw_kick_up = [up_frames[1], up_frames[0], up_frames[2], up_frames[1]]
        throw_kick_left = [left_frames[1], left_frames[0], left_frames[2], left_frames[1]]
        throw_kick_right = [right_frames[1], right_frames[0], right_frames[2], right_frames[1]]

        idle_parked = [idle_down[0], idle_down[0], idle_down[1], idle_down[2]]
        vanish_frames = [slice_cell(c, 3, trim_top=2) for c in (2, 3, 4, 4)]

        result = {
            "idle_down": idle_down,
            "idle_up": idle_up,
            "idle_left": idle_left,
            "idle_right": idle_right,
            "down": down_frames,
            "up": up_frames,
            "left": left_frames,
            "right": right_frames,
            "win": win_frames,
            "sleep": sleep_frames,
            "explode": blink_frames,
            "breakdance": simple_pose_frames,
            "throw_kick": throw_kick_down,
            "throw_kick_down": throw_kick_down,
            "throw_kick_up": throw_kick_up,
            "throw_kick_left": throw_kick_left,
            "throw_kick_right": throw_kick_right,
            "idle_parked": idle_parked,
            "vanish": vanish_frames,
        }
        cls._cache[variant] = result
        return result

    @property
    def is_shielded(self) -> bool:
        """Indica se o escudo do Metal Louie está ativo."""
        return pygame.time.get_ticks() < self.shield_until

    @property
    def is_kicking_anim(self) -> bool:
        """Indica se a animação curta de chute/arremesso está em andamento."""
        return (
            self.kick_anim_start > 0
            and (pygame.time.get_ticks() - self.kick_anim_start) < self.kick_anim_duration
        )

    @property
    def is_busy_action(self) -> bool:
        """Indica se o Louie executa dash, preparação de salto ou voo no momento."""
        now = pygame.time.get_ticks()
        return self.dashing or self.jumping or now < self.jump_windup_until

    def update_animation(
        self,
        moving: bool,
        active_emote: str | None = None,
        dt_ms: int = DEFAULT_DT_MS,
    ) -> None:
        """Avança o ciclo de quadros do Louie com base em milissegundos reais (dt_ms)."""
        self.active_emote = (
            active_emote
            if active_emote in ("win", "sleep", "explode", "breakdance")
            else None
        )
        if self.dismounting:
            return

        if self.dashing or self.jumping:
            step_ms = 95.0
        elif self.active_emote == "win":
            step_ms = 190.0
        elif self.active_emote in ("explode", "breakdance"):
            step_ms = 220.0
        elif self.active_emote == "sleep":
            step_ms = 260.0
        elif moving:
            step_ms = 140.0
        else:
            step_ms = 240.0

        self.anim_timer += max(0, dt_ms)
        if self.anim_timer >= step_ms:
            steps = int(self.anim_timer // step_ms)
            self.anim_timer %= step_ms
            self.anim_index = (self.anim_index + steps) % 48

    def get_jump_arc_offset(self) -> int:
        """Retorna o deslocamento vertical do salto (negativo na agachada, positivo no ar)."""
        now = pygame.time.get_ticks()
        if now < self.jump_windup_until:
            return -6
        if not self.jumping:
            return 0
        elapsed = now - self.jump_start
        if elapsed >= self.jump_duration:
            self.jumping = False
            return 0
        progress = elapsed / self.jump_duration
        return int(48 * (1.0 - (2.0 * progress - 1.0) ** 2))

    def get_saddle_offset(self, direction: str) -> tuple[int, int]:
        """Retorna o deslocamento (dx, dy) em pixels de tela para posicionar o cavaleiro."""
        jump_y = -self.get_jump_arc_offset()

        if self.active_emote == "win":
            bob = -2 if (self.anim_index % 2 == 1) else 0
            return (-3 * PIXEL_SCALE, (-11 + bob) * PIXEL_SCALE)
        if self.active_emote in ("sleep", "explode", "breakdance"):
            bob = -HOP_BOB if (self.anim_index % 2 == 1) else 0
            return (-3 * PIXEL_SCALE, (-10 + bob) * PIXEL_SCALE)

        dx, dy = SADDLE_OFFSETS.get(direction, SADDLE_OFFSETS["down"])
        bob = -HOP_BOB if (self.anim_index % 2 == 1) else 0
        return (dx * PIXEL_SCALE, (dy + bob) * PIXEL_SCALE + jump_y)

    @staticmethod
    def _set_bomb_pos(
        bomb,
        px: float,
        py: float,
        col: int,
        row: int,
        solid: bool,
        airborne: bool = False,
    ) -> None:
        """Atualiza separadamente a posição visual (rect) e o estado lógico da bomba."""
        bomb.col = col
        bomb.row = row
        bomb.solid = solid
        bomb.airborne = airborne
        if hasattr(bomb, "rect"):
            bomb.rect.x = round(px)
            bomb.rect.y = round(py)

    def update_actions(
        self,
        player,
        level_grid: list[list[int]] | None = None,
        bombs: list | None = None,
        level=None,
        dt_ms: int = DEFAULT_DT_MS,
    ) -> None:
        """Atualiza salto do Pink Louie, deslize de blocos do Yellow e voo de bombas do Blue."""
        if level is not None and level_grid is None:
            level_grid = level.grid

        now = pygame.time.get_ticks()
        dt_sec = max(0, dt_ms) / 1000.0
        dir_vectors = {"down": (0, 1), "up": (0, -1), "left": (-1, 0), "right": (1, 0)}

        if self.jump_windup_until > 0 and now >= self.jump_windup_until:
            self.jump_windup_until = 0
            if player is not None and level_grid is not None:
                keys = pygame.key.get_pressed()
                chosen_dir = self.jump_pending_dir
                if keys[pygame.K_UP] or keys[pygame.K_w]:
                    chosen_dir = "up"
                elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
                    chosen_dir = "down"
                elif keys[pygame.K_LEFT] or keys[pygame.K_a]:
                    chosen_dir = "left"
                elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                    chosen_dir = "right"

                player.direction = chosen_dir
                vx, vy = dir_vectors.get(chosen_dir, (0, 1))
                p_col = player.rect.centerx // TILE_SIZE
                p_row = player.rect.centery // TILE_SIZE
                mid_col, mid_row = p_col + vx, p_row + vy
                dest_col, dest_row = p_col + (vx * 2), p_row + (vy * 2)
                rows = len(level_grid)
                cols = len(level_grid[0])

                is_outer_border_mid = (
                    mid_row <= 0
                    or mid_row >= rows - 1
                    or mid_col <= 0
                    or mid_col >= cols - 1
                )
                is_out_of_bounds_dest = (
                    dest_row <= 0
                    or dest_row >= rows - 1
                    or dest_col <= 0
                    or dest_col >= cols - 1
                )

                margin = (TILE_SIZE - player.rect.width) // 2
                self.jump_from = (player.x, player.y)
                self.jump_out_of_bounds = False

                if is_outer_border_mid or is_out_of_bounds_dest:
                    self.jump_out_of_bounds = True
                    self.jump_to = (
                        float((dest_col * TILE_SIZE) + margin),
                        float((dest_row * TILE_SIZE) + margin),
                    )
                else:
                    dest_tile = level_grid[dest_row][dest_col]
                    bomb_at_dest = any(
                        not b.exploding
                        and not getattr(b, "airborne", False)
                        and (b.col, b.row) == (dest_col, dest_row)
                        for b in (bombs or [])
                    )
                    can_land = dest_tile in (TILE_FLOOR, TILE_EXIT) and not bomb_at_dest
                    if can_land:
                        self.jump_to = (
                            float((dest_col * TILE_SIZE) + margin),
                            float((dest_row * TILE_SIZE) + margin),
                        )
                    else:
                        self.jump_to = (player.x, player.y)

                self.jumping = True
                self.jump_start = now
                if not self.jump_out_of_bounds:
                    player.invincible_until = max(
                        player.invincible_until, now + self.jump_duration + 60
                    )

        if self.jumping and player is not None:
            progress = min(1.0, (now - self.jump_start) / self.jump_duration)
            player.x = self.jump_from[0] + (self.jump_to[0] - self.jump_from[0]) * progress
            player.y = self.jump_from[1] + (self.jump_to[1] - self.jump_from[1]) * progress
            player.rect.x = round(player.x)
            player.rect.y = round(player.y)
            if progress >= 1.0:
                self.jumping = False
                if self.jump_out_of_bounds:
                    self.jump_out_of_bounds = False
                    player.trigger_out_of_bounds_fall()

        if self.sliding_blocks and level_grid is not None:
            rows = len(level_grid)
            cols = len(level_grid[0])
            step_px = BLOCK_SLIDE_SPEED_PX_PER_SEC * dt_sec
            remaining_blocks = []
            for blk in self.sliding_blocks:
                blk["x"] += blk["vx"] * step_px
                blk["y"] += blk["vy"] * step_px
                reached_x = (
                    (blk["vx"] > 0 and blk["x"] >= blk["dest_x"])
                    or (blk["vx"] < 0 and blk["x"] <= blk["dest_x"])
                    or blk["vx"] == 0
                )
                reached_y = (
                    (blk["vy"] > 0 and blk["y"] >= blk["dest_y"])
                    or (blk["vy"] < 0 and blk["y"] <= blk["dest_y"])
                    or blk["vy"] == 0
                )

                if reached_x and reached_y:
                    dc, dr = blk["dest_col"], blk["dest_row"]
                    if 0 <= dr < rows and 0 <= dc < cols and level_grid[dr][dc] == TILE_FLOOR:
                        level_grid[dr][dc] = TILE_SOFT_BLOCK
                    else:
                        level_grid[blk["src_row"]][blk["src_col"]] = TILE_SOFT_BLOCK
                else:
                    remaining_blocks.append(blk)
            self.sliding_blocks = remaining_blocks

        if self.thrown_bombs and level_grid is not None:
            rows = len(level_grid)
            cols = len(level_grid[0])
            still_flying = []
            for tb in self.thrown_bombs:
                bomb = tb["bomb"]
                if bomb.exploding or getattr(bomb, "finished", False):
                    bomb.airborne = False
                    continue

                progress = min(1.0, (now - tb["start_ms"]) / tb["duration_ms"])
                arc_h = int(72 * (1.0 - (2.0 * progress - 1.0) ** 2))
                cur_x = tb["from_x"] + (tb["to_x"] - tb["from_x"]) * progress
                cur_y = tb["from_y"] + (tb["to_y"] - tb["from_y"]) * progress

                tb["shadow_pos"] = (round(cur_x), round(cur_y))
                self._set_bomb_pos(
                    bomb,
                    cur_x,
                    cur_y - arc_h,
                    tb["src_col"],
                    tb["src_row"],
                    solid=False,
                    airborne=True,
                )

                if progress >= 1.0:
                    dc, dr = tb["dest_col"], tb["dest_row"]
                    guard = 0
                    max_steps = rows * cols
                    while guard < max_steps and (
                        level_grid[dr][dc] != TILE_FLOOR
                        or any(
                            not b.exploding
                            and not getattr(b, "airborne", False)
                            and b is not bomb
                            and (b.col, b.row) == (dc, dr)
                            for b in (bombs or [])
                        )
                    ):
                        dc = (dc + tb["vx"]) % cols
                        dr = (dr + tb["vy"]) % rows
                        guard += 1
                    self._set_bomb_pos(
                        bomb,
                        float(dc * TILE_SIZE),
                        float(dr * TILE_SIZE),
                        dc,
                        dr,
                        solid=True,
                        airborne=False,
                    )
                else:
                    still_flying.append(tb)
            self.thrown_bombs = still_flying

    def trigger_ability(
        self,
        direction: str,
        player=None,
        level_grid: list[list[int]] | None = None,
        bombs: list | None = None,
        level=None,
    ) -> str | None:
        """Ativa a habilidade característica da variante atual de Louie."""
        if level is not None and level_grid is None:
            level_grid = level.grid

        now = pygame.time.get_ticks()
        if self.dismounting or self.is_busy_action or now < self.cooldown_until:
            return None

        dir_vectors = {
            "down": (0, 1),
            "up": (0, -1),
            "left": (-1, 0),
            "right": (1, 0),
        }
        vx, vy = dir_vectors.get(direction, (0, 1))

        if self.variant == "green":
            self.dashing = True
            self.dash_dir = (vx, vy)
            self.dash_until = now + 520
            self.cooldown_until = now + 950
            return None

        if self.variant == "pink":
            self.jump_windup_until = now + 110
            self.jump_pending_dir = direction
            self.cooldown_until = now + 750
            return None

        if self.variant == "yellow":
            if player is not None and level_grid is not None:
                p_col = player.rect.centerx // TILE_SIZE
                p_row = player.rect.centery // TILE_SIZE
                src_col, src_row = p_col + vx, p_row + vy
                rows = len(level_grid)
                cols = len(level_grid[0])
                if 0 <= src_row < rows and 0 <= src_col < cols:
                    if level_grid[src_row][src_col] == TILE_SOFT_BLOCK:
                        dest_col, dest_row = src_col, src_row
                        while True:
                            nxt_col = dest_col + vx
                            nxt_row = dest_row + vy
                            if not (0 <= nxt_row < rows and 0 <= nxt_col < cols):
                                break
                            if level_grid[nxt_row][nxt_col] != TILE_FLOOR:
                                break
                            if any(
                                not b.exploding
                                and not getattr(b, "airborne", False)
                                and (b.col, b.row) == (nxt_col, nxt_row)
                                for b in (bombs or [])
                            ):
                                break
                            dest_col, dest_row = nxt_col, nxt_row

                        if (dest_col, dest_row) != (src_col, src_row):
                            level_grid[src_row][src_col] = TILE_FLOOR
                            if level is not None and hasattr(level, "on_soft_block_displaced"):
                                level.on_soft_block_displaced(src_col, src_row)
                            self.kick_anim_start = now
                            self.kick_anim_duration = 280
                            self.sliding_blocks.append(
                                {
                                    "x": float(src_col * TILE_SIZE),
                                    "y": float(src_row * TILE_SIZE),
                                    "dest_x": float(dest_col * TILE_SIZE),
                                    "dest_y": float(dest_row * TILE_SIZE),
                                    "src_col": src_col,
                                    "src_row": src_row,
                                    "dest_col": dest_col,
                                    "dest_row": dest_row,
                                    "vx": vx,
                                    "vy": vy,
                                }
                            )
                            self.cooldown_until = now + 450
            return None

        if self.variant == "blue":
            if player is not None and level_grid is not None and bombs is not None:
                p_col = player.rect.centerx // TILE_SIZE
                p_row = player.rect.centery // TILE_SIZE
                target_bomb = None
                for check_col, check_row in ((p_col, p_row), (p_col + vx, p_row + vy)):
                    for bomb in bombs:
                        if (
                            not bomb.exploding
                            and not getattr(bomb, "airborne", False)
                            and (bomb.col, bomb.row) == (check_col, check_row)
                        ):
                            target_bomb = bomb
                            break
                    if target_bomb is not None:
                        break

                if target_bomb is not None:
                    rows = len(level_grid)
                    cols = len(level_grid[0])
                    dest_col = (target_bomb.col + vx * 3) % cols
                    dest_row = (target_bomb.row + vy * 3) % rows
                    target_bomb.airborne = True
                    target_bomb.solid = False
                    target_bomb.kick_dir = (0, 0)
                    self.kick_anim_start = now
                    self.kick_anim_duration = 360
                    self.thrown_bombs.append(
                        {
                            "bomb": target_bomb,
                            "from_x": float(target_bomb.col * TILE_SIZE),
                            "from_y": float(target_bomb.row * TILE_SIZE),
                            "to_x": float(dest_col * TILE_SIZE),
                            "to_y": float(dest_row * TILE_SIZE),
                            "src_col": target_bomb.col,
                            "src_row": target_bomb.row,
                            "dest_col": dest_col,
                            "dest_row": dest_row,
                            "vx": vx,
                            "vy": vy,
                            "start_ms": now,
                            "duration_ms": 360,
                            "shadow_pos": (target_bomb.col * TILE_SIZE, target_bomb.row * TILE_SIZE),
                        }
                    )
                    self.cooldown_until = now + 450
                    return "throw_bomb"
            return None

        if self.variant == "purple":
            self.cooldown_until = now + 1000
            return "line_bomb"

        if self.variant == "metal":
            self.shield_until = now + 5200
            if player is not None:
                player.invincible_until = max(player.invincible_until, now + 5200)
            self.cooldown_until = now + 6500
            return None

        return None

    def trigger_dismount(self) -> None:
        """Inicia a animação de desaparecimento quando o Louie absorve um golpe."""
        if not self.dismounting:
            self.dismounting = True
            self.dashing = False
            self.jumping = False
            self.jump_out_of_bounds = False
            self.jump_windup_until = 0
            self.kick_anim_start = 0
            self.active_emote = None
            self.dismount_start = pygame.time.get_ticks()

    def is_vanish_finished(self) -> bool:
        """Retorna True após o término da animação de desaparecimento do Louie."""
        return self.dismounting and (pygame.time.get_ticks() - self.dismount_start >= 360)

    def draw_parked(self, surface: pygame.Surface) -> None:
        """Renderiza o Louie aguardando no mapa após desmontar manualmente."""
        now = pygame.time.get_ticks()
        frames = self.sprites.get("idle_parked") or self.sprites.get("down", [])
        if not frames:
            return
        idx = (now // 260) % len(frames)
        frame = frames[idx]
        draw_rect = frame.get_rect(
            midbottom=(
                self.rect.centerx + LOUIE_DRAW_OFFSET_X,
                self.rect.bottom + LOUIE_GROUND_OFFSET,
            )
        )
        surface.blit(frame, draw_rect)

    def draw_effects(self, surface: pygame.Surface) -> None:
        """Desenha blocos em deslizamento e sombras no solo das bombas arremessadas."""
        for blk in self.sliding_blocks:
            bx, by = round(blk["x"]), round(blk["y"])
            rect = pygame.Rect(bx, by, TILE_SIZE, TILE_SIZE)
            pygame.draw.rect(surface, (185, 185, 195), rect)
            pygame.draw.rect(surface, (110, 110, 120), rect, 3)
            pygame.draw.line(
                surface,
                (110, 110, 120),
                (bx, by + TILE_SIZE // 2),
                (bx + TILE_SIZE, by + TILE_SIZE // 2),
                2,
            )
            pygame.draw.line(
                surface,
                (110, 110, 120),
                (bx + TILE_SIZE // 2, by),
                (bx + TILE_SIZE // 2, by + TILE_SIZE // 2),
                2,
            )

        for tb in self.thrown_bombs:
            sx, sy = tb["shadow_pos"]
            shadow = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 110), (8, TILE_SIZE - 14, TILE_SIZE - 16, 10))
            surface.blit(shadow, (sx, sy))

    def draw(
        self,
        surface: pygame.Surface,
        player_rect: pygame.Rect,
        direction: str,
        moving: bool,
        alpha: int = 255,
    ) -> None:
        """Renderiza a montaria Louie, seus emotes e fantasmas de dash."""
        now = pygame.time.get_ticks()
        self.draw_effects(surface)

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
                    midbottom=(
                        player_rect.centerx + LOUIE_DRAW_OFFSET_X,
                        player_rect.bottom + LOUIE_GROUND_OFFSET,
                    )
                )
                surface.blit(vanish[idx], draw_rect)
            return

        if self.is_kicking_anim:
            frames = (
                self.sprites.get(f"throw_kick_{direction}")
                or self.sprites.get("throw_kick")
                or self.sprites.get(direction)
                or self.sprites.get("down", [])
            )
            progress = (now - self.kick_anim_start) / self.kick_anim_duration
            idx = min(int(progress * len(frames)), len(frames) - 1)
        elif self.active_emote in ("win", "sleep", "explode", "breakdance"):
            frames = self.sprites.get(self.active_emote) or self.sprites.get("down", [])
            idx = self.anim_index % len(frames)
        elif moving or self.dashing or self.jumping:
            frames = self.sprites.get(direction) or self.sprites.get("down", [])
            walk_cycle = (0, 1, 2, 1)
            idx = walk_cycle[self.anim_index % len(walk_cycle)] % len(frames)
        else:
            frames = self.sprites.get(f"idle_{direction}") or self.sprites.get(direction, [])
            idle_cycle = (0, 0, 0, 1, 2, 1)
            idx = idle_cycle[self.anim_index % len(idle_cycle)] % len(frames)

        if not frames:
            return

        frame = frames[idx]
        if alpha < 255:
            frame = frame.copy()
            frame.set_alpha(alpha)

        jump_y = -self.get_jump_arc_offset()
        draw_rect = frame.get_rect(
            midbottom=(
                player_rect.centerx + LOUIE_DRAW_OFFSET_X,
                player_rect.bottom + LOUIE_GROUND_OFFSET + jump_y,
            )
        )

        if self.dashing and (now % 35 < 18):
            self.afterimages.append((frame, draw_rect.copy(), now + 160))

        surface.blit(frame, draw_rect)