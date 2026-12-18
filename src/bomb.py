"""Gerenciamento de bombas, física de chute/arremesso/quique, detonação e fogo."""

from collections import deque
import os
import random
import pygame

from src.difficulty import GameRules
from src.settings import FPS, TILE_SIZE

BOMB_FUSE_MS = 2600
EXPLOSION_DURATION_MS = 480
KICK_SPEED_PX = 6
THROW_DURATION_MS = 340
THROW_ARC_PX = 72
BOUNCE_DURATION_MS = 135
BOUNCE_ARC_PX = 34
MAX_BOUNCE_HOPS = 24
MAX_P_BOMB_RANGE = 9
DEFAULT_DT_MS = int(1000 / FPS)

DIRS: dict[str, tuple[int, int]] = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _build_fallback_bomb_frames(
    body_color: tuple[int, int, int],
    highlight_color: tuple[int, int, int],
) -> list[pygame.Surface]:
    """Gera quadros simples caso a spritesheet item2.png não seja encontrada."""
    frames: list[pygame.Surface] = []
    radii = [int(TILE_SIZE * 0.36), int(TILE_SIZE * 0.40), int(TILE_SIZE * 0.34)]
    cx, cy = TILE_SIZE // 2, TILE_SIZE // 2 + 2

    for radius in radii:
        surf = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        pygame.draw.circle(surf, (10, 10, 18), (cx, cy), radius + 2)
        pygame.draw.circle(surf, body_color, (cx, cy), radius)
        pygame.draw.circle(surf, highlight_color, (cx - 2, cy - 2), radius - 3)
        frames.append(surf)
    return frames


def _has_visible_pixels(frames: list[pygame.Surface]) -> bool:
    """Confere se há ao menos um quadro com pixels visíveis (alfa > 0)."""
    if not frames:
        return False
    for frame in frames:
        if frame.get_width() > 0 and frame.get_height() > 0:
            if frame.get_bounding_rect().w > 0:
                return True
    return False


def _is_bg_color(
    rgb: tuple[int, int, int],
    bg_rgb: tuple[int, int, int],
    tolerance: int = 10,
) -> bool:
    """Verifica se o pixel pertence à cor de fundo da spritesheet."""
    return (
        abs(rgb[0] - bg_rgb[0]) <= tolerance
        and abs(rgb[1] - bg_rgb[1]) <= tolerance
        and abs(rgb[2] - bg_rgb[2]) <= tolerance
    )


def _find_sprite_blobs(
    sheet: pygame.Surface,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    bg_rgb: tuple[int, int, int],
    min_w: int = 10,
    min_h: int = 10,
    tolerance: int = 10,
) -> list[pygame.Rect]:
    """Encontra os retângulos exatos de cada sprite isolado dentro de uma região."""
    visited: set[tuple[int, int]] = set()
    blobs: list[pygame.Rect] = []

    for y in range(y0, y1):
        for x in range(x0, x1):
            if (x, y) in visited:
                continue
            if _is_bg_color(sheet.get_at((x, y))[:3], bg_rgb, tolerance):
                continue

            queue = deque([(x, y)])
            visited.add((x, y))
            min_x = max_x = x
            min_y = max_y = y

            while queue:
                cx, cy = queue.popleft()
                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy

                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if x0 <= nx < x1 and y0 <= ny < y1 and (nx, ny) not in visited:
                        if not _is_bg_color(sheet.get_at((nx, ny))[:3], bg_rgb, tolerance):
                            visited.add((nx, ny))
                            queue.append((nx, ny))

            bw = max_x - min_x + 1
            bh = max_y - min_y + 1
            if bw >= min_w and bh >= min_h:
                blobs.append(pygame.Rect(min_x, min_y, bw, bh))

    blobs.sort(key=lambda r: r.x)
    return blobs


