"""Entidades de power-up, filtragem do catálogo por regras e aplicação de efeitos."""

import os
import random
from dataclasses import dataclass
import pygame

from src.difficulty import GameRules
from src.settings import TILE_SIZE

ITEM_STRIDE = 17
ITEM_ICON_SIZE = 16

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
}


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
        self.collected = False
        self.destroyed = False
        self.destroy_start = 0

        self._ensure_assets_loaded()

    @classmethod
    def _ensure_assets_loaded(cls) -> None:
        """Carrega uma única vez os ícones dos itens e os quadros de queima."""
        if cls._assets_loaded:
            return
        cls._assets_loaded = True

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = os.path.join(base_dir, "assets", "sprites", "itens.png")
        if os.path.exists(sprite_path):
            sheet = pygame.image.load(sprite_path).convert_alpha()
            for item_id, spec in ITEM_CATALOG.items():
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

        destroy_path = os.path.join(base_dir, "assets", "sprites", "item_destroy.png")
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
        """Aplica o efeito do item coletado ao jogador ou à sessão de partida."""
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
        elif self.item_id == "bomb_pass":
            player.bomb_pass = True
        elif self.item_id == "wall_pass":
            player.wall_pass = True
        elif self.item_id == "bomb_kick":
            player.can_kick = True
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