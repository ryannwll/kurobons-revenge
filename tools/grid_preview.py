"""Desenha uma grade numerada em cima de uma sheet pra voce descobrir (coluna, linha).

    python tools/grid_preview.py assets/sprites/kurobon_sheet.png 32
    python tools/grid_preview.py assets/sprites/itens.png 17 --h 17 --out itens_grade.png

Abre o PNG gerado e le os numeros "linha,coluna" de cada celula.
Sprites que cruzam a linha da grade = estao FORA da grade: use SpriteSheet.trim().
Precisa de: pip install pillow
"""

import argparse

from PIL import Image, ImageDraw


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("cell", type=int, help="largura da celula em pixels")
    ap.add_argument("--h", type=int, default=None, help="altura da celula (padrao = largura)")
    ap.add_argument("--zoom", type=int, default=3)
    ap.add_argument("--out", default="grade_preview.png")
    a = ap.parse_args()

    ch = a.h or a.cell
    im = Image.open(a.image).convert("RGBA")
    z = a.zoom
    out = Image.new("RGBA", (im.width * z, im.height * z), (120, 120, 120, 255))
    out.alpha_composite(im.resize((im.width * z, im.height * z), Image.NEAREST))
    d = ImageDraw.Draw(out)
    for r in range(im.height // ch + 1):
        for c in range(im.width // a.cell + 1):
            x, y = c * a.cell * z, r * ch * z
            d.rectangle((x, y, x + a.cell * z - 1, y + ch * z - 1), outline=(255, 255, 0, 255))
            d.text((x + 2, y + 1), f"{r},{c}", fill=(255, 255, 0, 255))
    out.save(a.out)
    print("salvo:", a.out)


if __name__ == "__main__":
    main()