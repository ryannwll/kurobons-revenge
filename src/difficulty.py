"""Definição dos níveis de dificuldade, boosts numéricos e modificadores OG / OG+."""

from dataclasses import dataclass
import math


def scale_hp_ceil(base_hp: int, mult: float) -> int:
    """Aplica multiplicador de HP arredondando sempre para o inteiro superior."""
    return math.ceil(base_hp * mult)


@dataclass(frozen=True)
class GameRules:
    """Conjunto imutável de regras que governam itens, boosts, tempo e derrota."""

    name: str
    allow_basic_powerups: bool = True         # False em Hyper Hard+, Nightmare e True Nightmare
    allow_any_items: bool = True              # False em Nightmare e True Nightmare (0 itens)
    allow_pets: bool = True                   # False em Nightmare, True Nightmare e OG MODE+
    stat_cap: int = 9                         # 4 em Hyper Hard; 9 nos demais
    ban_full_fire: bool = False               # True em Hyper Hard, Hyper Hard+, Nightmare e True Nightmare
    og_tier: str = "none"                     # "none", "og" ou "og_plus"
    reset_run_on_death: bool = False          # True em Hyper Hard+ (1 vida = game over)
    enable_corner_sliding: bool = True        # Sempre True para manter a movimentação fluida
    has_stage_timer: bool = False             # True a partir de Hard e em True Nightmare
    enemy_speed_multiplier: float = 1.0       # 1.10 em Hard, Hyper Hard, Hyper Hard+ e True Nightmare
    projectile_speed_multiplier: float = 1.0  # 1.10 em Hard, Hyper Hard, Hyper Hard+ e True Nightmare
    enemy_hp_multiplier: float = 1.0          # 1.50 (ceil) em Hard, Hyper Hard, Hyper Hard+ e True Nightmare
    powerup_drop_chance: float = 0.35


DIFFICULTY_PRESETS: dict[str, GameRules] = {
    "normal": GameRules(
        name="NORMAL",
        allow_basic_powerups=True,
        allow_any_items=True,
        allow_pets=True,
        stat_cap=9,
        ban_full_fire=False,
        enable_corner_sliding=True,
        has_stage_timer=False,
        enemy_speed_multiplier=1.0,
        projectile_speed_multiplier=1.0,
        enemy_hp_multiplier=1.0,
        powerup_drop_chance=0.35,
    ),
    "hard": GameRules(
        name="HARD",
        allow_basic_powerups=True,
        allow_any_items=True,
        allow_pets=True,
        stat_cap=9,
        ban_full_fire=False,
        enable_corner_sliding=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.10,
        projectile_speed_multiplier=1.10,
        enemy_hp_multiplier=1.50,
        powerup_drop_chance=0.28,
    ),
    "hyper_hard": GameRules(
        name="HYPER HARD",
        allow_basic_powerups=True,
        allow_any_items=True,
        allow_pets=True,
        stat_cap=4,
        ban_full_fire=True,
        enable_corner_sliding=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.10,
        projectile_speed_multiplier=1.10,
        enemy_hp_multiplier=1.50,
        powerup_drop_chance=0.28,
    ),
    "hyper_hard_plus": GameRules(
        name="HYPER HARD+",
        allow_basic_powerups=False,
        allow_any_items=True,
        allow_pets=True,
        stat_cap=9,
        ban_full_fire=True,
        reset_run_on_death=True,
        enable_corner_sliding=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.10,
        projectile_speed_multiplier=1.10,
        enemy_hp_multiplier=1.50,
        powerup_drop_chance=0.28,
    ),
    "nightmare": GameRules(
        name="NIGHTMARE",
        allow_basic_powerups=False,
        allow_any_items=False,
        allow_pets=False,
        stat_cap=9,
        ban_full_fire=True,
        reset_run_on_death=False,
        enable_corner_sliding=True,
        has_stage_timer=False,
        enemy_speed_multiplier=1.0,
        projectile_speed_multiplier=1.0,
        enemy_hp_multiplier=1.0,
        powerup_drop_chance=0.0,
    ),
    "true_nightmare": GameRules(
        name="TRUE NIGHTMARE",
        allow_basic_powerups=False,
        allow_any_items=False,
        allow_pets=False,
        stat_cap=9,
        ban_full_fire=True,
        reset_run_on_death=False,
        enable_corner_sliding=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.10,
        projectile_speed_multiplier=1.10,
        enemy_hp_multiplier=1.50,
        powerup_drop_chance=0.0,
    ),
}


def apply_og_mode(rules: GameRules, plus: bool = False) -> GameRules:
    """Combina a dificuldade base com a regra pré-partida OG MODE ou OG MODE+."""
    tier = "og_plus" if plus else "og"
    suffix = "OG MODE+" if plus else "OG MODE"

    if not rules.allow_any_items:
        allow_pets = False
    else:
        allow_pets = False if plus else True

    return GameRules(
        name=f"{rules.name} + {suffix}",
        allow_basic_powerups=rules.allow_basic_powerups,
        allow_any_items=rules.allow_any_items,
        allow_pets=allow_pets,
        stat_cap=rules.stat_cap,
        ban_full_fire=rules.ban_full_fire,
        og_tier=tier,
        reset_run_on_death=rules.reset_run_on_death,
        enable_corner_sliding=True,
        has_stage_timer=rules.has_stage_timer,
        enemy_speed_multiplier=rules.enemy_speed_multiplier,
        projectile_speed_multiplier=rules.projectile_speed_multiplier,
        enemy_hp_multiplier=rules.enemy_hp_multiplier,
        powerup_drop_chance=rules.powerup_drop_chance,
    )

def choose_difficulty_and_mode(
    screen=None,
    preset_key: str = "normal",
    og_mode: bool = False,
    og_plus: bool = False,
) -> GameRules:
    """
    Retorna o objeto GameRules configurado com o preset e modificador OG.
    Mantém o carregamento direto dos mapas sem travar o fluxo durante a migração.
    """
    key = (preset_key or "normal").strip().lower().replace(" ", "_")
    base_rules = DIFFICULTY_PRESETS.get(key, DIFFICULTY_PRESETS["normal"])

    if og_plus:
        return apply_og_mode(base_rules, plus=True)
    if og_mode:
        return apply_og_mode(base_rules, plus=False)

    return base_rules