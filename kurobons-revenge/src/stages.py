"""Definição das fases do Mundo 1 para Kurobon's Revenge."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StageDefinition:
    """Descreve uma fase via mapa Tiled (.tmj), sub-sala opcional e fallback ASCII."""

    code: str
    name: str
    tmj_path: str | None = None
    subroom_tmj: str | None = None
    layout: tuple[str, ...] = ()
    is_boss: bool = False


WORLD_1_STAGES: list[StageDefinition] = [
    StageDefinition(
        code="1-1",
        name="WINTERLAND 1-1",
        tmj_path="assets/maps/w1-1.tmj",
        subroom_tmj="assets/maps/w1-1_sub.tmj",
    ),
    StageDefinition(
        code="1-2",
        name="STAGE 1-2",
        tmj_path="assets/maps/w1-2.tmj",
    ),
    StageDefinition(
        code="1-3",
        name="STAGE 1-3",
        tmj_path="assets/maps/w1-3.tmj",
        subroom_tmj="assets/maps/subroom1-3.tmj",
    ),
    StageDefinition(
        code="1-4",
        name="STAGE 1-4",
        tmj_path="assets/maps/w1-4.tmj",
        subroom_tmj="assets/maps/subroom1-4.tmj",
    ),
    StageDefinition(
        code="1-5",
        name="STAGE 1-5",
        tmj_path="assets/maps/w1-5.tmj",
    ),
    StageDefinition(
        code="1-6",
        name="KUROBON DRAGON",
        tmj_path="assets/maps/w1-6.tmj",
        is_boss=True,
    ),
    StageDefinition(
        code="2-6",
        name="KUROBON MACHINE",
        tmj_path="assets/maps/w2-6.tmj",
        is_boss=True,
    ),
]