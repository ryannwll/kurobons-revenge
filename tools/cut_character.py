"""Corta UM personagem da sheet_raw.png e salva um PNG RGBA limpo.

    python tools/cut_character.py black     -> assets/sprites/black_sheet.png
    python tools/cut_character.py --list    -> mostra os personagens disponiveis

A sheet_raw.png tem 6 personagens (blocos de 288x336, 3 colunas x 2 linhas).
Cada bloco usa a MESMA grade de frames 32x32, entao um personagem recortado aqui
funciona com o mesmo codigo do player.py (so muda o arquivo).

Precisa de: pip install pillow
"""

import os
import sys

from PIL import Image

BLOCK_W, BLOCK_H = 288, 336
# nome -> (coluna_do_bloco, linha_do_bloco) na sheet_raw.png
CHARACTERS = {
    "white": (0, 0),
    "black": (1, 0),   # Kurobon
    "red":   (2, 0),
    "blue":  (0, 1),
    "green": (1, 1),
    "steel": (2, 1),
}
STRIP_ROWS = 4  # faixa de pixels de "paleta" no topo de cada bloco: apagada


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] == "--list":
        print("personagens:", ", ".join(CHARACTERS))
        return
    name = sys.argv[1]
    if name not in CHARACTERS:
        sys.exit(f"personagem '{name}' nao existe. Opcoes: {', '.join(CHARACTERS)}")

    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = os.path.join(base, "assets", "sprites", "sheet_raw.png")
    sheet = Image.open(src).convert("RGBA")  # a transparencia ja vem certa do original

    bc, br = CHARACTERS[name]
    block = sheet.crop((bc * BLOCK_W, br * BLOCK_H, (bc + 1) * BLOCK_W, (br + 1) * BLOCK_H))

    # NAO mexa em cores! (o antigo fix.py apagava pixels "quase pretos" e comia o contorno)
    for x in range(block.width):
        for y in range(STRIP_ROWS):
            block.putpixel((x, y), (0, 0, 0, 0))

    out = os.path.join(base, "assets", "sprites", f"{name}_sheet.png")
    block.save(out)
    print(f"salvo: {out} {block.size}")


if __name__ == "__main__":
    main()