"""Entidades de power-up, filtragem do catálogo por regras e aplicação de efeitos."""

import os
import random
from dataclasses import dataclass
import pygame

from src.difficulty import GameRules
from src.settings import TILE_SIZE

ITEM_STRIDE = 17
ITEM_ICON_SIZE = 16

# Coordenadas exatas dos ícones em item2.png.
# A moldura vermelha de 16x16 é uma guia do ripper; a arte útil fica no miolo 14x14.
_ICON_P_BOMB = (107, 86)
_ICON_JELLY_BOMB = (166, 86)
_ICON_PIERCING_BOMB = (186, 86)
_ICON_LINE_BOMB = (48, 105)

ITEM2_ICON_RECTS: dict[str, tuple[int, int]] = {
    "power_bomb": _ICON_P_BOMB,
    "jelly_bomb": _ICON_JELLY_BOMB,
    "piercing_bomb": _ICON_PIERCING_BOMB,
}

# Cores de fundo da sheet que devem ficar transparentes.
ITEM2_KEY_COLORS = frozenset({(112, 136, 88), (48, 160, 88)})

# Cores reserva para a moldura, caso itens.png não esteja disponível.
DEFAULT_FRAME_BORDER_A = (109, 36, 182)
DEFAULT_FRAME_BORDER_B = (182, 145, 255)
DEFAULT_FRAME_BG = (109, 145, 255)

# Coordenadas (col, row_vermelho, row_azul) na grade 16x16 do Super Bomberman 4
SB4_GRID_POS: dict[str, tuple[int, int, int]] = {
    "piercing_bomb": (6, 0, 4),  # Bomba com espinhos
    "power_glove":   (3, 1, 5),  # Luva azul de agarrar/arremessar
    "boxing_glove":  (3, 0, 4),  # Luva vermelha de socar
}

