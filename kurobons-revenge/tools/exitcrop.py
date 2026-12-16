from pathlib import Path
import sys
from PIL import Image

PROJECT_ROOT = Path("/Users/mac/Documents/VScode/Kurobon's Revenge/kurobons-revenge")
SHEET_PATH = PROJECT_ROOT / "assets" / "sprites" / "exitgate.png"
DEFAULT_OUT = PROJECT_ROOT / "assets" / "sprites" / "exit.png"


def _resolve_sheet(sheet_path: str | Path | None) -> Path:
    if sheet_path is not None:
        p = Path(sheet_path).expanduser()
        if p.is_file():
            return p
        raise FileNotFoundError(f"Imagem não encontrada em: {p}")

    if SHEET_PATH.is_file():
        return SHEET_PATH

    raise FileNotFoundError(f"Imagem não encontrada em: {SHEET_PATH}")


def extract_exit_gate(
    sheet_path: str | Path | None = None,
    out_path: str | Path = DEFAULT_OUT,
) -> None:
    src = _resolve_sheet(sheet_path)

    img = Image.open(src).convert("RGBA")
    w, h = img.size
    pixels = img.load()

    # Foca apenas na região superior direita onde ficam os dois blocos azuis
    # (parando bem antes do texto "EXIT GATE")
    start_x = int(w * 0.45)
    end_y = int(h * 0.16)

    def is_bg(r: int, g: int, b: int, a: int) -> bool:
        if a == 0:
            return True
        # Magenta / rosa do sheet
        if r > 180 and g < 90 and b > 150:
            return True
        # Branco / cinza claro de fundo fora dos blocos
        if r > 220 and g > 220 and b > 220:
            return True
        return False

    pts = [
        (x, y)
        for y in range(0, end_y)
        for x in range(start_x, w)
        if not is_bg(*pixels[x, y])
    ]

    if not pts:
        raise RuntimeError("Não foi possível localizar o bloco EXIT GATE.")

    min_x = min(p[0] for p in pts)
    max_x = max(p[0] for p in pts)
    min_y = min(p[1] for p in pts)
    max_y = max(p[1] for p in pts)

    # Mantém os dois quadros lado a lado para animação alternada
    crop = img.crop((min_x, min_y, max_x + 1, max_y + 1)).copy()

    c_pixels = crop.load()
    for cy in range(crop.height):
        for cx in range(crop.width):
            r, g, b, a = c_pixels[cx, cy]
            if is_bg(r, g, b, a):
                c_pixels[cx, cy] = (0, 0, 0, 0)

    out_file = Path(out_path).expanduser()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    crop.save(out_file)
    print(f"Usando: {src}")
    print(f"Salvo em: {out_file} ({crop.width}x{crop.height})")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    extract_exit_gate(arg)