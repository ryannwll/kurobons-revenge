"""Difficulty presets and OG Mode / OG Mode+ modifiers for Kurobon's Revenge."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GameRules:
    """Immutable rule set governing item pools, movement, timers, and death rules."""

    name: str
    allow_basic_powerups: bool = True     # False em Hyper Hard e Hyper Hard+
    og_tier: str = "none"                 # "none", "og", "og_plus"
    reset_run_on_death: bool = False      # True em Hyper Hard+ e OG Mode+
    enable_corner_sliding: bool = True    # False em OG Mode e OG Mode+
    has_stage_timer: bool = False         # True do Hard para cima (habilita Time Stop)
    enemy_speed_multiplier: float = 1.0
    powerup_drop_chance: float = 0.35


DIFFICULTY_PRESETS: dict[str, GameRules] = {
    "normal": GameRules(
        name="NORMAL",
        allow_basic_powerups=True,
        has_stage_timer=False,
        enemy_speed_multiplier=1.0,
        powerup_drop_chance=0.35,
    ),
    "hard": GameRules(
        name="HARD",
        allow_basic_powerups=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.25,
        powerup_drop_chance=0.25,
    ),
    "hyper_hard": GameRules(
        name="HYPER HARD",
        allow_basic_powerups=False,
        has_stage_timer=True,
        enemy_speed_multiplier=1.35,
        powerup_drop_chance=0.28,
    ),
    "hyper_hard_plus": GameRules(
        name="HYPER HARD+",
        allow_basic_powerups=False,
        reset_run_on_death=True,
        has_stage_timer=True,
        enemy_speed_multiplier=1.35,
        powerup_drop_chance=0.28,
    ),
}


def apply_og_mode(rules: GameRules, plus: bool = False) -> GameRules:
    """Return a new GameRules combining base difficulty with OG Mode or OG Mode+."""
    tier = "og_plus" if plus else "og"
    suffix = "OG MODE+" if plus else "OG MODE"
    return GameRules(
        name=f"{rules.name} + {suffix}",
        allow_basic_powerups=rules.allow_basic_powerups,
        og_tier=tier,
        reset_run_on_death=rules.reset_run_on_death or plus,
        enable_corner_sliding=False,
        has_stage_timer=rules.has_stage_timer,
        enemy_speed_multiplier=rules.enemy_speed_multiplier,
        powerup_drop_chance=rules.powerup_drop_chance,
    )