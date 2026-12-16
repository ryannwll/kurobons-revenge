"""Entidades de power-up, filtragem do catálogo por regras e aplicação de efeitos."""

import os
import random
from dataclasses import dataclass
import pygame

from src.difficulty import GameRules
from src.settings import TILE_SIZE

ITEM_STRIDE = 17
ITEM_ICON_SIZE = 16

# ---------------------------------------------------------------------------
# Ícones do item2.png (Super Bomberman 3)
# Coordenadas exatas da moldura vermelha 16x16 (miolo 14x14 em x+1, y+1).
# ---------------------------------------------------------------------------
_ICON_P_BOMB = (107, 86)        # bomba com a letra P (power_bomb)
_ICON_JELLY_BOMB = (166, 86)    # gota de gelatina azul-acinzentada (jelly_bomb)
_ICON_PIERCING_BOMB = (186, 86) # bomba com espinhos (piercing_bomb)

ITEM2_ICON_RECTS: dict[str, tuple[int, int]] = {
    "power_bomb": _ICON_P_BOMB,
    "jelly_bomb": _ICON_JELLY_BOMB,
    "piercing_bomb": _ICON_PIERCING_BOMB,
}

# Cores de fundo dentro da moldura do item2.png (viram transparentes)
ITEM2_KEY_COLORS = frozenset({(112, 136, 88), (48, 160, 88)})

# Coordenadas (col, row_vermelho, row_azul) na grade 16x16 do Super Bomberman 4
SB4_GRID_POS: dict[str, tuple[int, int, int]] = {
    "power_glove": (3, 1, 5),  # Luva azul de agarrar/arremessar
    "boxing_glove": (3, 0, 4), # Luva vermelha de socar
}

# Estilo padrão da moldura dos itens (amostrado da itens.png; estes são reserva)
DEFAULT_FRAME_BORDER_A = (109, 36, 182)
DEFAULT_FRAME_BORDER_B = (182, 145, 255)
DEFAULT_FRAME_BG = (109, 145, 255)

OG_ALLOWED_ITEMS = frozenset({
    "bomb_kick",
    "bomb_pass",
    "wall_pass",
    "remote_bomb",
    "piercing_bomb",
    "line_bomb",
    "heart",
    "invincible",
    "extra_life",
})

OG_PLUS_ALLOWED_ITEMS = frozenset({
    "bomb_kick",
    "bomb_pass",
    "wall_pass",
    "heart",
    "invincible",
})


@dataclass(frozen=True)
class ItemSpec:
    """Metadados que descrevem um power-up, bônus de pontuação ou armadilha."""

    item_id: str
    category: str
    grid_pos: tuple[int, int]
    weight: int = 10
    og_classic: bool = True
    requires_timer: bool = False
    points: int = 0


