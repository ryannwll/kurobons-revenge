"""Entidade do jogador, pipeline de animação e lógica de itens/colisão."""

import math
import os
import random
import pygame
from src.louies import LouieMount, PIXEL_SCALE
from src.difficulty import GameRules
from src.settings import (
    FPS,
    INITIAL_BOMBS,
    INITIAL_FIRE,
    INITIAL_LIVES,
    INITIAL_SPEED,
    PLAYER_COLOR,
    SOLID_TILES,
    TILE_EXIT,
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
DEFAULT_DT_MS = int(1000 / FPS)

PLAYER_MARGIN = 7
CORNER_SLIDE_RATIO = 0.65  # ~65% do tile de tolerância para contornar quinas (estilo SNES)
GLOVE_THROW_TILES = 3
GLOVE_LUNGE_DURATION_MS = 140
GLOVE_LUNGE_PX = 5

DIR_VECTORS: dict[str, tuple[int, int]] = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}

# Temporização das animações em milissegundos (independente do FPS)
IDLE_SLEEP_DELAY_MS = 5000
SLEEP_STAGE_MS = 340
ZZZ_STEP_MS = 420
DEATH_STEP_MS = 220
DEATH_HOLD_MS = 900
VICTORY_STEP_MS = 180
VICTORY_DURATION_MS = 1500
EMOTE_STEP_MS = 150
WALK_BASE_STEP_MS = 135
WALK_MIN_STEP_MS = 95

ZZZ_STAGES = ("z", "zZ", "zZz", "Zzz")
RIDING_EMOTES = ("win", "sleep", "explode", "breakdance")


