"""Módulo de aliados resgatáveis, sprites de skin e rastreamento para finais do jogo."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import pygame

from src.settings import TILE_SIZE

# Altura do aliado em tiles (o jogador é desenhado com ~1.2 tile de altura).
# Aumente/diminua este valor para ajustar o tamanho dos aliados.
ALLY_HEIGHT_TILES = 1.40


@dataclass
class AllyDefinition:
    """Definição estática de um aliado resgatável em sub-sala."""

    ally_id: str
    room_id: str
    skin_name: str
    col: int
    row: int
    score_bonus: int = 1500
    bomb_bonus: int = 1
    rescue_radius_inflation: int = 18
    counts_for_good_ending: bool = True
    banner_text: str = "ALIADO RESGATADO! +1 BOMBA | DICA: VA ATE A SAIDA"


@dataclass
class AllyTracker:
    """Rastreia o estado de resgate de todos os aliados na partida (para finais)."""

    rescued_ids: set[str] = field(default_factory=set)
    definitions: dict[str, AllyDefinition] = field(default_factory=dict)
    pending_by_stage: dict[str, set[str]] = field(default_factory=dict)

    def register(self, definition: AllyDefinition) -> None:
        self.definitions[definition.ally_id] = definition

    def is_rescued(self, ally_id: str) -> bool:
        return ally_id in self.rescued_ids

    def is_staged(self, ally_id: str) -> bool:
        """True se o aliado foi resgatado nesta fase, mas ainda não confirmado."""
        return any(ally_id in bucket for bucket in self.pending_by_stage.values())

    def mark_rescued(self, ally_id: str) -> bool:
        """Marca como resgatado. Retorna True apenas se foi a primeira vez."""
        if ally_id in self.rescued_ids:
            return False
        self.rescued_ids.add(ally_id)
        return True

    @property
    def rescued_count(self) -> int:
        return len(self.rescued_ids)

    @property
    def total_count(self) -> int:
        return len(self.definitions)

    def stage_rescue(self, stage_code: str, ally_id: str) -> bool:
        """Registra resgate pendente da fase atual (só vira definitivo ao concluir a fase)."""
        if ally_id in self.rescued_ids:
            return False
        bucket = self.pending_by_stage.setdefault(stage_code, set())
        if ally_id in bucket:
            return False
        bucket.add(ally_id)
        return True

    def discard_stage_rescues(self, stage_code: str | None = None) -> None:
        """Descarta resgates pendentes (ex.: ao morrer/reiniciar a fase)."""
        if stage_code is None:
            self.pending_by_stage.clear()
        else:
            self.pending_by_stage.pop(stage_code, None)

    def commit_stage_rescues(self, stage_code: str) -> list[str]:
        """Efetiva os resgates pendentes da fase concluída para o cálculo dos finais."""
        pending = self.pending_by_stage.pop(stage_code, set())
        committed: list[str] = []
        for ally_id in pending:
            if ally_id not in self.rescued_ids:
                self.rescued_ids.add(ally_id)
                committed.append(ally_id)
        return committed

    @property
    def pending_count(self) -> int:
        return sum(len(v) for v in self.pending_by_stage.values())

    @property
    def good_ending_allies(self) -> int:
        return sum(
            1
            for ally_id in self.rescued_ids
            if self.definitions.get(ally_id, AllyDefinition(ally_id, "", "red", 0, 0)).counts_for_good_ending
        )

    def resolve_ending_key(self) -> str:
        """Determina a chave do final com base nos aliados resgatados."""
        total = self.total_count
        if total > 0 and self.good_ending_allies >= total:
            return "true_good_ending"
        if self.good_ending_allies > 0:
            return "partial_good_ending"
        return "normal_bad_ending"


DEFAULT_ALLIES: dict[str, AllyDefinition] = {
    "subroom1-4": AllyDefinition(
        ally_id="ally_1_4",
        room_id="subroom1-4",
        skin_name="red",
        col=6,
        row=5,
        score_bonus=1500,
        bomb_bonus=1,
        rescue_radius_inflation=18,
        counts_for_good_ending=True,
        banner_text="ALIADO RESGATADO! +1 BOMBA | DICA: VA ATE A SAIDA",
    ),
}


def create_default_ally_tracker() -> AllyTracker:
    tracker = AllyTracker()
    for definition in DEFAULT_ALLIES.values():
        tracker.register(definition)
    return tracker


def _fit_sprite(frame: pygame.Surface, size: int) -> pygame.Surface:
    """Recorta o espaço transparente, escala mantendo a proporção até caber em size x size
    e devolve um canvas size x size com o personagem centralizado e alinhado pelos pés."""
    bbox = frame.get_bounding_rect()
    if bbox.width > 0 and bbox.height > 0:
        frame = frame.subsurface(bbox).copy()
    fw, fh = frame.get_size()
    scale = size / max(fw, fh)
    new_size = (max(1, round(fw * scale)), max(1, round(fh * scale)))
    scaled = pygame.transform.scale(frame, new_size)
    canvas = pygame.Surface((size, size), pygame.SRCALPHA)
    canvas.blit(scaled, ((size - new_size[0]) // 2, size - new_size[1]))
    return canvas


def load_ally_skin_sprite(skin_name: str = "red", tile_size: int = TILE_SIZE) -> pygame.Surface | None:
    """Carrega o frame idle da skin em assets/sprites/skins/<skin>_sheet.png."""
    base_dir = Path(__file__).resolve().parent.parent
    candidates = [
        base_dir / "assets" / "sprites" / "skins" / f"{skin_name}_sheet.png",
        base_dir / "assets" / "sprites" / "skins" / skin_name / f"{skin_name}_sheet.png",
    ]
    sheet_path = next((p for p in candidates if p.is_file()), None)
    if sheet_path is None:
        return None
    try:
        sheet = pygame.image.load(str(sheet_path)).convert_alpha()
    except pygame.error:
        return None

    w, h = sheet.get_size()
    if w <= 0 or h <= 0:
        return None

    # Detecta o tamanho do frame: faixa horizontal de frames quadrados (w múltiplo de h)
    # ou, senão, tenta tamanhos comuns.
    frame_size = min(w, h)
    if w > h and w % h == 0:
        frame_size = h
    else:
        for candidate_size in (32, 24, 16):
            if w >= candidate_size and h >= candidate_size and w % candidate_size == 0:
                frame_size = candidate_size
                break

    frame = sheet.subsurface(pygame.Rect(0, 0, frame_size, min(frame_size, h))).copy()

    return _fit_sprite(frame, tile_size)


class AllyEntity:
    """Instância ativa de um aliado dentro de uma sub-sala."""

    def __init__(self, definition: AllyDefinition, fallback_sprite: pygame.Surface | None = None) -> None:
        self.definition = definition
        self.rescued: bool = False

        # Tamanho fixo e proporcional ao jogador (ALLY_HEIGHT_TILES), independente do sprite de origem.
        self.draw_size: int = int(TILE_SIZE * ALLY_HEIGHT_TILES)

        loaded = load_ally_skin_sprite(definition.skin_name, self.draw_size)
        if loaded is None and fallback_sprite is not None:
            loaded = _fit_sprite(fallback_sprite, self.draw_size)
            origem = "sprite do jogador (fallback)"
        else:
            origem = "sheet da skin"
        self.sprite: pygame.Surface | None = loaded
        print(f"[ALLY] sprite via {origem}, desenhado com {self.draw_size}px (TILE_SIZE={TILE_SIZE})")

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(
            self.definition.col * TILE_SIZE,
            self.definition.row * TILE_SIZE,
            TILE_SIZE,
            TILE_SIZE,
        )

    def check_and_rescue(
        self,
        player,
        session,
        tracker: AllyTracker,
        now_ms: int,
        stage_code: str = "1-4",
    ) -> bool:
        if self.rescued:
            return False
        inflated = self.definition.rescue_radius_inflation
        if not player.rect.inflate(inflated, inflated).colliderect(self.rect):
            return False

        self.rescued = True
        staged = tracker.stage_rescue(stage_code, self.definition.ally_id)
        if staged:
            session.score += self.definition.score_bonus
            player.max_bombs += self.definition.bomb_bonus
            session.subroom_banner_text = (
                f"{self.definition.banner_text} (PENDENTE ATE CONCLUIR A FASE)"
            )
            session.subroom_banner_until = now_ms + 3500
        return True

    def draw(self, surface: pygame.Surface) -> None:
        ally_rect = self.rect
        if self.sprite is not None:
            draw_surf = self.sprite.copy()
            if self.rescued:
                draw_surf.fill((170, 255, 190, 255), special_flags=pygame.BLEND_RGBA_MULT)
            pos = draw_surf.get_rect(midbottom=ally_rect.midbottom)
            surface.blit(draw_surf, pos)
        else:
            color = (90, 230, 140) if self.rescued else (120, 200, 255)
            pygame.draw.rect(surface, color, ally_rect.inflate(-8, -8), border_radius=6)