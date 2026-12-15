"""Constantes globais de configuração, geometria da grade e balanceamento."""

# ---------------------------------------------------------------------------
# Geometria da Janela e da Grade
# ---------------------------------------------------------------------------
TILE_SIZE: int = 48
COLS: int = 13
ROWS: int = 11

HUD_HEIGHT: int = 48
GAME_HEIGHT: int = ROWS * TILE_SIZE

WIDTH: int = COLS * TILE_SIZE
HEIGHT: int = GAME_HEIGHT + HUD_HEIGHT

FPS: int = 60
TITLE: str = "Kurobon's Revenge - alpha 0.9"

# ---------------------------------------------------------------------------
# Identificadores de Células da Arena
# ---------------------------------------------------------------------------
TILE_FLOOR: int = 0
TILE_HARD_WALL: int = 1
TILE_SOFT_BLOCK: int = 2
TILE_EXIT: int = 3
SOLID_TILES: tuple[int, ...] = (TILE_HARD_WALL, TILE_SOFT_BLOCK)

# ---------------------------------------------------------------------------
# Paleta de Cores (RGB)
# ---------------------------------------------------------------------------
BACKGROUND_COLOR: tuple[int, int, int] = (25, 25, 30)
WALL_COLOR: tuple[int, int, int] = (100, 100, 115)
FLOOR_COLOR: tuple[int, int, int] = (45, 130, 65)
HARD_WALL_COLOR: tuple[int, int, int] = (100, 100, 115)
GRID_COLOR: tuple[int, int, int] = (45, 45, 52)
SOFT_BLOCK_COLOR: tuple[int, int, int] = (160, 95, 55)
EXIT_COLOR: tuple[int, int, int] = (80, 180, 255)

# ---------------------------------------------------------------------------
# Configurações do Jogador
# ---------------------------------------------------------------------------
PLAYER_COLOR: tuple[int, int, int] = (70, 210, 255)
PLAYER_SPEED: int = 4

INITIAL_LIVES: int = 3
INITIAL_BOMBS: int = 1
INITIAL_FIRE: int = 1
INITIAL_SPEED: int = 1

MAX_BOMBS_LIMIT: int = 9
MAX_FIRE_LIMIT: int = 9
MAX_SPEED_LIMIT: int = 9

# ---------------------------------------------------------------------------
# Configurações de Bombas e Explosões
# ---------------------------------------------------------------------------
BOMB_COLOR: tuple[int, int, int] = (255, 20, 20)
BOMB_FUSE_TIME: int = 2600       # Milissegundos até a detonação automática
BOMB_RANGE: int = 1
EXPLOSION_COLOR: tuple[int, int, int] = (255, 200, 50)
EXPLOSION_DURATION: int = 480    # Milissegundos de duração da chama ativa

# ---------------------------------------------------------------------------
# Configurações de Power-Ups
# ---------------------------------------------------------------------------
POWERUP_DROP_CHANCE: float = 0.35
POWERUP_COLORS: dict[str, tuple[int, int, int]] = {
    "bomb": (60, 130, 255),
    "fire": (255, 90, 50),
    "speed": (80, 230, 120),
}
POWERUP_BORDER_COLOR: tuple[int, int, int] = (255, 255, 255)

# ---------------------------------------------------------------------------
# Configurações da Barra Superior (HUD)
# ---------------------------------------------------------------------------
HUD_BG_COLOR: tuple[int, int, int] = (22, 22, 30)
HUD_TEXT_COLOR: tuple[int, int, int] = (240, 240, 245)
HUD_ACCENT_COLOR: tuple[int, int, int] = (80, 180, 255)

# ---------------------------------------------------------------------------
# Configurações de Inimigos
# ---------------------------------------------------------------------------
ENEMY_COLOR: tuple[int, int, int] = (220, 60, 140)
ENEMY_SPEED: float = 1.8