OG_PLUS_ALLOWED_SPECIALS = frozenset({
    "bomb_kick",
    "bomb_pass",
    "wall_pass",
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
    "line_bomb":     ItemSpec("line_bomb",     "special", (7, 0),  weight=7,  og_classic=False),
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


def _build_item2_icon_frames(
    sheet: pygame.Surface,
    top_left: tuple[int, int],
    border_colors: tuple[tuple[int, int, int], tuple[int, int, int]],
    bg_color: tuple[int, int, int],
) -> list[pygame.Surface]:
    """Recorta a arte 14x14, remove o fundo verde e monta os quadros do item."""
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

    frames: list[pygame.Surface] = []
    for border in border_colors:
        tile = pygame.Surface((ITEM_ICON_SIZE, ITEM_ICON_SIZE), pygame.SRCALPHA)
        tile.fill(border)
        tile.fill(bg_color, pygame.Rect(1, 1, ITEM_ICON_SIZE - 2, ITEM_ICON_SIZE - 2))
        tile.blit(art, (1, 1))
        frames.append(pygame.transform.scale(tile, (TILE_SIZE, TILE_SIZE)))
    return frames


def _slice_sb4_frames(
    sheet: pygame.Surface,
    col: int,
    row_red: int,
    row_blue: int,
) -> list[pygame.Surface]:
    """Recorta os quadros vermelho e azul (16x16 exatos) da sheet do Super Bomberman 4."""
    frames: list[pygame.Surface] = []
    for row in (row_red, row_blue):
        src = pygame.Rect(
            col * ITEM_ICON_SIZE,
            row * ITEM_ICON_SIZE,
            ITEM_ICON_SIZE,
            ITEM_ICON_SIZE,
        )
        if src.right <= sheet.get_width() and src.bottom <= sheet.get_height():
            raw = sheet.subsurface(src).copy()
            frames.append(pygame.transform.scale(raw, (TILE_SIZE, TILE_SIZE)))
    return frames


def roll_item_id(rules: GameRules) -> str:
    """Sorteia aleatoriamente (com pesos) um item permitido pelas GameRules ativas."""
    candidates: list[ItemSpec] = []
    for spec in ITEM_CATALOG.values():
        if spec.category == "basic" and not rules.allow_basic_powerups:
            continue

        if rules.og_tier == "og_plus":
            if spec.category != "basic" and spec.item_id not in OG_PLUS_ALLOWED_SPECIALS:
                continue
        elif rules.og_tier == "og":
            if not spec.og_classic:
                continue

        if spec.requires_timer and not rules.has_stage_timer:
            continue

        candidates.append(spec)

    if not candidates:
        return "bomb_pass"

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
        self.item_id = item_id or (
            roll_item_id(rules) if rules is not None else "bomb_up"
        )
        self.rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self.spawn_ms = pygame.time.get_ticks()
        self.collected = False
        self.destroyed = False
        self.destroy_start = 0

        self._ensure_assets_loaded()

    @classmethod
    def _ensure_assets_loaded(cls) -> None:
        """Carrega os itens de itens.png, item2.png (itens 6 e 9) e sb4_items.png."""
        if cls._assets_loaded:
            return
        cls._assets_loaded = True

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprites_dir = os.path.join(base_dir, "assets", "sprites")

        # 1. Itens clássicos originais do itens.png
        sprite_path = os.path.join(sprites_dir, "itens.png")
        if os.path.exists(sprite_path):
            sheet = pygame.image.load(sprite_path).convert_alpha()
            for item_id, spec in ITEM_CATALOG.items():
                if item_id in SB4_GRID_POS or item_id in {"power_bomb", "jelly_bomb"}:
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

        # 2. Ícones de item2.png usando coordenadas exatas e remoção do fundo verde.
        # Mantém a busca em nomes alternativos para compatibilidade com diferentes pastas/assets.
        item2_candidates = (
            "item2.png",
            "itens2.png",
            "346969.png",
            "SNES - Super Bomberman 3 - Miscellaneous - Items & Effects.png",
        )
        item2_path = _find_sprite_file(base_dir, item2_candidates)
        if item2_path is not None:
            item2_sheet = pygame.image.load(item2_path).convert_alpha()

            border_a = DEFAULT_FRAME_BORDER_A
            border_b = DEFAULT_FRAME_BORDER_B
            frame_bg = DEFAULT_FRAME_BG

            # Quando itens.png existe, usa as mesmas cores de moldura dos itens clássicos.
            if os.path.exists(sprite_path):
                color = sheet.get_at((0, 0))
                border_a = (color.r, color.g, color.b)
                color = sheet.get_at((0, ITEM_STRIDE))
                border_b = (color.r, color.g, color.b)
                color = sheet.get_at((3, 3))
                frame_bg = (color.r, color.g, color.b)

            for item_id, position in ITEM2_ICON_RECTS.items():
                frames = _build_item2_icon_frames(
                    item2_sheet, position, (border_a, border_b), frame_bg
                )
                if frames:
                    cls._sprites[item_id] = frames

        # 3. Bomba Perfurante e as duas Luvas da sheet do Super Bomberman 4
        sb4_path = _find_sprite_file(
            base_dir,
            (
                "sb4_items.png",
                "SNES - Super Bomberman 4 (JPN) - Miscellaneous - Powerups & Bonus Items.png",
            ),
        )
        if sb4_path is not None:
            sb4_sheet = pygame.image.load(sb4_path).convert_alpha()
            for item_id, (col, row_red, row_blue) in SB4_GRID_POS.items():
                frames = _slice_sb4_frames(sb4_sheet, col, row_red, row_blue)
                if frames:
                    cls._sprites[item_id] = frames

        # 4. Animação de destruição de item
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
        """Aplica o efeito do item coletado ao jogador (respeitando exclusividade de bombas)."""
        self.collected = True
        spec = ITEM_CATALOG.get(self.item_id)

        if getattr(player, "skull_curse", None) is not None and self.item_id != "skull":
            player.clear_skull_curse()

        if self.item_id == "fire_up":
            player.fire_range = min(player.fire_range + 1, 9)
        elif self.item_id == "full_fire":
            player.fire_range = 9
        elif self.item_id == "bomb_up":
            player.max_bombs = min(player.max_bombs + 1, 9)
        elif self.item_id == "speed_up":
            player.speed_level = min(player.speed_level + 1, 9)
        elif self.item_id == "speed_down":
            player.speed_level = max(player.speed_level - 1, 1)
        elif self.item_id == "remote_bomb":
            player.has_remote = True
            player.has_piercing = False
            player.has_power_bomb = False
        elif self.item_id == "piercing_bomb":
            player.has_piercing = True
            player.has_remote = False
            player.has_power_bomb = False
        elif self.item_id == "jelly_bomb":
            player.has_jelly_bomb = True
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