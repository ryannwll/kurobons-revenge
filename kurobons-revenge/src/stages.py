"""Mapas fixos da campanha (fases 1-1 a 1-6) para Kurobon's Revenge.

Legenda do mapa ASCII:
    '#' = Parede ou pilar indestrutível
    '.' = Piso livre caminhável
    'B' = Bloco destrutível (soft block)
    'P' = Ponto inicial do jogador
    'E' = Ponto inicial de inimigo comum
    'X' = Ponto inicial de chefe (concluir a fase exige derrotar todos os chefes)
    'S' = Ponto oculto de totem de salvamento (coberto inicialmente por bloco destrutível)
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class StageDefinition:
    """Estrutura imutável que descreve o layout e metadados de uma fase fixa."""

    code: str
    name: str
    layout: tuple[str, ...]
    is_boss: bool = False


WORLD_1_STAGES: list[StageDefinition] = [
    StageDefinition(
        code="1-1",
        name="TUTORIAL GROUNDS",
        layout=(
            "#############",
            "#P..B...B..E#",
            "#.#.#.#.#.#.#",
            "#..B.....B..#",
            "#.#.#.#.#.#.#",
            "#...B.B.B...#",
            "#.#.#.#.#.#.#",
            "#..B.....B..#",
            "#.#.#.#.#.#.#",
            "#E..B...B...#",
            "#############",
        ),
    ),
    StageDefinition(
        code="1-2",
        name="STAGE 1-2",
        layout=(
            "###############",
            "#P..B.B...B.BS#",
            "#.#.#.#.#.#.###",
            "#..B...B.E....#",
            "#.#.#.#.#.#.#.#",
            "#B...B...B...B#",
            "#.#.#.#.#.#.#.#",
            "#....E.B...B..#",
            "#.#.#.#.#.#.#.#",
            "#..B...B.B..E.#",
            "###############",
        ),
    ),
    StageDefinition(
        code="1-3",
        name="STAGE 1-3",
        layout=(
            "#################",
            "#P..B...B...B.BS#",
            "#.#.#.#.#.#.#.###",
            "#..B.E.B...B....#",
            "#.#.#.#.#.#.#.#.#",
            "#B...B..E..B...B#",
            "#.#.#.#.#.#.#.#.#",
            "#....B...B.E.B..#",
            "#.#.#.#.#.#.#.#.#",
            "#..B...B...B....#",
            "#.#.#.#.#.#.#.#.#",
            "#E..B...B...B...#",
            "#################",
        ),
    ),
    StageDefinition(
        code="1-4",
        name="STAGE 1-4",
        layout=(
            "###################",
            "#P..B.B...B...B.BS#",
            "#.#.#.#.#.#.#.#.###",
            "#..B...E.B...B....#",
            "#.#.#.#.#.#.#.#.#.#",
            "#B...B...B..E..B.B#",
            "#.#.#.#.#.#.#.#.#.#",
            "#...E..B...B...B..#",
            "#.#.#.#.#.#.#.#.#.#",
            "#..B...B..E..B....#",
            "#.#.#.#.#.#.#.#.#.#",
            "#E..B...B...B...B.#",
            "###################",
        ),
    ),
    StageDefinition(
        code="1-5",
        name="STAGE 1-5",
        layout=(
            "#####################",
            "#P..B...B...B...B.BS#",
            "#.#.#.#.#.#.#.#.#.###",
            "#..B.E.B...B...B....#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#B...B...E..B...B..B#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#....B..E..B..E..B..#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#..B...B...B...B....#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#E..B...B..E..B...B.#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#..B...B...B...B..E.#",
            "#####################",
        ),
    ),
    StageDefinition(
        code="1-6",
        name="BOSS BATTLE",
        is_boss=True,
        layout=(
            "###############",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#......X......#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#......P......#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "###############",
        ),
    ),
    StageDefinition(
        code="1-7",
        name="BLACK BOMBER",
        is_boss=True,
        layout=(
            "###############",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#......X......#",
            "#.#.#.#.#.#.#.#",
            "#.............#",
            "#.#.#.#.#.#.#.#",
            "#......P......#",
            "###############",
        ),
    ),
]