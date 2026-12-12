"""Hand-crafted campaign stage layouts (1-1 through 1-6) for Kurobon's Revenge.

ASCII Map Legend:
    '#' = Indestructible wall or pillar
    '.' = Open floor
    'B' = Destructible soft block
    'P' = Player spawn
    'E' = Standard enemy spawn
    'X' = Boss enemy spawn (stage clear requires defeating all bosses)
    'S' = Hidden save-totem spot (initially covered by a soft block)
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class StageDefinition:
    """Immutable blueprint for a fixed campaign stage."""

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
            "#############",
            "#P..B...B...#",
            "#.#.#.#.#.#.#",
            "#..B.....B..#",
            "#.#.#.#.#.#.#",
            "#.....X.....#",
            "#.#.#.#.#.#.#",
            "#..B.....B..#",
            "#.#.#.#.#.#.#",
            "#...B...B...#",
            "#############",
        ),
    ),
]