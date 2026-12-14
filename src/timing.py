"""Escala de tempo SO para animacoes (nao mexe em movimento nem em regras de jogo).

O main.py informa a duracao do ultimo frame em set_frame_ms(). As animacoes multiplicam seus
incrementos por anim_scale(): a 60 FPS vale 1.0; se o PC cair pra 30 FPS vale 2.0 (a animacao
continua na mesma velocidade real). Sem chamada a set_frame_ms (testes, menu), vale 1.0.
"""

REFERENCE_FPS = 60
_MIN_SCALE = 0.25
_MAX_SCALE = 3.0  # evita "saltos" de animacao depois de uma pausa longa (ex.: voltar do menu)

_scale: float = 1.0


def set_frame_ms(frame_ms: float) -> None:
    """Registra a duracao do ultimo frame (valor devolvido por clock.tick())."""
    global _scale
    if frame_ms <= 0:
        _scale = 1.0
        return
    _scale = max(_MIN_SCALE, min(_MAX_SCALE, frame_ms / (1000.0 / REFERENCE_FPS)))


def anim_scale() -> float:
    """Quantos 'frames de 60 FPS' passaram no ultimo frame real."""
    return _scale