ITEM_CATALOG: dict[str, ItemSpec] = {
    "fire_up":       ItemSpec("fire_up",       "basic",   (0, 0),  weight=24, og_classic=True),
    "bomb_up":       ItemSpec("bomb_up",       "basic",   (1, 0),  weight=24, og_classic=True),
    "remote_bomb":   ItemSpec("remote_bomb",   "special", (2, 0),  weight=8,  og_classic=True),
    "speed_up":      ItemSpec("speed_up",      "basic",   (3, 0),  weight=20, og_classic=True),
    "bomb_pass":     ItemSpec("bomb_pass",     "special", (4, 0),  weight=8,  og_classic=True),
    "extra_life":    ItemSpec("extra_life",    "special", (5, 0),  weight=4,  og_classic=True),
    "skull":         ItemSpec("skull",         "hazard",  (6, 0),  weight=8,  og_classic=True),
    "line_bomb":     ItemSpec("line_bomb",     "special", (7, 0),  weight=7,  og_classic=True),
    "time_stop":     ItemSpec("time_stop",     "special", (8, 0),  weight=7,  og_classic=True, requires_timer=True),
    "bomb_kick":     ItemSpec("bomb_kick",     "special", (9, 0),  weight=10, og_classic=True),
    "speed_down":    ItemSpec("speed_down",    "hazard",  (10, 0), weight=7,  og_classic=True),
    "full_fire":     ItemSpec("full_fire",     "special", (11, 0), weight=4,  og_classic=True),
    "wall_pass":     ItemSpec("wall_pass",     "special", (12, 0), weight=6,  og_classic=True),
    "invincible":    ItemSpec("invincible",    "special", (13, 0), weight=5,  og_classic=True),
    "bonus_apple":   ItemSpec("bonus_apple",   "bonus",   (14, 0), weight=5,  og_classic=True, points=500),
    "heart":         ItemSpec("heart",         "special", (15, 0), weight=8,  og_classic=True),
    "bonus_banana":  ItemSpec("bonus_banana",  "bonus",   (16, 0), weight=4,  og_classic=True, points=1000),
    "bonus_orange":  ItemSpec("bonus_orange",  "bonus",   (17, 0), weight=3,  og_classic=True, points=1500),
    "bonus_pine":    ItemSpec("bonus_pine",    "bonus",   (18, 0), weight=3,  og_classic=True, points=2000),
    "bonus_chick":   ItemSpec("bonus_chick",   "bonus",   (19, 0), weight=2,  og_classic=True, points=3000),
    "bonus_flower":  ItemSpec("bonus_flower",  "bonus",   (20, 0), weight=2,  og_classic=True, points=4000),
    "bonus_ribbon":  ItemSpec("bonus_ribbon",  "bonus",   (21, 0), weight=1,  og_classic=True, points=5000),
    "louie_egg":     ItemSpec("louie_egg",     "special", (22, 0), weight=6,  og_classic=True),
    "piercing_bomb": ItemSpec("piercing_bomb", "special", (6, 0),  weight=7,  og_classic=False),
    "jelly_bomb":    ItemSpec("jelly_bomb",    "special", (8, 0),  weight=6,  og_classic=False),
    "power_bomb":    ItemSpec("power_bomb",    "special", (5, 0),  weight=5,  og_classic=False),
    "power_glove":   ItemSpec("power_glove",   "special", (3, 1),  weight=7,  og_classic=False),
    "boxing_glove":  ItemSpec("boxing_glove",  "special", (3, 0),  weight=7,  og_classic=False),
}


def _find_sprite_file(base_dir: str, candidates: tuple[str, ...]) -> str | None:
    """Procura o arquivo de sprite em assets/sprites, assets e na raiz do projeto."""
    search_dirs = [
        os.path.join(base_dir, "assets", "sprites"),
        os.path.join(base_dir, "assets"),
        base_dir,
    ]
    for folder in search_dirs:
        for filename in candidates:
            full_path = os.path.join(folder, filename)
            if os.path.exists(full_path):
                return full_path
    return None


def _compose_framed_icon(
    art_14x14: pygame.Surface,
    border_colors: tuple[tuple[int, int, int], tuple[int, int, int]],
    bg_color: tuple[int, int, int],
) -> list[pygame.Surface]:
    """Encaixa a arte 14x14 na moldura padrão 16x16 da itens.png e gera os 2 quadros."""
    frames: list[pygame.Surface] = []
    for border in border_colors:
        tile = pygame.Surface((ITEM_ICON_SIZE, ITEM_ICON_SIZE), pygame.SRCALPHA)
        tile.fill(border)
        tile.fill(bg_color, pygame.Rect(1, 1, ITEM_ICON_SIZE - 2, ITEM_ICON_SIZE - 2))
        tile.blit(art_14x14, (1, 1))
        frames.append(pygame.transform.scale(tile, (TILE_SIZE, TILE_SIZE)))
    return frames


