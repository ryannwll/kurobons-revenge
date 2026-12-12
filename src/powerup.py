import math, os, random, pygame
from src.settings import MAX_BOMBS_LIMIT, MAX_FIRE_LIMIT, MAX_SPEED_LIMIT, POWERUP_COLORS, TILE_SIZE

POWERUP_TYPES = ("bomb", "fire", "speed", "bomb_pass")
ITEM_COLS = {"fire": 0, "bomb": 1, "speed": 3, "bomb_pass": 4}
BORDER_PURPLE = (165, 55, 225)
BORDER_ORANGE = (255, 145, 30)
BORDER_OUTLINE = (24, 18, 36)

class PowerUp:
    _item_sprites = None
    _destroy_frames = None
    _assets_loaded = False

    def __init__(self, col: int, row: int, kind: str | None = None) -> None:
        self.col, self.row = col, row
        self.kind = kind if kind in POWERUP_TYPES else random.choices(POWERUP_TYPES, weights=(30, 30, 24, 16), k=1)[0]
        self.destroyed = False
        self.finished = False
        self.anim_timer = 0.0
        self.anim_index = 0
        self.hop_phase = 0.0
        self.rect = pygame.Rect(col * TILE_SIZE + 4, row * TILE_SIZE + 4, TILE_SIZE - 8, TILE_SIZE - 8)
        self.tile_rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        self._ensure_assets_loaded()

    @classmethod
    def _ensure_assets_loaded(cls) -> None:
        if cls._assets_loaded:
            return
        cls._assets_loaded = True
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        items_path = os.path.join(base_dir, "assets", "sprites", "itens.png")
        destroy_path = os.path.join(base_dir, "assets", "sprites", "item_destroy.png")

        if os.path.exists(items_path):
            sheet = pygame.image.load(items_path).convert_alpha()
            cls._item_sprites = {}
            icon_size = TILE_SIZE - 10
            for kind, col_idx in ITEM_COLS.items():
                crop = pygame.Rect(col_idx * 16 + 1, 1, 14, 14)
                raw_icon = sheet.subsurface(crop).copy()
                base = pygame.transform.scale(raw_icon, (icon_size, icon_size))
                glow = base.copy()
                flash = pygame.Surface((icon_size, icon_size), pygame.SRCALPHA)
                flash.fill((22, 18, 12, 0))
                glow.blit(flash, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
                cls._item_sprites[kind] = [base, glow]

        if os.path.exists(destroy_path):
            d_sheet = pygame.image.load(destroy_path).convert_alpha()
            fw = d_sheet.get_width() // 6
            fh = int(d_sheet.get_height() * 0.52)
            frames = []
            for i in range(6):
                r = pygame.Rect(i * fw, 0, fw, fh)
                if r.right <= d_sheet.get_width() and r.bottom <= d_sheet.get_height():
                    frames.append(pygame.transform.scale(d_sheet.subsurface(r).copy(), (TILE_SIZE, TILE_SIZE)))
            if frames:
                cls._destroy_frames = frames

    def trigger_destroy(self) -> None:
        if not self.destroyed:
            self.destroyed = True
            self.anim_timer = 0.0
            self.anim_index = 0
            if not self._destroy_frames:
                self.finished = True

    def update(self) -> None:
        if self.finished:
            return
        if self.destroyed:
            self.anim_timer += 0.22
            if self.anim_timer >= 1.0:
                self.anim_timer = 0.0
                self.anim_index += 1
                if self.anim_index >= len(self._destroy_frames or []):
                    self.finished = True
            return
        self.hop_phase += 0.14
        self.anim_timer += 0.16
        if self.anim_timer >= 1.0:
            self.anim_timer = 0.0
            self.anim_index = (self.anim_index + 1) % 2

    def apply(self, player) -> None:
        if self.destroyed or self.finished:
            return
        if self.kind == "bomb":
            player.max_bombs = min(player.max_bombs + 1, MAX_BOMBS_LIMIT)
        elif self.kind == "fire":
            player.fire_range = min(player.fire_range + 1, MAX_FIRE_LIMIT)
        elif self.kind == "speed":
            player.speed_level = min(player.speed_level + 1, MAX_SPEED_LIMIT)
        elif self.kind == "bomb_pass":
            player.bomb_pass = True

    def draw(self, surface: pygame.Surface) -> None:
        if self.finished:
            return
        if self.destroyed:
            if self._destroy_frames and self.anim_index < len(self._destroy_frames):
                surface.blit(self._destroy_frames[self.anim_index], self.tile_rect)
            return
        hop = round(abs(math.sin(self.hop_phase)) * 4.0)
        border = BORDER_PURPLE if self.anim_index == 0 else BORDER_ORANGE
        if self._item_sprites and self.kind in self._item_sprites:
            spr = self._item_sprites[self.kind][self.anim_index % 2]
            rect = spr.get_rect(center=(self.tile_rect.centerx, self.tile_rect.centery - hop))
            surface.blit(spr, rect)
            pygame.draw.rect(surface, border, rect.inflate(4, 4), 2)
            pygame.draw.rect(surface, BORDER_OUTLINE, rect.inflate(6, 6), 1)
            return
        draw_rect = self.rect.move(0, -hop)
        pygame.draw.rect(surface, POWERUP_COLORS.get(self.kind, (180, 90, 255)), draw_rect, border_radius=6)
        pygame.draw.rect(surface, border, draw_rect, 2, border_radius=6)
