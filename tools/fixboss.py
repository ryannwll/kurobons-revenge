import os
import sys
import pygame

pygame.init()
pygame.display.set_mode((1, 1))

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
target_name = "TurboGrafx-16 - Bomberman - Playable Characters - Bomberman.png"

candidates = []
if len(sys.argv) > 1:
    candidates.append(sys.argv[1])

candidates.extend([
    os.path.join(base_dir, "assets", "sprites", target_name),
    os.path.join(base_dir, "assets", target_name),
    os.path.join(base_dir, target_name),
    os.path.expanduser(os.path.join("~", "Downloads", target_name)),
    os.path.expanduser(os.path.join("~", "Desktop", target_name)),
])

sheet_path = next((p for p in candidates if os.path.isfile(p)), None)

if sheet_path is None:
    # Busca recursiva rápida dentro do projeto e da pasta Downloads
    search_roots = [
        base_dir,
        os.path.expanduser(os.path.join("~", "Downloads")),
        os.path.expanduser(os.path.join("~", "Desktop")),
    ]
    for root in search_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _, filenames in os.walk(root):
            for fname in filenames:
                if "Bomberman" in fname and fname.lower().endswith(".png"):
                    sheet_path = os.path.join(dirpath, fname)
                    break
            if sheet_path:
                break
        if sheet_path:
            break

if sheet_path is None:
    raise FileNotFoundError(
        f"Não encontrei '{target_name}' nos caminhos padrão. "
        f"Passe o caminho direto: python3 tools/fixboss.py \"/caminho/da/imagem.png\""
    )

print("Usando spritesheet:", sheet_path)

out_dir = os.path.join(base_dir, "assets", "sprites")
os.makedirs(out_dir, exist_ok=True)
out_path = os.path.join(out_dir, "boss_dragon.png")

sheet = pygame.image.load(sheet_path).convert_alpha()
w, h = sheet.get_size()

crop_rect = pygame.Rect(0, int(h * 0.22), int(w * 0.65), int(h * 0.10))
cropped = sheet.subsurface(crop_rect).copy()

bg_key = cropped.get_at((0, 0))
cropped.set_colorkey(bg_key)

pygame.image.save(cropped, out_path)
print("Salvo em:", out_path)
pygame.quit()