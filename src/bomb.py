"""Ciclo de vida das bombas, física de chute, voo, reação em cadeia e explosão em cruz."""

import os
import pygame

from src.difficulty import GameRules
from src.settings import (
    BOMB_FUSE_TIME,
    EXPLOSION_DURATION,
    TILE_HARD_WALL,
    TILE_SIZE,
    TILE_SOFT_BLOCK,
)

BOMB_FUSE_MS = BOMB_FUSE_TIME
EXPLOSION_DURATION_MS = EXPLOSION_DURATION
KICK_SPEED_PX = 6

DIRS = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _build_bomb_frames() -> list[pygame.Surface]:
    """Gera 3 quadros animados de bomba comum (fallback procedural)."""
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
    """Gera 3 quadros animados para bombas de detonação remota (fallback procedural)."""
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


def _load_item2_bomb_and_explosion_sprites() -> tuple[
    list[pygame.Surface],
    list[pygame.Surface],
    list[dict[str, pygame.Surface]],
]:
    """Recorta bombas normais, bombas remotas e os 4 estágios da explosão de item2.png."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base_dir, "assets", "sprites", "item2.png")
    if not os.path.exists(path):
        return [], [], []

    sheet = pygame.image.load(path).convert_alpha()
    w, h = sheet.get_size()
    bg_main = sheet.get_at((int(w * 0.5), 4))
    bg_top = sheet.get_at((4, 4))

    def is_bg_color(c: pygame.Color, ref: pygame.Color) -> bool:
        return (
            c.a == 0
            or (abs(c.r - ref.r) <= 10 and abs(c.g - ref.g) <= 10 and abs(c.b - ref.b) <= 10)
            or (c.r > 240 and c.g > 240 and c.b > 240)
        )

    # 1. Bombas no canto superior esquerdo (15 bombas em 5 grupos de 3)
    top_h = max(18, int(h * 0.115))
    top_w = int(w * 0.43)
    visited = set()
    bomb_rects: list[pygame.Rect] = []
    for y in range(0, top_h):
        for x in range(0, top_w):
            if (x, y) in visited or is_bg_color(sheet.get_at((x, y)), bg_top):
                continue
            stack = [(x, y)]
            visited.add((x, y))
            min_x = max_x = x
            min_y = max_y = y
            while stack:
                cx, cy = stack.pop()
                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if (
                        0 <= nx < top_w
                        and 0 <= ny < top_h
                        and (nx, ny) not in visited
                        and not is_bg_color(sheet.get_at((nx, ny)), bg_top)
                    ):
                        visited.add((nx, ny))
                        stack.append((nx, ny))
            rw = max_x - min_x + 1
            rh = max_y - min_y + 1
            if 10 <= rw <= 24 and 10 <= rh <= 24:
                bomb_rects.append(pygame.Rect(min_x, min_y, rw, rh))

    bomb_rects.sort(key=lambda r: r.centerx)

    def slice_bomb_tile(rect: pygame.Rect) -> pygame.Surface:
        canvas = pygame.Surface((16, 16), pygame.SRCALPHA)
        for py in range(rect.top, rect.bottom):
            for px in range(rect.left, rect.right):
                col = sheet.get_at((px, py))
                if not is_bg_color(col, bg_top):
                    dx = 8 - rect.width // 2 + (px - rect.left)
                    dy = 15 - rect.height + (py - rect.top)
                    if 0 <= dx < 16 and 0 <= dy < 16:
                        canvas.set_at((dx, dy), col)
        return pygame.transform.scale(canvas, (TILE_SIZE, TILE_SIZE))

    normal_frames: list[pygame.Surface] = []
    remote_frames: list[pygame.Surface] = []
    if len(bomb_rects) >= 9:
        normal_frames = [slice_bomb_tile(bomb_rects[i]) for i in (0, 1, 2, 1)]
        remote_frames = [slice_bomb_tile(bomb_rects[i]) for i in (6, 7, 8, 7)]

    # 2. 4 estágios da explosão em cruz no quadrante superior direito
    exp_x0 = int(w * 0.34)
    exp_y0 = int(h * 0.10)
    exp_y1 = int(h * 0.62)
    visited_exp = set()
    piece_rects: list[pygame.Rect] = []
    for y in range(exp_y0, exp_y1):
        for x in range(exp_x0, w):
            if (x, y) in visited_exp or is_bg_color(sheet.get_at((x, y)), bg_main):
                continue
            stack = [(x, y)]
            visited_exp.add((x, y))
            min_x = max_x = x
            min_y = max_y = y
            while stack:
                cx, cy = stack.pop()
                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if (
                        exp_x0 <= nx < w
                        and exp_y0 <= ny < exp_y1
                        and (nx, ny) not in visited_exp
                        and not is_bg_color(sheet.get_at((nx, ny)), bg_main)
                    ):
                        visited_exp.add((nx, ny))
                        stack.append((nx, ny))
            rw = max_x - min_x + 1
            rh = max_y - min_y + 1
            if 10 <= rw <= 24 and 10 <= rh <= 24:
                piece_rects.append(pygame.Rect(min_x, min_y, rw, rh))

    # Cada cruz tem 9 peças: 5 na linha horizontal e 5 na vertical compartilhando o centro
    # Ordenando por X, os 4 centros são exatamente os centros das 4 cruzes!
    piece_rects.sort(key=lambda r: (r.centerx, r.centery))
    explosion_stages: list[dict[str, pygame.Surface]] = []

    if len(piece_rects) >= 36:
        # Divide em 4 grupos de 9 peças da esquerda para a direita
        for stage_idx in range(4):
            group = piece_rects[stage_idx * 9 : (stage_idx + 1) * 9]
            # O centro é a peça que fica tanto no meio em X quanto no meio em Y
            by_x = sorted(group, key=lambda r: r.centerx)
            by_y = sorted(group, key=lambda r: r.centery)
            tip_left = by_x[0]
            mid_left = by_x[1]
            tip_right = by_x[-1]
            mid_right = by_x[-2]
            tip_up = by_y[0]
            mid_up = by_y[1]
            tip_down = by_y[-1]
            mid_down = by_y[-2]
            center_candidates = [
                r
                for r in group
                if r not in (tip_left, mid_left, tip_right, mid_right, tip_up, mid_up, tip_down, mid_down)
            ]
            center = center_candidates[0] if center_candidates else by_x[4]

            def slice_fire(rect: pygame.Rect) -> pygame.Surface:
                canvas = pygame.Surface((16, 16), pygame.SRCALPHA)
                for py in range(rect.top, rect.bottom):
                    for px in range(rect.left, rect.right):
                        col = sheet.get_at((px, py))
                        if not is_bg_color(col, bg_main):
                            dx = 8 - rect.width // 2 + (px - rect.left)
                            dy = 8 - rect.height // 2 + (py - rect.top)
                            if 0 <= dx < 16 and 0 <= dy < 16:
                                canvas.set_at((dx, dy), col)
                return pygame.transform.scale(canvas, (TILE_SIZE, TILE_SIZE))

            explosion_stages.append(
                {
                    "center": slice_fire(center),
                    "mid_left": slice_fire(mid_left),
                    "mid_right": slice_fire(mid_right),
                    "mid_up": slice_fire(mid_up),
                    "mid_down": slice_fire(mid_down),
                    "tip_left": slice_fire(tip_left),
                    "tip_right": slice_fire(tip_right),
                    "tip_up": slice_fire(tip_up),
                    "tip_down": slice_fire(tip_down),
                }
            )

    return normal_frames, remote_frames, explosion_stages


class Bomb:
    """Representa uma bomba ativa, seu estado de deslize/voo e os raios da explosão."""

    _normal_frames: list[pygame.Surface] = []
    _remote_frames: list[pygame.Surface] = []
    _explosion_stages: list[dict[str, pygame.Surface]] = []
    _sprites_loaded: bool = False

    def __init__(
        self,
        col: int,
        row: int,
        fire_range: int,
        remote: bool = False,
        rules: GameRules | None = None,
    ) -> None:
        if not Bomb._sprites_loaded:
            Bomb._sprites_loaded = True
            norm, rem, exp = _load_item2_bomb_and_explosion_sprites()
            Bomb._normal_frames = norm if norm else _build_bomb_frames()
            Bomb._remote_frames = rem if rem else _build_remote_bomb_frames()
            Bomb._explosion_stages = exp

        self.col = col
        self.row = row
        self.fire_range = fire_range
        self.remote = remote
        self.rules = rules

        self.rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.solid = False
        self.airborne = False

        self.placed_at = pygame.time.get_ticks()
        self.exploding = False
        self.explosion_start = 0
        self.finished = False

        self.kick_dir: tuple[int, int] = (0, 0)
        # (tc, tr, is_center, is_tip, direction_name)
        self.blast_cells: list[tuple[int, int, bool, bool, str]] = []
        self.explosion_rects: list[pygame.Rect] = []

    @property
    def tile_rect(self) -> pygame.Rect:
        """Retorna o retângulo atual da bomba para verificações de colisão e solidez."""
        return self.rect

    @property
    def explosion_tiles(self) -> list[tuple[int, int]]:
        """Retorna as coordenadas (col, row) atingidas pela explosão ativa."""
        if not self.exploding:
            return []
        return [(tc, tr) for tc, tr, _, _, _ in self.blast_cells]

    def kick(self, dx: int, dy: int) -> None:
        """Inicia o deslizamento contínuo da bomba na direção cardinal chutada."""
        if not self.exploding and not self.airborne and (dx != 0 or dy != 0):
            self.kick_dir = (dx, dy)

    def start_kick(self, dx: int, dy: int) -> None:
        """Alias de compatibilidade para iniciar o deslizamento de chute."""
        self.kick(dx, dy)

    def _update_kick_movement(
        self,
        level,
        bombs: list["Bomb"],
        enemies: list,
    ) -> None:
        """Desloca a bomba chutada até encontrar parede, bloco, inimigo ou outra bomba."""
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
                if (
                    other is not self
                    and not other.exploding
                    and not other.airborne
                    and other.rect.colliderect(next_rect)
                ):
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
        """Dispara imediatamente a explosão em cruz, quebrando blocos e encadeando bombas."""
        if self.exploding:
            return

        self.exploding = True
        self.airborne = False
        self.kick_dir = (0, 0)
        self.explosion_start = pygame.time.get_ticks()

        self.col = self.rect.centerx // TILE_SIZE
        self.row = self.rect.centery // TILE_SIZE
        self.rect.topleft = (self.col * TILE_SIZE, self.row * TILE_SIZE)

        self.blast_cells = [(self.col, self.row, True, False, "center")]
        self.explosion_rects = [self.rect.inflate(-6, -6)]

        from src.powerup import PowerUp

        for dir_name, (dc, dr) in DIRS.items():
            for step in range(1, self.fire_range + 1):
                tc = self.col + dc * step
                tr = self.row + dr * step

                if not (0 <= tr < level.rows and 0 <= tc < level.cols):
                    break

                tile = level.grid[tr][tc]
                if tile == TILE_HARD_WALL:
                    break

                if tile == TILE_SOFT_BLOCK:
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
                        and not other.airborne
                        and other.col == tc
                        and other.row == tr
                    ):
                        other.detonate(level, bombs, powerups)

                is_tip = step == self.fire_range
                cell_rect = pygame.Rect(tc * TILE_SIZE, tr * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                self.blast_cells.append((tc, tr, False, is_tip, dir_name))
                self.explosion_rects.append(cell_rect.inflate(-6, -6))

    def update(
        self,
        level,
        bombs: list["Bomb"],
        powerups: list,
        enemies: list,
        dt_ms: int = 0,
    ) -> None:
        """Atualiza o fusível, o deslocamento por chute ou o encerramento da explosão."""
        now = pygame.time.get_ticks()

        if not self.exploding:
            if self.airborne:
                self.placed_at += dt_ms
                return
            self._update_kick_movement(level, bombs, enemies)
            if not self.remote and now - self.placed_at >= BOMB_FUSE_MS:
                self.detonate(level, bombs, powerups)
        else:
            if now - self.explosion_start >= EXPLOSION_DURATION_MS:
                self.finished = True

    def draw(self, surface: pygame.Surface) -> None:
        """Desenha o sprite animado da bomba ou os raios da explosão em cruz de item2.png."""
        now = pygame.time.get_ticks()

        if not self.exploding:
            frames = Bomb._remote_frames if self.remote else Bomb._normal_frames
            elapsed = now - self.placed_at
            speed_div = 90 if (not self.remote and elapsed > BOMB_FUSE_MS - 800) else 180
            idx = (now // speed_div) % len(frames)
            surface.blit(frames[idx], self.rect)
            return

        progress = min(0.999, (now - self.explosion_start) / EXPLOSION_DURATION_MS)

        # Renderização com os sprites recortados de item2.png
        if Bomb._explosion_stages:
            # Ciclo clássico: expande até o pico (0) e retrai até o estágio final (3)
            stage_seq = (2, 1, 0, 0, 1, 2, 3)
            stage_idx = stage_seq[int(progress * len(stage_seq))]
            stage = Bomb._explosion_stages[stage_idx]

            for tc, tr, is_center, is_tip, dir_name in self.blast_cells:
                dest = (tc * TILE_SIZE, tr * TILE_SIZE)
                if is_center or dir_name == "center":
                    sprite = stage["center"]
                elif is_tip:
                    sprite = stage.get(f"tip_{dir_name}", stage["center"])
                else:
                    sprite = stage.get(f"mid_{dir_name}", stage["center"])
                surface.blit(sprite, dest)
            return

        # Fallback procedural caso item2.png não esteja presente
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

        for tc, tr, is_center, is_tip, dir_name in self.blast_cells:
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
            elif dir_name in ("left", "right"):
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