# tools/fix_gloves.py
import os
from PIL import Image

OUT_DIR = "assets/sprites/boss_black"


def split_components_y(img: Image.Image):
    """Separa ilhas verticais já limpas (com canal alfa) usando apenas Pillow."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()

    # Descobre quais linhas Y têm pelo menos 1 pixel não-transparente
    active_rows = []
    for y in range(h):
        if any(px[x, y][3] > 0 for x in range(w)):
            active_rows.append(y)

    if not active_rows:
        return []

    # Agrupa linhas contíguas separadas por linhas 100% transparentes
    groups = []
    start = prev = active_rows[0]
    for y in active_rows[1:]:
        if y == prev + 1:
            prev = y
        else:
            groups.append((start, prev + 1))
            start = prev = y
    groups.append((start, prev + 1))

    parts = []
    for y0, y1 in groups:
        # Acha os limites X (esquerda e direita) dentro dessa faixa vertical
        min_x, max_x = w, 0
        for y in range(y0, y1):
            for x in range(w):
                if px[x, y][3] > 0:
                    if x < min_x:
                        min_x = x
                    if x + 1 > max_x:
                        max_x = x + 1
        if min_x < max_x:
            parts.append(img.crop((min_x, y0, max_x, y1)))

    return parts


def main():
    diag_path = os.path.join(OUT_DIR, "glove_diag.png")
    old_gv_path = os.path.join(OUT_DIR, "glove_v.png")

    if os.path.exists(diag_path):
        parts = split_components_y(Image.open(diag_path))
        print(f"Encontradas {len(parts)} peças em glove_diag.png")
        if len(parts) >= 3:
            parts[0].save(os.path.join(OUT_DIR, "shoulder.png"))
            parts[1].save(os.path.join(OUT_DIR, "glove_v.png"))
            parts[2].save(os.path.join(OUT_DIR, "glove_h.png"))
            print("Salvos: shoulder.png, glove_v.png, glove_h.png")

    arm_h_path = os.path.join(OUT_DIR, "arm_h.png")
    if not os.path.exists(arm_h_path) and os.path.exists(old_gv_path):
        parts2 = split_components_y(Image.open(old_gv_path))
        if len(parts2) >= 2:
            parts2[-1].save(arm_h_path)
            print("Salvo: arm_h.png")

    if os.path.exists(diag_path):
        os.remove(diag_path)
        print("Removido glove_diag.png misturado.")


if __name__ == "__main__":
    main()