def _build_jelly_bomb_frames() -> list[pygame.Surface]:
    """Gera 3 quadros animados da Jelly Bomb (corpo de gelatina azul translúcida com pavio)."""
    frames: list[pygame.Surface] = []
    shapes = [(0.38, 0.36), (0.42, 0.32), (0.34, 0.40)]
    cx, cy = TILE_SIZE // 2, TILE_SIZE // 2 + 3

    for rx_ratio, ry_ratio in shapes:
        surf = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        rx = int(TILE_SIZE * rx_ratio)
        ry = int(TILE_SIZE * ry_ratio)
        body = pygame.Rect(cx - rx, cy - ry, rx * 2, ry * 2)
        pygame.draw.ellipse(surf, (12, 28, 64), body.inflate(4, 4))
        pygame.draw.ellipse(surf, (36, 168, 245), body)
        pygame.draw.ellipse(surf, (130, 232, 255), body.inflate(-6, -6))
        # Pavio e faísca no topo
        pygame.draw.line(surf, (230, 210, 160), (cx, body.top), (cx + 4, body.top - 5), 2)
        pygame.draw.circle(surf, (255, 215, 60), (cx + 5, body.top - 6), 3)
        frames.append(surf)
    return frames


def _find_sprite_file(candidates: tuple[str, ...]) -> str | None:
    """Procura o primeiro arquivo existente em assets/sprites, assets ou na raiz."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    search_dirs = [
        os.path.join(base_dir, "assets", "sprites"),
        os.path.join(base_dir, "assets"),
        base_dir,
    ]
    for folder in search_dirs:
        for name in candidates:
            candidate = os.path.join(folder, name)
            if os.path.exists(candidate):
                return candidate
    return None


def _load_item2_bomb_sets() -> dict[str, list[pygame.Surface]]:
    """Extrai os 3 quadros de cada tipo de bomba da barra superior de item2.png."""
    sheet_path = _find_sprite_file((
        "item2.png",
        "itens2.png",
        "SNES - Super Bomberman 3 - Miscellaneous - Items & Effects.png",
    ))

    fallback_normal = _build_fallback_bomb_frames((22, 34, 78), (44, 68, 138))
    fallback_power = _build_fallback_bomb_frames((210, 65, 25), (255, 145, 50))
    fallback_remote = _build_fallback_bomb_frames((175, 35, 95), (230, 75, 140))
    fallback_jelly = _build_jelly_bomb_frames()

    if sheet_path is None:
        return {
            "normal": fallback_normal,
            "power": fallback_power,
            "remote": fallback_remote,
            "piercing": fallback_normal,
            "jelly": fallback_jelly,
        }

    raw_sheet = pygame.image.load(sheet_path).convert()
    w, h = raw_sheet.get_size()
    bg_rgb = raw_sheet.get_at((2, 2))[:3]

    strip_bottom = min(22, h)
    for y in range(12, min(28, h)):
        dark_px = sum(
            1 for x in range(2, min(250, w)) if sum(raw_sheet.get_at((x, y))[:3]) < 60
        )
        if dark_px >= 180:
            strip_bottom = y
            break

    blobs = _find_sprite_blobs(
        raw_sheet,
        x0=1,
        y0=1,
        x1=min(310, w),
        y1=strip_bottom,
        bg_rgb=bg_rgb,
        min_w=9,
        min_h=9,
    )

    all_frames: list[pygame.Surface] = []
    for rect in blobs[:15]:
        cell = pygame.Surface((18, 18), pygame.SRCALPHA)
        dst_x = max(0, (18 - rect.width) // 2)
        dst_y = max(0, 17 - rect.height)
        for yy in range(rect.height):
            for xx in range(rect.width):
                r, g, b, _ = raw_sheet.get_at((rect.x + xx, rect.y + yy))
                if not _is_bg_color((r, g, b), bg_rgb):
                    cell.set_at((dst_x + xx, dst_y + yy), (r, g, b, 255))
        all_frames.append(pygame.transform.scale(cell, (TILE_SIZE, TILE_SIZE)))

    normal = all_frames[0:3] if _has_visible_pixels(all_frames[0:3]) else fallback_normal
    power = all_frames[3:6] if _has_visible_pixels(all_frames[3:6]) else fallback_power
    remote = all_frames[6:9] if _has_visible_pixels(all_frames[6:9]) else fallback_remote
    piercing = all_frames[9:12] if _has_visible_pixels(all_frames[9:12]) else normal
    jelly = all_frames[12:15] if _has_visible_pixels(all_frames[12:15]) else fallback_jelly

    return {
        "normal": normal,
        "power": power,
        "remote": remote,
        "piercing": piercing,
        "jelly": jelly,
    }


def _slice_sb5_tile(
    sheet: pygame.Surface,
    x: int,
    y: int,
    size: int = 16,
) -> pygame.Surface:
    """Recorta um tile 16x16 da explosão do Super Bomberman 5 e redimensiona para TILE_SIZE."""
    w, h = sheet.get_size()
    sx = max(0, min(x, w - size))
    sy = max(0, min(y, h - size))
    raw = sheet.subsurface(pygame.Rect(sx, sy, size, size)).copy()
    return pygame.transform.scale(raw, (TILE_SIZE, TILE_SIZE))


def _load_sb5_explosion_stages() -> list[dict[str, pygame.Surface]]:
    """Extrai os 4 estágios da cruz de explosão da spritesheet do Super Bomberman 5."""
    sheet_path = _find_sprite_file((
        "sb5_bombs.png",
        "SNES - Super Bomberman 5 (JPN) - Miscellaneous - Bombs and Explosions.png",
    ))
    if sheet_path is None:
        return []

    raw_sheet = pygame.image.load(sheet_path).convert()
    w, h = raw_sheet.get_size()
    bg_rgb = raw_sheet.get_at((w - 2, 2))[:3]
    raw_sheet.set_colorkey(bg_rgb)

    crosses = _find_sprite_blobs(
        raw_sheet,
        x0=0,
        y0=30,
        x1=w,
        y1=int(h * 0.82),
        bg_rgb=bg_rgb,
        min_w=55,
        min_h=55,
        tolerance=14,
    )

    if len(crosses) < 4:
        return []

    mid_y = (min(r.centery for r in crosses) + max(r.centery for r in crosses)) // 2
    top_row = sorted([r for r in crosses if r.centery < mid_y], key=lambda r: r.centerx)
    bot_row = sorted([r for r in crosses if r.centery >= mid_y], key=lambda r: r.centerx)
    ordered_crosses = (top_row + bot_row)[:4]

    stages: list[dict[str, pygame.Surface]] = []
    for rect in ordered_crosses:
        cx, cy = rect.center
        half = 8

        stages.append({
            "center": _slice_sb5_tile(raw_sheet, cx - half, cy - half),
            "left_tip": _slice_sb5_tile(raw_sheet, rect.left, cy - half),
            "left_mid": _slice_sb5_tile(raw_sheet, max(rect.left, cx - 24), cy - half),
            "right_tip": _slice_sb5_tile(raw_sheet, rect.right - 16, cy - half),
            "right_mid": _slice_sb5_tile(raw_sheet, min(rect.right - 16, cx + 8), cy - half),
            "up_tip": _slice_sb5_tile(raw_sheet, cx - half, rect.top),
            "up_mid": _slice_sb5_tile(raw_sheet, cx - half, max(rect.top, cy - 24)),
            "down_tip": _slice_sb5_tile(raw_sheet, cx - half, rect.bottom - 16),
            "down_mid": _slice_sb5_tile(raw_sheet, cx - half, min(rect.bottom - 16, cy + 8)),
        })

    return stages


def _build_flight_shadow() -> pygame.Surface:
    """Cria a sombra projetada no chão enquanto uma bomba está no ar."""
    shadow = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 110), (8, TILE_SIZE - 14, TILE_SIZE - 16, 10))
    return shadow


class Bomb:
    """Representa uma bomba ativa, seu deslocamento por chute/arremesso/quique e explosão."""

    _normal_frames: list[pygame.Surface] = []
    _power_frames: list[pygame.Surface] = []
    _remote_frames: list[pygame.Surface] = []
    _piercing_frames: list[pygame.Surface] = []
    _jelly_frames: list[pygame.Surface] = []
    _explosion_stages: list[dict[str, pygame.Surface]] = []
    _assets_loaded: bool = False
    _flight_shadow: pygame.Surface | None = None

    @classmethod
    def preload_assets(cls) -> None:
        """Pré-carrega todas as sprites de bombas e explosões para evitar engasgo na 1ª bomba."""
        if cls._assets_loaded:
            return
        cls._assets_loaded = True

        bomb_sets = _load_item2_bomb_sets()
        cls._normal_frames = bomb_sets["normal"]
        cls._power_frames = bomb_sets["power"]
        cls._remote_frames = bomb_sets["remote"]
        cls._piercing_frames = bomb_sets["piercing"]
        cls._jelly_frames = bomb_sets["jelly"]
        cls._explosion_stages = _load_sb5_explosion_stages()
        cls._flight_shadow = _build_flight_shadow()

    def __init__(
        self,
        col: int,
        row: int,
        fire_range: int,
        remote: bool = False,
        piercing: bool = False,
        rules: GameRules | None = None,
        jelly: bool = False,
        power_bomb: bool = False,
        owner: object | None = None,
    ) -> None:
        if not Bomb._assets_loaded:
            Bomb.preload_assets()

        self.col = col
        self.row = row
        self.owner = owner
        self.power_bomb = power_bomb
        # P-Bomb sai sempre no alcance máximo, enquanto as demais respeitam o fire_range atual
        self.fire_range = max(fire_range, MAX_P_BOMB_RANGE) if power_bomb else fire_range

        # Garante exclusividade mútua entre Bomba Perfurante e Bomba Relógio
        self.piercing = piercing and not power_bomb
        self.remote = remote and not piercing and not power_bomb
        self.jelly = jelly and not (self.power_bomb or self.piercing or self.remote)
        self.rules = rules

        self.rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.solid = False

        self.placed_at = pygame.time.get_ticks()
        self.exploding = False
        self.explosion_start = 0
        self.finished = False

        self.kick_dir: tuple[int, int] = (0, 0)

        # Estado de arremesso e quiques consecutivos (com wraparound fora da borda)
        self.in_flight: bool = False
        self.airborne_since: int = 0
        self.flight_start: int = 0
        self.flight_duration: int = THROW_DURATION_MS
        self.flight_from: tuple[int, int] = (0, 0)
        self.flight_to: tuple[int, int] = (0, 0)
        self.flight_dir: tuple[int, int] = (0, 0)
        self.flight_arc_px: int = THROW_ARC_PX
        self.flight_steps: int = 1
        self._is_bouncing: bool = False
        self._bounce_count: int = 0
        self._jelly_bounces_left: int = 0
        self.flight_pos: tuple[int, int] | None = None
        self.flight_ground: tuple[int, int] | None = None

        self.blast_cells: list[tuple[int, int, bool, bool, str]] = []
        self.explosion_rects: list[pygame.Rect] = []

    @property
    def tile_rect(self) -> pygame.Rect:
        """Retângulo de colisão da bomba na grade da arena."""
        return self.rect

    @property
    def explosion_tiles(self) -> list[tuple[int, int]]:
        """Retorna as coordenadas (col, row) das chamas ativas desta bomba."""
        if not self.exploding:
            return []
        return [(tc, tr) for tc, tr, _, _, _ in self.blast_cells]

    def kick(self, dx: int, dy: int) -> None:
        """Inicia o deslizamento da bomba na direção em que foi chutada."""
        if not self.exploding and (dx != 0 or dy != 0):
            self.kick_dir = (dx, dy)

    def start_kick(self, dx: int, dy: int) -> None:
        """Alias de compatibilidade para iniciar o chute da bomba."""
        self.kick(dx, dy)

    def _update_kick_movement(
        self,
        level,
        bombs: list["Bomb"],
        enemies: list,
    ) -> None:
        """Move a bomba chutada até colidir com parede, outra bomba ou inimigo."""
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
                    and not other.in_flight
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
            if self.jelly:
                # Jelly Bomb rebate invertendo o sentido (vai e volta) se o caminho oposto estiver livre
                rev_dx, rev_dy = -dx, -dy
                if level.is_walkable(self.col + rev_dx, self.row + rev_dy):
                    self.kick_dir = (rev_dx, rev_dy)
            else:
                self.kick_dir = (0, 0)
        else:
            self.rect = next_rect
            self.col = self.rect.centerx // TILE_SIZE
            self.row = self.rect.centery // TILE_SIZE

    def start_throw(
        self,
        dest_col: int,
        dest_row: int,
        dx: int,
        dy: int,
        duration_ms: int = THROW_DURATION_MS,
    ) -> bool:
        """Inicia o arremesso parabólico para frente (saindo da borda e entrando do outro lado)."""
        if self.exploding or self.in_flight:
            return False
        self.col = self.rect.centerx // TILE_SIZE
        self.row = self.rect.centery // TILE_SIZE
        self.rect.topleft = (self.col * TILE_SIZE, self.row * TILE_SIZE)

        # Calcula os passos reais para frente mesmo que dest_col/dest_row já venham com wrap
        if dx > 0:
            steps = dest_col - self.col if dest_col > self.col else dest_col + 15 - self.col
        elif dx < 0:
            steps = self.col - dest_col if dest_col < self.col else self.col + 15 - dest_col
        elif dy > 0:
            steps = dest_row - self.row if dest_row > self.row else dest_row + 13 - self.row
        elif dy < 0:
            steps = self.row - dest_row if dest_row < self.row else self.row + 13 - dest_row
        else:
            steps = 3

        now = pygame.time.get_ticks()
        self.in_flight = True
        self.solid = False
        self.kick_dir = (0, 0)
        # Guarda o instante inicial do voo para congelar o pavio até estabilizar no chão
        self.airborne_since = now
        self.flight_start = now
        self.flight_duration = max(1, duration_ms)
        self.flight_from = (self.col * TILE_SIZE, self.row * TILE_SIZE)
        self.flight_to = (dest_col * TILE_SIZE, dest_row * TILE_SIZE)
        self.flight_dir = (dx, dy)
        self.flight_steps = max(1, steps)
        self.flight_arc_px = THROW_ARC_PX
        self._is_bouncing = False
        self._bounce_count = 0
        self._jelly_bounces_left = random.randint(2, 3) if self.jelly else 0
        self.flight_pos = self.flight_from
        self.flight_ground = self.flight_from
        return True

    def _start_bounce_hop(
        self,
        from_col: int,
        from_row: int,
        dx: int,
        dy: int,
        now: int,
    ) -> None:
        """Inicia um quique curto de 1 tile na direção do impacto (com wraparound)."""
        self.in_flight = True
        self.solid = False
        self.flight_start = now
        self.flight_duration = BOUNCE_DURATION_MS
        self.flight_from = (from_col * TILE_SIZE, from_row * TILE_SIZE)
        self.flight_to = ((from_col + dx) * TILE_SIZE, (from_row + dy) * TILE_SIZE)
        self.flight_dir = (dx, dy)
        self.flight_steps = 1
        self.flight_arc_px = BOUNCE_ARC_PX
        self._is_bouncing = True
        self._bounce_count += 1
        self.flight_pos = self.flight_from
        self.flight_ground = self.flight_from

    def _is_landing_free(self, level, bombs: list["Bomb"], col: int, row: int) -> bool:
        """Verifica se a célula de pouso está livre de paredes, blocos e outras bombas."""
        if not (0 <= row < level.rows and 0 <= col < level.cols):
            return False
        if level.grid[row][col] != 0:
            return False
        for other in bombs:
            if (
                other is not self
                and not other.exploding
                and not other.in_flight
                and (other.col, other.row) == (col, row)
            ):
                return False
        return True

    def _update_flight(self, level, bombs: list["Bomb"]) -> None:
        """Atualiza o voo parabólico para frente, atravessando as bordas da arena."""
        now = pygame.time.get_ticks()
        progress = min(1.0, (now - self.flight_start) / self.flight_duration)

        arena_w = level.cols * TILE_SIZE
        arena_h = level.rows * TILE_SIZE
        dx, dy = self.flight_dir

        if self._is_bouncing:
            # Quique de 1 tile exato na direção (dx, dy)
            raw_x = self.flight_from[0] + dx * TILE_SIZE * progress
            raw_y = self.flight_from[1] + dy * TILE_SIZE * progress
        else:
            # Arremesso inicial: calcula os passos exatos usando as dimensões reais da fase
            start_col = self.flight_from[0] // TILE_SIZE
            start_row = self.flight_from[1] // TILE_SIZE
            dest_col = (self.flight_to[0] // TILE_SIZE) % level.cols
            dest_row = (self.flight_to[1] // TILE_SIZE) % level.rows

            if dx > 0:
                steps = (dest_col - start_col) % level.cols or 3
            elif dx < 0:
                steps = (start_col - dest_col) % level.cols or 3
            elif dy > 0:
                steps = (dest_row - start_row) % level.rows or 3
            elif dy < 0:
                steps = (start_row - dest_row) % level.rows or 3
            else:
                steps = self.flight_steps

            raw_x = self.flight_from[0] + dx * steps * TILE_SIZE * progress
            raw_y = self.flight_from[1] + dy * steps * TILE_SIZE * progress

        # Wraparound contínuo: sai pela borda da arena e entra quicando pelo outro lado
        cur_x = raw_x % arena_w
        cur_y = raw_y % arena_h
        arc = int(self.flight_arc_px * (1.0 - (2.0 * progress - 1.0) ** 2))

        self.flight_ground = (round(cur_x), round(cur_y))
        self.flight_pos = (round(cur_x), round(cur_y) - arc)

        if progress >= 1.0:
            land_col = round(cur_x / TILE_SIZE) % level.cols
            land_row = round(cur_y / TILE_SIZE) % level.rows
            self._handle_touchdown(level, bombs, land_col, land_row, now)

    def _handle_touchdown(
        self,
        level,
        bombs: list["Bomb"],
        land_col: int,
        land_row: int,
        now: int,
    ) -> None:
        """Decide se a bomba pousa no tile ou continua quicando para o próximo."""
        dx, dy = self.flight_dir
        tile_free = self._is_landing_free(level, bombs, land_col, land_row)

        # Jelly Bomb continua quicando em direções aleatórias mesmo após achar piso livre
        if tile_free and self._jelly_bounces_left > 0 and self._bounce_count < MAX_BOUNCE_HOPS:
            self._jelly_bounces_left -= 1
            ndir = random.choice(list(DIRS.values()))
            self._start_bounce_hop(land_col, land_row, ndir[0], ndir[1], now)
            return

        # Se caiu em parede, bloco, outra bomba ou borda ocupada: quica para o próximo tile
        if not tile_free and self._bounce_count < MAX_BOUNCE_HOPS:
            next_dx, next_dy = dx, dy
            if self.jelly:
                next_dx, next_dy = random.choice(list(DIRS.values()))
            self._start_bounce_hop(land_col, land_row, next_dx, next_dy, now)
            return

        # Caso extremo (arena totalmente lotada): busca o piso livre mais próximo
        if not tile_free:
            for _ in range(max(level.cols, level.rows)):
                land_col = (land_col + dx) % level.cols
                land_row = (land_row + dy) % level.rows
                if self._is_landing_free(level, bombs, land_col, land_row):
                    break

        self.in_flight = False
        self._is_bouncing = False
        self.col, self.row = land_col, land_row
        self.rect.topleft = (land_col * TILE_SIZE, land_row * TILE_SIZE)
        self.flight_pos = None
        self.flight_ground = None
        # Compensa todo o tempo em que a bomba ficou no ar/quicando
        self.placed_at += now - self.airborne_since
        self.airborne_since = 0
        self.solid = False

    def _touches_active_fire(self, bombs: list["Bomb"]) -> bool:
        """Verifica se esta bomba entrou em contato com alguma chama já ativa."""
        for other in bombs:
            if other is not self and other.exploding:
                for fc, fr in other.explosion_tiles:
                    if (fc, fr) == (self.col, self.row):
                        return True
        return False

    def detonate(self, level, bombs: list["Bomb"], powerups: list) -> None:
        """Dispara a explosão em cruz, quebra blocos e encadeia bombas vizinhas."""
        if self.exploding or self.in_flight:
            return

        now = pygame.time.get_ticks()
        self.exploding = True
        self.kick_dir = (0, 0)
        self.explosion_start = now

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
                if tile == 1:  # TILE_HARD_WALL
                    break

                # Destrói apenas itens que já estavam revelados antes desta explosão
                for p in powerups:
                    if (
                        not p.collected
                        and not p.destroyed
                        and p.col == tc
                        and p.row == tr
                        and (now - getattr(p, "spawn_ms", 0)) > EXPLOSION_DURATION_MS
                    ):
                        p.trigger_destroy()

                if tile == 2:  # TILE_SOFT_BLOCK
                    level.destroy_block(tc, tr)
                    drop_chance = self.rules.powerup_drop_chance if self.rules else 0.35
                    if (tc, tr) != level.exit_pos and pygame.time.get_ticks() % 100 < int(
                        drop_chance * 100
                    ):
                        powerups.append(PowerUp(tc, tr, rules=self.rules))

                    is_tip = step == self.fire_range or not self.piercing
                    cell_rect = pygame.Rect(tc * TILE_SIZE, tr * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                    self.blast_cells.append((tc, tr, False, is_tip, dir_name))
                    self.explosion_rects.append(cell_rect.inflate(-6, -6))

                    if not self.piercing:
                        break
                    continue

                # Outra bomba no caminho: ela explode e BARRA o fogo desta direção.
                # O tile dela não entra aqui, pois o centro da explosão dela já o cobre.
                blocking_bomb = next(
                    (
                        other
                        for other in bombs
                        if other is not self
                        and not other.exploding
                        and not other.in_flight
                        and (other.col, other.row) == (tc, tr)
                    ),
                    None,
                )
                if blocking_bomb is not None:
                    blocking_bomb.detonate(level, bombs, powerups)
                    break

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
        dt_ms: int = DEFAULT_DT_MS,
    ) -> None:
        """Atualiza o pavio, movimento de chute/voo/quique, detonação em cadeia e fogo."""
        now = pygame.time.get_ticks()

        if self.in_flight:
            self._update_flight(level, bombs)
            if not self.in_flight and self._touches_active_fire(bombs):
                self.detonate(level, bombs, powerups)
            return

        if not self.exploding:
            self._update_kick_movement(level, bombs, enemies)
            if self._touches_active_fire(bombs):
                self.detonate(level, bombs, powerups)
                return
            if not self.remote and now - self.placed_at >= BOMB_FUSE_MS:
                self.detonate(level, bombs, powerups)
        else:
            if now - self.explosion_start >= EXPLOSION_DURATION_MS:
                self.finished = True

    def draw(self, surface: pygame.Surface) -> None:
        """Renderiza o sprite animado da bomba (inclusive no ar/quicando) ou a explosão."""
        now = pygame.time.get_ticks()

        if not self.exploding:
            if self.power_bomb:
                frames = Bomb._power_frames
            elif self.piercing:
                frames = Bomb._piercing_frames
            elif self.remote:
                frames = Bomb._remote_frames
            elif self.jelly:
                frames = Bomb._jelly_frames
            else:
                frames = Bomb._normal_frames

            if not frames:
                frames = _build_fallback_bomb_frames((22, 34, 78), (44, 68, 138))

            pulse_cycle = (0, 1, 2, 1)
            clock_now = self.airborne_since if self.in_flight else now
            elapsed = clock_now - self.placed_at
            speed_div = 95 if (not self.remote and elapsed > BOMB_FUSE_MS - 800) else 170
            idx = pulse_cycle[(now // speed_div) % len(pulse_cycle)] % len(frames)

            if self.in_flight and self.flight_pos is not None and self.flight_ground is not None:
                if Bomb._flight_shadow is not None:
                    surface.blit(Bomb._flight_shadow, self.flight_ground)
                surface.blit(frames[idx], self.flight_pos)
            else:
                surface.blit(frames[idx], self.rect)
            return

        progress = min(0.999, (now - self.explosion_start) / EXPLOSION_DURATION_MS)

        # Renderiza os 4 estágios da explosão do Super Bomberman 5 (sb5_bombs.png)
        if Bomb._explosion_stages:
            anim_order = (0, 1, 2, 3, 2, 1, 0)
            stage_idx = anim_order[int(progress * len(anim_order))] % len(Bomb._explosion_stages)
            stage_tiles = Bomb._explosion_stages[stage_idx]

            for tc, tr, is_center, is_tip, dir_name in self.blast_cells:
                base_rect = pygame.Rect(tc * TILE_SIZE, tr * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                if is_center or dir_name == "center":
                    sprite = stage_tiles["center"]
                else:
                    suffix = "tip" if is_tip else "mid"
                    sprite = stage_tiles[f"{dir_name}_{suffix}"]
                surface.blit(sprite, base_rect)
            return

        # Fallback vetorial caso sb5_bombs.png não seja encontrado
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

            if is_center or dir_name == "center":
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