def _build_item2_icon_frames(
    sheet: pygame.Surface,
    top_left: tuple[int, int],
    border_colors: tuple[tuple[int, int, int], tuple[int, int, int]],
    bg_color: tuple[int, int, int],
) -> list[pygame.Surface]:
    """Extrai o miolo 14x14 do item2.png removendo fundos verdes e aplica a moldura padrão."""
    x0, y0 = top_left
    if x0 + 15 > sheet.get_width() or y0 + 15 > sheet.get_height():
        return []

    art = pygame.Surface((14, 14), pygame.SRCALPHA)
    for dy in range(14):
        for dx in range(14):
            color = sheet.get_at((x0 + 1 + dx, y0 + 1 + dy))
            if (color.r, color.g, color.b) in ITEM2_KEY_COLORS or color.a == 0:
                continue
            art.set_at((dx, dy), (color.r, color.g, color.b, 255))

    return _compose_framed_icon(art, border_colors, bg_color)


def _build_sb4_icon_frames(
    sheet: pygame.Surface,
    col: int,
    row_red: int,
    border_colors: tuple[tuple[int, int, int], tuple[int, int, int]],
    bg_color: tuple[int, int, int],
) -> list[pygame.Surface]:
    """Extrai, limpa e centraliza o miolo da sheet do SB4 na moldura padrão 16x16."""
    x0 = col * ITEM_ICON_SIZE
    y0 = row_red * ITEM_ICON_SIZE
    if x0 + ITEM_ICON_SIZE > sheet.get_width() or y0 + ITEM_ICON_SIZE > sheet.get_height():
        return []

    inner_bg = sheet.get_at((x0 + 1, y0 + 1))
    inner_bg_rgb = (inner_bg.r, inner_bg.g, inner_bg.b)

    raw_inner = pygame.Surface((14, 14), pygame.SRCALPHA)
    min_x, min_y = 14, 14
    max_x, max_y = -1, -1

    for dy in range(14):
        for dx in range(14):
            c = sheet.get_at((x0 + 1 + dx, y0 + 1 + dy))
            rgb = (c.r, c.g, c.b)
            if c.a == 0 or rgb == inner_bg_rgb or rgb in ITEM2_KEY_COLORS:
                continue
            raw_inner.set_at((dx, dy), (c.r, c.g, c.b, 255))
            if dx < min_x:
                min_x = dx
            if dy < min_y:
                min_y = dy
            if dx > max_x:
                max_x = dx
            if dy > max_y:
                max_y = dy

    art = pygame.Surface((14, 14), pygame.SRCALPHA)
    if max_x >= min_x and max_y >= min_y:
        crop_rect = pygame.Rect(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)
        cropped = raw_inner.subsurface(crop_rect)
        dst_x = max(0, (14 - cropped.get_width()) // 2)
        dst_y = max(0, (14 - cropped.get_height()) // 2)
        art.blit(cropped, (dst_x, dst_y))
    else:
        art.blit(raw_inner, (0, 0))

    return _compose_framed_icon(art, border_colors, bg_color)


def is_item_allowed_by_rules(item_id: str, rules: GameRules | None) -> bool:
    """Verifica se um item específico pode aparecer ou ser aplicado nas regras ativas."""
    if rules is None:
        return True
    if not rules.allow_any_items:
        return False
    if rules.ban_full_fire and item_id == "full_fire":
        return False

    spec = ITEM_CATALOG.get(item_id)
    if spec is None:
        return False

    if spec.category == "basic" and not rules.allow_basic_powerups:
        return False
    if item_id == "louie_egg" and not rules.allow_pets:
        return False
    if spec.requires_timer and not rules.has_stage_timer:
        return False

    if rules.og_tier == "og":
        return item_id in OG_ALLOWED_ITEMS
    if rules.og_tier == "og_plus":
        return item_id in OG_PLUS_ALLOWED_ITEMS

    return True


def roll_item_id(rules: GameRules) -> str | None:
    """Sorteia aleatoriamente (com pesos) um item permitido pelas GameRules ativas."""
    if not rules.allow_any_items:
        return None

    candidates: list[ItemSpec] = [
        spec
        for spec in ITEM_CATALOG.values()
        if is_item_allowed_by_rules(spec.item_id, rules)
    ]

    if not candidates:
        return None

    weights = [c.weight for c in candidates]
    return random.choices(candidates, weights=weights, k=1)[0].item_id


class PowerUp:
    """Representa um item coletável revelado após a quebra de um bloco destrutível."""

    _sprites: dict[str, list[pygame.Surface]] = {}
    _destroy_frames: list[pygame.Surface] = []
    _assets_loaded: bool = False

    def __init__(
        self,
        col: int,
        row: int,
        rules: GameRules | None = None,
        item_id: str | None = None,
    ) -> None:
        self.col = col
        self.row = row
        chosen_id = item_id or (
            roll_item_id(rules) if rules is not None else "bomb_up"
        )
        self.item_id = chosen_id or "bomb_pass"
        self.rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.spawn_ms = pygame.time.get_ticks()
        self.collected = chosen_id is None
        self.destroyed = False
        self.destroy_start = 0

        self._ensure_assets_loaded()

    @classmethod
    def _ensure_assets_loaded(cls) -> None:
        """Carrega os ícones de itens.png, item2.png e sb4_items.png com moldura padronizada."""
        if cls._assets_loaded:
            return
        cls._assets_loaded = True

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprites_dir = os.path.join(base_dir, "assets", "sprites")

        border_a = DEFAULT_FRAME_BORDER_A
        border_b = DEFAULT_FRAME_BORDER_B
        frame_bg = DEFAULT_FRAME_BG

        sprite_path = os.path.join(sprites_dir, "itens.png")
        if os.path.exists(sprite_path):
            sheet = pygame.image.load(sprite_path).convert_alpha()
            c = sheet.get_at((0, 0))
            border_a = (c.r, c.g, c.b)
            c = sheet.get_at((0, ITEM_STRIDE))
            border_b = (c.r, c.g, c.b)
            c = sheet.get_at((3, 3))
            frame_bg = (c.r, c.g, c.b)

            for item_id, spec in ITEM_CATALOG.items():
                if item_id in ITEM2_ICON_RECTS or item_id in SB4_GRID_POS:
                    continue
                ic, _ = spec.grid_pos
                frames: list[pygame.Surface] = []
                for ir in (0, 1):
                    src = pygame.Rect(
                        ic * ITEM_STRIDE, ir * ITEM_STRIDE, ITEM_ICON_SIZE, ITEM_ICON_SIZE
                    )
                    if src.right <= sheet.get_width() and src.bottom <= sheet.get_height():
                        raw = sheet.subsurface(src).copy()
                        frames.append(pygame.transform.scale(raw, (TILE_SIZE, TILE_SIZE)))
                if frames:
                    cls._sprites[item_id] = frames

        item2_path = _find_sprite_file(
            base_dir,
            (
                "item2.png",
                "itens2.png",
                "346969.png",
                "SNES - Super Bomberman 3 - Miscellaneous - Items & Effects.png",
            ),
        )
        if item2_path is not None:
            sheet2 = pygame.image.load(item2_path).convert_alpha()
            for item_id, (ix, iy) in ITEM2_ICON_RECTS.items():
                if ix + ITEM_ICON_SIZE <= sheet2.get_width() and iy + ITEM_ICON_SIZE <= sheet2.get_height():
                    cls._sprites[item_id] = _build_item2_icon_frames(
                        sheet2, (ix, iy), (border_a, border_b), frame_bg
                    )

        sb4_path = _find_sprite_file(
            base_dir,
            (
                "sb4_items.png",
                "SNES - Super Bomberman 4 (JPN) - Miscellaneous - Powerups & Bonus Items.png",
            ),
        )
        if sb4_path is not None:
            sb4_sheet = pygame.image.load(sb4_path).convert_alpha()
            for item_id, (col, row_red, _) in SB4_GRID_POS.items():
                frames = _build_sb4_icon_frames(
                    sb4_sheet, col, row_red, (border_a, border_b), frame_bg
                )
                if frames:
                    cls._sprites[item_id] = frames

        destroy_path = os.path.join(sprites_dir, "item_destroy.png")
        if os.path.exists(destroy_path):
            d_sheet = pygame.image.load(destroy_path).convert_alpha()
            w, h = d_sheet.get_size()
            cols = w // 32
            for i in range(cols):
                src = pygame.Rect(i * 32, 0, 32, 32)
                if src.right <= w and src.bottom <= h:
                    raw = d_sheet.subsurface(src).copy()
                    cls._destroy_frames.append(
                        pygame.transform.scale(raw, (TILE_SIZE, TILE_SIZE))
                    )

    def trigger_destroy(self) -> None:
        """Inicia a animação de destruição do item quando atingido por uma explosão."""
        if not self.destroyed:
            self.destroyed = True
            self.destroy_start = pygame.time.get_ticks()

    def apply_to(self, player, game_state=None) -> None:
        """Aplica o efeito do item coletado ao jogador respeitando tetos e restrições."""
        self.collected = True
        rules = getattr(player, "rules", None)
        if not is_item_allowed_by_rules(self.item_id, rules):
            return

        stat_cap = rules.stat_cap if rules is not None else 9
        spec = ITEM_CATALOG.get(self.item_id)

        if getattr(player, "skull_curse", None) is not None and self.item_id != "skull":
            player.clear_skull_curse()

        if self.item_id == "fire_up":
            player.fire_range = min(player.fire_range + 1, stat_cap)
        elif self.item_id == "full_fire":
            player.fire_range = stat_cap
        elif self.item_id == "bomb_up":
            player.max_bombs = min(player.max_bombs + 1, stat_cap)
        elif self.item_id == "speed_up":
            player.speed_level = min(player.speed_level + 1, stat_cap)
        elif self.item_id == "speed_down":
            player.speed_level = max(player.speed_level - 1, 1)
        elif self.item_id == "remote_bomb":
            player.has_remote = True
            player.has_piercing = False
            player.has_power_bomb = False
            player.has_jelly_bomb = False
        elif self.item_id == "piercing_bomb":
            player.has_piercing = True
            player.has_remote = False
            player.has_power_bomb = False
            player.has_jelly_bomb = False
        elif self.item_id == "jelly_bomb":
            player.has_jelly_bomb = True
            player.has_remote = False
            player.has_piercing = False
            player.has_power_bomb = False
        elif self.item_id == "power_bomb":
            player.has_power_bomb = True
            player.has_remote = False
            player.has_piercing = False
            player.has_jelly_bomb = False
        elif self.item_id == "line_bomb":
            player.has_line_bomb = True
        elif self.item_id == "bomb_pass":
            player.bomb_pass = True
        elif self.item_id == "wall_pass":
            player.wall_pass = True
        elif self.item_id == "bomb_kick":
            player.can_kick = True
        elif self.item_id == "power_glove":
            player.has_power_glove = True
        elif self.item_id == "boxing_glove":
            player.has_boxing_glove = True
        elif self.item_id == "heart":
            player.has_heart = True
        elif self.item_id == "extra_life":
            player.lives += 1
        elif self.item_id == "invincible":
            player.invincible_until = pygame.time.get_ticks() + 10000
        elif self.item_id == "louie_egg":
            player.mount_louie("green")
        elif self.item_id == "time_stop" and game_state is not None:
            game_state.time_stop_until = pygame.time.get_ticks() + 8000
        elif self.item_id == "skull":
            player.apply_skull_curse()
        elif spec and spec.points > 0 and game_state is not None:
            game_state.score += spec.points

    def draw(self, surface: pygame.Surface) -> None:
        """Renderiza o ícone piscante do item ou sua animação de queima."""
        if self.collected:
            return

        now = pygame.time.get_ticks()
        frames = self._sprites.get(self.item_id)

        if self.destroyed:
            elapsed = now - self.destroy_start
            if elapsed >= 680:
                return
            if self._destroy_frames:
                idx = min(
                    int((elapsed / 680) * len(self._destroy_frames)),
                    len(self._destroy_frames) - 1,
                )
                surface.blit(self._destroy_frames[idx], self.rect)
            return

        if frames:
            idx = (now // 160) % len(frames)
            surface.blit(frames[idx], self.rect)
        else:
            pygame.draw.rect(surface, (255, 215, 0), self.rect.inflate(-14, -14))