class Player:
    """Protagonista controlável com estados de animação a pé e montado em Louie."""

    def __init__(
        self,
        col: int,
        row: int,
        character: str = DEFAULT_CHARACTER,
        rules: GameRules | None = None,
    ) -> None:
        size = max(12, TILE_SIZE - (PLAYER_MARGIN * 2))
        self.character = character
        self.rules = rules

        cap = rules.stat_cap if rules is not None else 9
        self.lives: int = 1 if (rules is not None and rules.reset_run_on_death) else INITIAL_LIVES
        self.max_bombs: int = min(INITIAL_BOMBS, cap)
        self.fire_range: int = min(INITIAL_FIRE, cap)
        self.speed_level: int = min(INITIAL_SPEED, cap)

        # Flags de power-ups e estados especiais
        self.bomb_pass: bool = False
        self.wall_pass: bool = False
        self.has_remote: bool = False
        self.has_piercing: bool = False
        self.has_power_bomb: bool = False
        self.has_jelly_bomb: bool = False
        self.has_line_bomb: bool = False
        self.can_kick: bool = False
        self.has_power_glove: bool = False
        self.has_boxing_glove: bool = False
        self.carrying_bomb = None
        self.glove_lunge_until: int = 0
        self.glove_lunge_dir: tuple[int, int] = (0, 0)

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
        self._key_order: list[str] = []
        self.idle_ms: int = 0
        self.anim_timer: float = 0.0
        self.anim_index: int = 0
        self.zzz_timer: float = 0.0
        self.zzz_index: int = 0
        self.sleep_ms: int = 0

        self.death_timer: float = 0.0
        self.death_index: int = 0
        self.death_hold_ms: int = 0

        self.victory_timer: float = 0.0
        self.victory_index: int = 0
        self.victory_elapsed_ms: int = 0

        self.zzz_font = pygame.font.SysFont("monospace", 13, bold=True)
        self.animations = self._load_animations()

    @staticmethod
    def list_available_skins() -> list[str]:
        """Lista exclusivamente as skins presentes em assets/sprites/skins."""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        skins_dir = os.path.join(base_dir, "assets", "sprites", "skins")
        if not os.path.isdir(skins_dir):
            return [DEFAULT_CHARACTER]

        found: list[str] = []
        for fname in sorted(os.listdir(skins_dir)):
            full_path = os.path.join(skins_dir, fname)
            if not os.path.isfile(full_path) or not fname.lower().endswith(".png"):
                continue
            stem = fname[:-4]
            if stem.endswith("_sheet"):
                stem = stem[: -len("_sheet")]
            if stem and stem not in found:
                found.append(stem)

        return found or [DEFAULT_CHARACTER]

    def _resolve_sprite_path(self, base_dir: str) -> str | None:
        """Resolve o caminho da skin em assets/sprites/skins/ ou assets/sprites/."""
        raw = self.character.strip()
        if raw.endswith("_sheet.png"):
            stem = raw[: -len("_sheet.png")]
        elif raw.endswith(".png"):
            stem = raw[: -len(".png")]
        else:
            stem = raw

        candidate_names = [
            f"{stem}_sheet.png",
            f"{stem}.png",
            raw,
        ]
        search_dirs = [
            os.path.join(base_dir, "assets", "sprites", "skins"),
            os.path.join(base_dir, "assets", "sprites"),
        ]

        for folder in search_dirs:
            for filename in candidate_names:
                full_path = os.path.join(folder, filename)
                if os.path.exists(full_path):
                    return full_path
        return None

    def _load_animations(self) -> dict | None:
        """Carrega e organiza os quadros de animação da spritesheet do personagem."""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sprite_path = self._resolve_sprite_path(base_dir)
        if sprite_path is None:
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
            riding = {
                "down": [get_frame(5, 0)],
                "up": [get_frame(5, 1)],
                "left": [get_frame(5, 2)],
                "right": [get_frame(5, 2, flip_x=True)],
            }
            dismount_hit = {
                "down": get_frame(4, 0),
                "up": get_frame(4, 1),
                "left": get_frame(4, 2),
                "right": get_frame(4, 2, flip_x=True),
            }
            riding_win = [
                get_frame(4, 4),
                get_frame(5, 4),
                get_frame(6, 4),
                get_frame(7, 4),
            ]
            stage_win = [
                get_frame(0, 4),
                get_frame(1, 4),
                get_frame(2, 4),
                get_frame(1, 4),
            ]
            emote_win = [
                get_frame(0, 0),
                get_frame(4, 4),
                get_frame(0, 0),
                get_frame(4, 4),
            ]
            special_dance = [
                get_frame(0, 5),
                get_frame(1, 5, src_w=32, pad_x=0),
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
        """Carrega os sprites das bolhas de sono (Zzz) a partir da sheet principal."""
        for folder in (
            os.path.join(base_dir, "assets", "sprites", "skins"),
            os.path.join(base_dir, "assets", "sprites"),
        ):
            path = os.path.join(folder, "black_sheet.png")
            if os.path.exists(path):
                break
        else:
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
        """Retorna True quando o jogador está montado em um Louie ativo."""
        return self.louie is not None and not self.louie.dismounting

    def _can_emote(self) -> bool:
        """Verifica se o jogador está livre para executar emotes direcionais."""
        if self.carrying_bomb is not None:
            return False
        if self.louie is None:
            return True
        return not (self.louie.dismounting or self.louie.is_busy_action)

    @property
    def effective_fire_range(self) -> int:
        """Retorna o alcance efetivo das explosões considerando a maldição da caveira."""
        return 1 if self.skull_curse == "min_fire" else self.fire_range

    @property
    def speed(self) -> float:
        """Retorna a velocidade de deslocamento atual em pixels por quadro."""
        if self.skull_curse == "slow":
            return 1.6
        return 2.5 + (self.speed_level - 1) * 0.45

    @property
    def is_invincible(self) -> bool:
        """Indica se o jogador possui invencibilidade temporária ativa."""
        now = pygame.time.get_ticks()
        shield_active = self.louie is not None and self.louie.is_shielded
        return now < self.invincible_until or shield_active

    @property
    def is_busy(self) -> bool:
        """Indica se o jogador está morto, morrendo ou comemorando vitória."""
        return not self.alive or self.dying or self.winning

    def should_spawn_power_bomb(self, active_bombs: list | None = None) -> bool:
        """Verifica se a próxima bomba plantada deve ser a P-Bomb única (alcance máximo)."""
        if not self.has_power_bomb:
            return False
        if active_bombs:
            for b in active_bombs:
                if getattr(b, "power_bomb", False) and not getattr(b, "finished", False):
                    return False
        return True

    def create_bomb(self, col: int, row: int, active_bombs: list | None = None):
        """Instancia uma nova Bomb com todos os modificadores ativos do jogador."""
        from src.bomb import Bomb

        is_p_bomb = self.should_spawn_power_bomb(active_bombs)
        return Bomb(
            col,
            row,
            fire_range=self.effective_fire_range,
            remote=self.has_remote,
            piercing=self.has_piercing,
            rules=self.rules,
            jelly=self.has_jelly_bomb,
            power_bomb=is_p_bomb,
        )

    def _trigger_glove_lunge(self, dx: int, dy: int) -> None:
        """Ativa um pequeno avanço direcional para representar o soco ou arremesso."""
        self.glove_lunge_dir = (dx, dy)
        self.glove_lunge_until = pygame.time.get_ticks() + GLOVE_LUNGE_DURATION_MS

    def _drop_carried_bomb(self) -> None:
        """Solta no tile atual qualquer bomba que esteja sendo carregada."""
        bomb = self.carrying_bomb
        if bomb is None:
            return
        self.carrying_bomb = None
        col = self.rect.centerx // TILE_SIZE
        row = self.rect.centery // TILE_SIZE
        bomb.col = col
        bomb.row = row
        bomb.rect.topleft = (col * TILE_SIZE, row * TILE_SIZE)
        bomb.solid = False

    def _sync_carried_bomb(self, bombs: list | None, dt_ms: int) -> None:
        """Mantém a bomba agarrada acima da cabeça do jogador com o pavio pausado."""
        bomb = self.carrying_bomb
        if bomb is None:
            return
        if bomb.exploding or bomb.finished or (bombs is not None and bomb not in bombs):
            self.carrying_bomb = None
            return

        bomb.placed_at += max(0, dt_ms)
        bomb.solid = False
        bomb.kick_dir = (0, 0)
        bomb.col = self.rect.centerx // TILE_SIZE
        bomb.row = self.rect.centery // TILE_SIZE
        bomb.rect.midbottom = (self.rect.centerx, self.rect.top + 8)

    def try_power_glove_action(self, bombs: list, level=None) -> bool:
        """Executa a ação da Luva Azul (Z): arremessa bomba segurada ou agarra bomba sob o jogador."""
        if self.is_busy:
            return False

        dx, dy = DIR_VECTORS.get(self.direction, (0, 1))
        p_col = self.rect.centerx // TILE_SIZE
        p_row = self.rect.centery // TILE_SIZE

        if self.carrying_bomb is not None:
            bomb = self.carrying_bomb
            self.carrying_bomb = None
            bomb.col = p_col
            bomb.row = p_row
            bomb.rect.topleft = (p_col * TILE_SIZE, p_row * TILE_SIZE)
            dest_col = p_col + dx * GLOVE_THROW_TILES
            dest_row = p_row + dy * GLOVE_THROW_TILES
            if level is not None:
                dest_col %= level.cols
                dest_row %= level.rows
            bomb.start_throw(dest_col, dest_row, dx, dy)
            self._trigger_glove_lunge(dx, dy)
            return True

        if self.has_power_glove and not self.is_riding:
            for bomb in bombs:
                if (
                    not bomb.exploding
                    and not getattr(bomb, "in_flight", False)
                    and (bomb.col, bomb.row) == (p_col, p_row)
                ):
                    self.carrying_bomb = bomb
                    bomb.solid = False
                    bomb.kick_dir = (0, 0)
                    bomb.rect.midbottom = (self.rect.centerx, self.rect.top + 8)
                    self.idle_ms = 0
                    return True

        return False

    def try_boxing_glove_action(self, bombs: list, level=None) -> bool:
        """Executa a ação da Luva Vermelha (V): soca uma bomba parada 1 tile à frente."""
        if self.is_busy or not self.has_boxing_glove or self.carrying_bomb is not None:
            return False

        dx, dy = DIR_VECTORS.get(self.direction, (0, 1))
        p_col = self.rect.centerx // TILE_SIZE
        p_row = self.rect.centery // TILE_SIZE
        front_col = p_col + dx
        front_row = p_row + dy

        for bomb in bombs:
            if (
                not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and (bomb.col, bomb.row) == (front_col, front_row)
            ):
                dest_col = front_col + dx * GLOVE_THROW_TILES
                dest_row = front_row + dy * GLOVE_THROW_TILES
                if level is not None:
                    dest_col %= level.cols
                    dest_row %= level.rows
                bomb.start_throw(dest_col, dest_row, dx, dy)
                self._trigger_glove_lunge(dx, dy)
                return True

        return False

    def apply_skull_curse(self) -> None:
        """Aplica aleatoriamente uma das três penalidades temporárias do item Skull."""
        self.skull_curse = random.choice(["slow", "auto_bomb", "min_fire"])

    def clear_skull_curse(self) -> None:
        """Remove a maldição da caveira ativa."""
        self.skull_curse = None

    def set_spawn(self, col: int, row: int) -> None:
        """Reposiciona o jogador na célula (col, row) de nascimento da fase."""
        self.start_x = (col * TILE_SIZE) + PLAYER_MARGIN
        self.start_y = (row * TILE_SIZE) + PLAYER_MARGIN
        self.x = float(self.start_x)
        self.y = float(self.start_y)
        self.rect.x = self.start_x
        self.rect.y = self.start_y

    def _clear_collected_upgrades(self) -> None:
        """Remove montaria e todos os power-ups acumulados (punição ou Game Over)."""
        self._drop_carried_bomb()
        self.bomb_pass = False
        self.wall_pass = False
        self.has_remote = False
        self.has_piercing = False
        self.has_power_bomb = False
        self.has_jelly_bomb = False
        self.has_line_bomb = False
        self.can_kick = False
        self.has_power_glove = False
        self.has_boxing_glove = False
        self.has_heart = False
        cap = self.rules.stat_cap if self.rules is not None else 9
        self.max_bombs = min(INITIAL_BOMBS, cap)
        self.fire_range = min(INITIAL_FIRE, cap)
        self.speed_level = min(INITIAL_SPEED, cap)
        self.louie = None
        self.parked_louies.clear()

    def trigger_out_of_bounds_fall(self) -> None:
        """Aplica punição máxima ao saltar para fora da fase: perde pet, itens e 1 vida."""
        if self.is_busy:
            return
        self._clear_collected_upgrades()
        self.invincible_until = 0
        self.lives = max(0, self.lives - 1)
        self.start_death()

    def take_damage(self) -> None:
        """Processa dano recebido priorizando Louie, depois Heart e por fim perda de vida."""
        if self.is_busy or self.is_invincible:
            return
        self._drop_carried_bomb()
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
        """Inicia a sequência de derrota do jogador."""
        if not self.dying and self.alive and not self.winning:
            self._drop_carried_bomb()
            self.dying = True
            self.moving = False
            self.active_emote = None
            self.death_timer = 0.0
            self.death_index = 0
            self.death_hold_ms = 0

    def start_victory(self) -> None:
        """Inicia a animação de comemoração ao concluir a fase."""
        if not self.winning and not self.victory_finished and not self.dying and self.alive:
            self._drop_carried_bomb()
            self.winning = True
            self.victory_finished = False
            self.moving = False
            self.active_emote = None
            self.victory_timer = 0.0
            self.victory_index = 0
            self.victory_elapsed_ms = 0

    def _advance_zzz_timer(self, dt_ms: int) -> None:
        """Avança o estágio de sono e o ciclo das bolhas Zzz em milissegundos."""
        step_ms = max(0, dt_ms)
        self.sleep_ms += step_ms
        self.zzz_timer += step_ms
        if self.zzz_timer >= ZZZ_STEP_MS:
            steps = int(self.zzz_timer // ZZZ_STEP_MS)
            self.zzz_timer %= ZZZ_STEP_MS
            self.zzz_index = (self.zzz_index + steps) % len(ZZZ_STAGES)

    def update(self, dt_ms: int = DEFAULT_DT_MS) -> None:
        """Atualiza temporizadores de estado, montaria Louie, sono e reembarque."""
        step_ms = max(0, dt_ms)

        if self.dying:
            self._update_death_animation(step_ms)
            return
        if self.winning:
            self._update_victory_animation(step_ms)
            return

        self._sync_carried_bomb(getattr(self, "_last_bombs", None), step_ms)

        if self.louie is not None:
            self.louie.update_animation(
                self.moving,
                active_emote=self.active_emote,
                dt_ms=step_ms,
                speed_level=self.speed_level,
            )
            self.louie.update_actions(
                self,
                getattr(self, "_last_grid", None),
                getattr(self, "_last_bombs", None),
                level=getattr(self, "_last_level", None),
                dt_ms=step_ms,
            )
            if self.louie is not None and self.louie.is_vanish_finished():
                self.louie = None
            elif self.louie is not None and self.louie.dashing:
                if pygame.time.get_ticks() >= self.louie.dash_until:
                    self.louie.dashing = False
                elif hasattr(self, "_last_grid"):
                    old_x, old_y = self.x, self.y
                    dx, dy = self.louie.dash_dir
                    dash_speed = max(4.5, self.speed * 1.65)
                    self.move(dx * dash_speed, dy * dash_speed, self._last_grid, self._last_bombs)
                    if abs(self.x - old_x) < 0.1 and abs(self.y - old_y) < 0.1:
                        self.louie.dashing = False

        if self.active_emote and self._can_emote():
            if self.active_emote == "sleep":
                self._advance_zzz_timer(step_ms)
            else:
                emote_step = 260.0 if (self.is_riding and self.active_emote == "explode") else EMOTE_STEP_MS
                self.anim_timer += step_ms
                if self.anim_timer >= emote_step:
                    steps = int(self.anim_timer // emote_step)
                    self.anim_timer %= emote_step
                    frames = self.animations[self.active_emote] if self.animations else [None]
                    if self.active_emote == "explode" and not self.is_riding:
                        self.anim_index = min(self.anim_index + steps, len(frames) - 1)
                    else:
                        self.anim_index = (self.anim_index + steps) % 48
            return

        if not self.moving and not self.is_riding and self.carrying_bomb is None:
            self.idle_ms += step_ms
            if self.idle_ms >= IDLE_SLEEP_DELAY_MS:
                self._advance_zzz_timer(step_ms)
        else:
            self.idle_ms = 0
            self.zzz_timer = 0.0
            self.zzz_index = 0
            self.sleep_ms = 0

        if self.louie is None and not self.is_busy and self.carrying_bomb is None:
            now = pygame.time.get_ticks()
            for parked in self.parked_louies[:]:
                if now >= parked.remount_cooldown_until and self.rect.colliderect(parked.rect):
                    self.parked_louies.remove(parked)
                    self.louie = parked
                    break

    def _update_death_animation(self, dt_ms: int) -> None:
        """Avança os quadros de morte e aguarda antes de sinalizar o fim da vida."""
        last_idx = len(self.animations["death"]) - 1 if self.animations else 0
        if self.death_index < last_idx:
            self.death_timer += dt_ms
            if self.death_timer >= DEATH_STEP_MS:
                steps = int(self.death_timer // DEATH_STEP_MS)
                self.death_timer %= DEATH_STEP_MS
                self.death_index = min(self.death_index + steps, last_idx)
        else:
            self.death_hold_ms += dt_ms
            if self.death_hold_ms >= DEATH_HOLD_MS:
                self.dying = False
                self.alive = False

    def _update_victory_animation(self, dt_ms: int) -> None:
        """Avança a pose de vitória por um tempo fixo antes de carregar a próxima fase."""
        self.victory_elapsed_ms += dt_ms
        if self.louie is not None and not self.louie.dismounting:
            self.louie.update_animation(False, active_emote="win", dt_ms=dt_ms)
        win_len = len(self.animations["stage_win"]) if self.animations else 4
        if self.victory_index < win_len * 2:
            self.victory_timer += dt_ms
            if self.victory_timer >= VICTORY_STEP_MS:
                steps = int(self.victory_timer // VICTORY_STEP_MS)
                self.victory_timer %= VICTORY_STEP_MS
                self.victory_index += steps
        if self.victory_elapsed_ms >= VICTORY_DURATION_MS:
            self.winning = False
            self.victory_finished = True

    def _is_tile_blocking(self, tile: int) -> bool:
        """Retorna True se o código de célula impedir a passagem do jogador."""
        if tile == TILE_HARD_WALL:
            return True
        if tile == TILE_SOFT_BLOCK:
            return not self.wall_pass
        return tile in SOLID_TILES and tile != TILE_EXIT

    def _is_cell_passable(
        self, col: int, row: int, level_grid: list[list[int]], bombs: list
    ) -> bool:
        """Verifica se a célula (col, row) está livre de paredes e bombas sólidas."""
        rows = len(level_grid)
        cols = len(level_grid[0]) if rows > 0 else 0
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if self._is_tile_blocking(level_grid[row][col]):
            return False
        if not self.bomb_pass:
            for bomb in bombs:
                if (
                    bomb is not self.carrying_bomb
                    and bomb.solid
                    and not bomb.exploding
                    and not getattr(bomb, "in_flight", False)
                    and (bomb.col, bomb.row) == (col, row)
                ):
                    return False
        return True

    def _try_corner_slide(
        self,
        horizontal: bool,
        step: float,
        level_grid: list[list[int]],
        bombs: list,
    ) -> bool:
        """Corner-rounding estilo Super Bomberman (SNES) / Bomberman '94 (PC Engine).

        Inspeciona todas as faixas sobrepostas pela hitbox e suas vizinhas imediatas.
        Se alguma faixa adjacente estiver livre à frente dentro da tolerância, desliza
        perpendicularmente na mesma velocidade do passo até alinhar a entrada do corredor.
        """
        if self.rules and not self.rules.enable_corner_sliding:
            return False

        rows = len(level_grid)
        cols = len(level_grid[0]) if rows > 0 else 0
        if rows == 0 or cols == 0:
            return False

        tolerance = int(TILE_SIZE * CORNER_SLIDE_RATIO)
        look = max(1, math.ceil(abs(step)))

        if horizontal:
            ahead = (
                (self.rect.right - 1 + look) // TILE_SIZE
                if step > 0
                else (self.rect.left - look) // TILE_SIZE
            )
            if not (0 <= ahead < cols):
                return False
            span_min = max(0, (self.rect.top // TILE_SIZE) - 1)
            span_max = min(rows - 1, ((self.rect.bottom - 1) // TILE_SIZE) + 1)
            pos = self.y
        else:
            ahead = (
                (self.rect.bottom - 1 + look) // TILE_SIZE
                if step > 0
                else (self.rect.top - look) // TILE_SIZE
            )
            if not (0 <= ahead < rows):
                return False
            span_min = max(0, (self.rect.left // TILE_SIZE) - 1)
            span_max = min(cols - 1, ((self.rect.right - 1) // TILE_SIZE) + 1)
            pos = self.x

        best_diff: float | None = None
        for lane in range(span_min, span_max + 1):
            col, row = (ahead, lane) if horizontal else (lane, ahead)
            if not self._is_cell_passable(col, row, level_grid, bombs):
                continue
            target_pos = lane * TILE_SIZE + PLAYER_MARGIN
            diff = target_pos - pos
            if 0.0 < abs(diff) <= tolerance:
                if best_diff is None or abs(diff) < abs(best_diff):
                    best_diff = diff

        if best_diff is None:
            return False

        amount = min(abs(step), abs(best_diff))
        nudge = amount if best_diff > 0 else -amount

        if horizontal:
            old = self.y
            self.y += nudge
            self.rect.y = round(self.y)
        else:
            old = self.x
            self.x += nudge
            self.rect.x = round(self.x)

        if not self.check_collision(level_grid, bombs):
            return True

        if horizontal:
            self.y = old
            self.rect.y = round(self.y)
        else:
            self.x = old
            self.rect.x = round(self.x)
        return False

    def _try_kick_bomb(self, dx: float, dy: float, bombs: list) -> None:
        """Chuta bombas sólidas no solo caso o jogador possua o power-up Bomb Kick."""
        if not self.can_kick:
            return
        dir_x = 1 if dx > 0 else (-1 if dx < 0 else 0)
        dir_y = 1 if dy > 0 else (-1 if dy < 0 else 0)
        for bomb in bombs:
            if (
                bomb is not self.carrying_bomb
                and bomb.solid
                and not bomb.exploding
                and not getattr(bomb, "in_flight", False)
                and self.rect.colliderect(bomb.tile_rect)
            ):
                bomb.kick(dir_x, dir_y)

    def _step_x(
        self,
        step_x: float,
        level_grid: list[list[int]],
        bombs: list,
    ) -> bool:
        """Aplica um sub-passo horizontal com chute de bomba ou corner-rounding."""
        if step_x == 0:
            return True
        old_x = self.x
        self.x += step_x
        self.rect.x = round(self.x)
        if not self.check_collision(level_grid, bombs):
            return True

        self._try_kick_bomb(step_x, 0.0, bombs)
        self.x = old_x
        self.rect.x = round(self.x)

        if self._try_corner_slide(True, step_x, level_grid, bombs):
            # Se o deslize já liberou a quina neste sub-passo, avança também em X
            self.x += step_x
            self.rect.x = round(self.x)
            if self.check_collision(level_grid, bombs):
                self.x = old_x
                self.rect.x = round(self.x)
            return True
        return False

    def _step_y(
        self,
        step_y: float,
        level_grid: list[list[int]],
        bombs: list,
    ) -> bool:
        """Aplica um sub-passo vertical com chute de bomba ou corner-rounding."""
        if step_y == 0:
            return True
        old_y = self.y
        self.y += step_y
        self.rect.y = round(self.y)
        if not self.check_collision(level_grid, bombs):
            return True

        self._try_kick_bomb(0.0, step_y, bombs)
        self.y = old_y
        self.rect.y = round(self.y)

        if self._try_corner_slide(False, step_y, level_grid, bombs):
            self.y += step_y
            self.rect.y = round(self.y)
            if self.check_collision(level_grid, bombs):
                self.y = old_y
                self.rect.y = round(self.y)
            return True
        return False

    def move(
        self,
        dx: float,
        dy: float,
        level_grid: list[list[int]],
        bombs: list,
        prefer: str | None = None,
    ) -> None:
        """Move o jogador no estilo 4-way com prioridade dinâmica de curva (SNES/PCE)."""
        if self.is_busy or (dx == 0 and dy == 0):
            return

        if dx != 0 and dy != 0:
            if prefer not in ("x", "y"):
                prefer = "x" if self.direction in ("up", "down") else "y"
            axes = ("x", "y") if prefer == "x" else ("y", "x")
            for idx, axis in enumerate(axes):
                if axis == "x":
                    progressed = self._move_axis(True, dx, level_grid, bombs)
                    facing = "left" if dx < 0 else "right"
                else:
                    progressed = self._move_axis(False, dy, level_grid, bombs)
                    facing = "up" if dy < 0 else "down"
                if progressed:
                    self.direction = facing
                    return
                if idx == 0:
                    # Mantém o olhar na direção recém-apertada caso ambos os eixos estejam bloqueados
                    self.direction = facing
            return

        if dx != 0:
            self._move_axis(True, dx, level_grid, bombs)
        else:
            self._move_axis(False, dy, level_grid, bombs)

    def _move_axis(
        self,
        horizontal: bool,
        delta: float,
        level_grid: list[list[int]],
        bombs: list,
    ) -> bool:
        """Executa `delta` px em sub-passos de até 1px para precisão absoluta nas esquinas."""
        substeps = max(1, math.ceil(abs(delta)))
        step = delta / substeps
        progressed = False

        for _ in range(substeps):
            before = (self.x, self.y)
            if horizontal:
                self._step_x(step, level_grid, bombs)
            else:
                self._step_y(step, level_grid, bombs)
            if (self.x, self.y) != before:
                progressed = True

        return progressed

    def update_bomb_solidity(self, bombs: list) -> None:
        """Torna sólidas as bombas plantadas assim que o jogador sai de cima delas."""
        for bomb in bombs:
            if bomb is self.carrying_bomb or getattr(bomb, "in_flight", False):
                bomb.solid = False
                continue
            if not bomb.solid and not bomb.exploding:
                if not self.rect.colliderect(bomb.tile_rect):
                    bomb.solid = True

    def check_collision(self, level_grid: list[list[int]], bombs: list) -> bool:
        """Verifica sobreposição apenas com os tiles tocados pela hitbox e bombas sólidas."""
        rows = len(level_grid)
        if rows == 0:
            return False
        cols = len(level_grid[0])

        min_col = max(0, self.rect.left // TILE_SIZE)
        max_col = min(cols - 1, (self.rect.right - 1) // TILE_SIZE)
        min_row = max(0, self.rect.top // TILE_SIZE)
        max_row = min(rows - 1, (self.rect.bottom - 1) // TILE_SIZE)

        for row_index in range(min_row, max_row + 1):
            row = level_grid[row_index]
            for col_index in range(min_col, max_col + 1):
                if self._is_tile_blocking(row[col_index]):
                    return True

        if not self.bomb_pass:
            for bomb in bombs:
                if (
                    bomb is not self.carrying_bomb
                    and bomb.solid
                    and not bomb.exploding
                    and not getattr(bomb, "in_flight", False)
                ):
                    if self.rect.colliderect(bomb.tile_rect):
                        return True
        return False

    def check_explosion_collision(self, bombs: list) -> None:
        """Aplica dano caso o jogador toque em qualquer célula de chama ativa."""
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
        """Restaura posição e estados transitórios (ou todos os atributos em Game Over)."""
        self._drop_carried_bomb()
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
        self.glove_lunge_until = 0
        self.parked_louies.clear()
        if self.louie is not None:
            self.louie.reset_actions()

        if full_game_over:
            self.lives = 1 if (self.rules is not None and self.rules.reset_run_on_death) else INITIAL_LIVES
            self._clear_collected_upgrades()

        self.direction = "down"
        self.moving = False
        self.idle_ms = 0
        self.anim_timer = 0.0
        self.anim_index = 0
        self.zzz_timer = 0.0
        self.zzz_index = 0
        self.sleep_ms = 0
        self.death_timer = 0.0
        self.death_index = 0
        self.death_hold_ms = 0
        self.victory_timer = 0.0
        self.victory_index = 0
        self.victory_elapsed_ms = 0

    def mount_louie(self, variant: str = "green") -> None:
        """Monta o jogador em uma nova instância da variante de Louie especificada."""
        if self.rules is not None and not self.rules.allow_pets:
            return
        self._drop_carried_bomb()
        self.louie = LouieMount(variant=variant)
        self.active_emote = None

    def dismount_louie(self) -> None:
        """Desmonta manualmente o Louie atual, deixando-o estacionado na arena."""
        if self.louie is None or self.louie.dismounting:
            return
        self._drop_carried_bomb()
        parked = self.louie
        parked.reset_actions()
        parked.rect = self.rect.copy()
        parked.direction = self.direction
        parked.remount_cooldown_until = pygame.time.get_ticks() + 1200
        self.parked_louies.append(parked)

        self.louie = None
        self.active_emote = None
        self.dismount_hop_until = pygame.time.get_ticks() + 260

    def handle_input(
        self,
        level_grid: list[list[int]],
        bombs: list,
        dt_ms: int = DEFAULT_DT_MS,
        level=None,
    ) -> None:
        """Lê o teclado para emotes (Shift + Setas) ou movimento direcional."""
        self._last_grid = level_grid
        self._last_bombs = bombs
        self._last_level = level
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

        held_now = {"left": left, "right": right, "up": up, "down": down}
        for key_name, is_held in held_now.items():
            if is_held and key_name not in self._key_order:
                self._key_order.append(key_name)
            elif not is_held and key_name in self._key_order:
                self._key_order.remove(key_name)

        if shift_held and self._can_emote():
            self.moving = False
            self.idle_ms = 0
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
                self.sleep_ms = 0
            return

        if self.active_emote is not None:
            self.active_emote = None
            self.anim_timer = 0.0
            self.anim_index = 0
            self.zzz_timer = 0.0
            self.zzz_index = 0
            self.sleep_ms = 0

        dx = 0.0
        dy = 0.0
        if left:
            dx -= self.speed
        if right:
            dx += self.speed
        if up:
            dy -= self.speed
        if down:
            dy += self.speed

        prefer: str | None = None
        if dx != 0 and dy != 0:
            for key_name in reversed(self._key_order):
                if key_name in ("left", "right") and dx != 0:
                    prefer = "x"
                    break
                if key_name in ("up", "down") and dy != 0:
                    prefer = "y"
                    break
            if prefer == "x":
                self.direction = "left" if dx < 0 else "right"
            else:
                prefer = "y"
                self.direction = "up" if dy < 0 else "down"
        elif dx < 0:
            self.direction = "left"
        elif dx > 0:
            self.direction = "right"
        elif dy < 0:
            self.direction = "up"
        elif dy > 0:
            self.direction = "down"

        if dx != 0 or dy != 0:
            self.moving = True
            self.idle_ms = 0
            self.move(dx, dy, level_grid, bombs, prefer=prefer)
            if not self.is_riding:
                walk_step_ms = max(
                    WALK_MIN_STEP_MS,
                    WALK_BASE_STEP_MS - (self.speed_level - 1) * 5,
                )
                self.anim_timer += max(0, dt_ms)
                if self.anim_timer >= walk_step_ms:
                    steps = int(self.anim_timer // walk_step_ms)
                    self.anim_timer %= walk_step_ms
                    self.anim_index = (self.anim_index + steps) % 4
        elif self.moving:
            self.moving = False
            self.anim_timer = 0.0
            self.anim_index = 0

    def _render_zzz_indicator(
        self, surface: pygame.Surface, sprite_rect: pygame.Rect, extra_y: int = 0
    ) -> None:
        """Renderiza as bolhas animadas de sono acima da cabeça do personagem."""
        bubbles = self.animations.get("zzz") if self.animations else None
        stages = len(self.animations["sleep"]) if self.animations else 0
        if not bubbles or self.sleep_ms < SLEEP_STAGE_MS * (stages - 1):
            return
        bubble = bubbles[self.zzz_index % len(bubbles)]
        rise = self.zzz_index * 2
        bubble_y = self.animations.get("bubble_y", 40) + extra_y
        pos = bubble.get_rect(midbottom=(sprite_rect.centerx + 16, sprite_rect.top + bubble_y - rise))
        surface.blit(bubble, pos)

    def _get_glove_lunge_offset(self) -> tuple[int, int]:
        """Calcula o pequeno deslocamento de avanço durante o soco ou arremesso."""
        now = pygame.time.get_ticks()
        if now >= self.glove_lunge_until:
            return 0, 0
        progress = 1.0 - ((self.glove_lunge_until - now) / GLOVE_LUNGE_DURATION_MS)
        impulse = int(GLOVE_LUNGE_PX * (1.0 - abs(2.0 * progress - 1.0)))
        return self.glove_lunge_dir[0] * impulse, self.glove_lunge_dir[1] * impulse

    def _draw_riding(self, surface: pygame.Surface) -> None:
        """Renderiza o personagem montado na sela respeitando a profundidade direcional."""
        emote = self.active_emote if self.active_emote in RIDING_EMOTES else None
        flash_alpha = (
            85
            if (
                self.is_invincible
                and not self.is_busy
                and (pygame.time.get_ticks() // 80) % 2 == 0
            )
            else 255
        )

        if self.winning or emote == "win":
            win_frames = self.animations["riding_win"]
            idx = self.victory_index if self.winning else self.anim_index
            rider_sprite = win_frames[idx % len(win_frames)]
            facing = "down"
        elif emote in ("explode", "sleep", "breakdance"):
            frames = self.animations["riding"]["down"]
            rider_sprite = frames[0]
            facing = "down"
        else:
            facing = self.direction
            frames = self.animations["riding"][facing]
            rider_sprite = frames[self.louie.anim_index % len(frames)]

        if flash_alpha < 255:
            rider_sprite = rider_sprite.copy()
            rider_sprite.set_alpha(flash_alpha)

        saddle_dx, saddle_dy = self.louie.get_saddle_offset(facing)
        lunge_x, lunge_y = self._get_glove_lunge_offset()
        rider_rect = rider_sprite.get_rect(
            midbottom=(
                self.rect.centerx + saddle_dx + lunge_x,
                self.rect.bottom + saddle_dy + lunge_y,
            )
        )

        if facing == "down":
            surface.blit(rider_sprite, rider_rect)
            self.louie.draw(surface, self.rect, self.direction, self.moving, alpha=flash_alpha)
        else:
            self.louie.draw(surface, self.rect, self.direction, self.moving, alpha=flash_alpha)
            surface.blit(rider_sprite, rider_rect)

        if emote == "sleep":
            self._render_zzz_indicator(surface, rider_rect)

    def draw(self, surface: pygame.Surface) -> None:
        """Desenha Louies estacionados, o jogador a pé ou o conjunto montado."""
        for parked in self.parked_louies:
            parked.draw_parked(surface)

        if not self.animations:
            pygame.draw.rect(surface, PLAYER_COLOR, self.rect)
            return

        if self.is_riding:
            self._draw_riding(surface)
            return

        flash_alpha = (
            85
            if (
                self.is_invincible
                and not self.is_busy
                and (pygame.time.get_ticks() // 80) % 2 == 0
            )
            else 255
        )

        is_sleeping = (
            not self.moving and self.idle_ms >= IDLE_SLEEP_DELAY_MS
        ) or self.active_emote == "sleep"

        if self.dying:
            idx = min(self.death_index, len(self.animations["death"]) - 1)
            sprite = self.animations["death"][idx]
        elif self.winning:
            win_frames = self.animations["stage_win"]
            sprite = win_frames[self.victory_index % len(win_frames)]
        elif is_sleeping:
            sleep_frames = self.animations["sleep"]
            stage = min(self.sleep_ms // SLEEP_STAGE_MS, len(sleep_frames) - 1)
            sprite = sleep_frames[stage]
        elif self.active_emote:
            emote_frames = self.animations[self.active_emote]
            sprite = emote_frames[self.anim_index % len(emote_frames)]
        else:
            anim_set = self.animations[self.direction]
            sprite = anim_set["walk"][self.anim_index] if self.moving else anim_set["idle"]

        lunge_x, lunge_y = self._get_glove_lunge_offset()
        sprite_rect = sprite.get_rect(
            midbottom=(self.rect.centerx + lunge_x, self.rect.bottom + lunge_y)
        )

        now_ticks = pygame.time.get_ticks()
        if now_ticks < self.dismount_hop_until:
            progress = 1.0 - ((self.dismount_hop_until - now_ticks) / 340.0)
            arc = int(24 * (1.0 - (2.0 * progress - 1.0) ** 2))
            sprite_rect.y -= arc
            dismount_frames = self.animations.get("dismount_hit", {})
            if self.direction in dismount_frames:
                sprite = dismount_frames[self.direction]

        if flash_alpha < 255:
            sprite = sprite.copy()
            sprite.set_alpha(flash_alpha)

        if self.louie is not None:
            self.louie.draw(surface, self.rect, self.direction, self.moving)

        surface.blit(sprite, sprite_rect)

        if self.carrying_bomb is not None and not self.carrying_bomb.exploding:
            self.carrying_bomb.draw(surface)

        if is_sleeping and not self.dying and not self.winning:
            self._render_zzz_indicator(surface, sprite_rect)