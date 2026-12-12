"""Corta as variantes do Kabuki da kabuki_raw.png em sheets limpas e iguais.

    python tools/cut_kabuki.py blue      -> assets/sprites/kabuki_blue_sheet.png
    python tools/cut_kabuki.py --all     -> gera as 6 variantes
    python tools/cut_kabuki.py --list

A kabuki_raw.png tem 2 grupos de 3 variantes (cada uma com 6 colunas de frames 32x32):
    grupo de cima  (y=0)   : white, yellow, red
    grupo de baixo (y=240) : blue, green, brown
(o grupo de baixo tem ainda 2 linhas extras de efeito/spawn que este script ignora)

Todas saem com o MESMO layout 6 colunas x 6 linhas (192x192), cada celula 32x32:
    linha 0: andar PRA BAIXO    (col 0 parado, cols 1-2 passos, 3-5 outras poses)
    linha 1: andar PRA CIMA
    linha 2: andar pra ESQUERDA
    linha 3: andar pra DIREITA
    linha 4: cols 0-2 machucado/sentado | cols 3-5 aneis de explosao (fora do centro: use trim)
    linha 5: col 0 parado | cols 1-2 caindo/voando

Dica: o boneco tem so ~16px de largura, na esquerda da celula (igual ao Bomberman).
Entao funciona direto com SpriteSheet(path, cell=32, scale=3, pad_x=8, src_w=24).

Precisa de: pip install pillow
"""

import os
import sys

from PIL import Image

BLOCK_W = 192        # 6 colunas x 32
BLOCK_H = 192        # 6 linhas x 32
STRIP_ROWS = 3       # faixa de pixels de "paleta" no topo de cada variante: apagada

# nome -> (x, y) do canto superior esquerdo da variante na kabuki_raw.png
VARIANTS = {
    "white":  (0, 0),
    "yellow": (192, 0),
    "red":    (384, 0),
    "blue":   (0, 240),
    "green":  (192, 240),
    "brown":  (384, 240),
}


def cut(sheet: Image.Image, name: str, out_dir: str) -> str:
    x, y = VARIANTS[name]
    block = sheet.crop((x, y, x + BLOCK_W, y + BLOCK_H))
    for px in range(block.width):
        for py in range(STRIP_ROWS):
            block.putpixel((px, py), (0, 0, 0, 0))
    out = os.path.join(out_dir, f"kabuki_{name}_sheet.png")
    block.save(out)
    return out


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] == "--list":
        print("variantes:", ", ".join(VARIANTS))
        return
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(base, "assets", "sprites")
    # convert("RGBA") mantem a transparencia original (nao mexa nas cores!)
    sheet = Image.open(os.path.join(out_dir, "kabuki_raw.png")).convert("RGBA")

    names = list(VARIANTS) if sys.argv[1] == "--all" else [sys.argv[1]]
    for n in names:
        if n not in VARIANTS:
            sys.exit(f"variante '{n}' nao existe. Opcoes: {', '.join(VARIANTS)}")
        print("salvo:", cut(sheet, n, out_dir))


if __name__ == "__main__":
    main()