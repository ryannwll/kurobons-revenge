import os
import sys
import pygame

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_PATH = os.path.join(BASE_DIR, "assets", "sprites", "sheet_raw.png")
OUT_PATH = os.path.join(BASE_DIR, "assets", "sprites", "kurobon_clean.png")

pygame.init()
pygame.display.set_mode((1, 1))

raw = pygame.image.load(RAW_PATH).convert_alpha()
w, h = raw.get_size()

# 1. Bloco superior central (Black Bomberman): 1/3 a 2/3 da largura, metade superior da altura
start_x, end_x = w // 3, (w * 2) // 3
sub_h = h // 2
rw, rh = end_x - start_x, sub_h
region = pygame.Surface((rw, rh), pygame.SRCALPHA)

for y in range(rh):
    for x in range(rw):
        c = raw.get_at((start_x + x, y))
        if c.a == 0 or (c.r < 12 and c.g < 12 and c.b < 12) or (c.r > 245 and c.g > 245 and c.b > 245):
            region.set_at((x, y), (0, 0, 0, 0))
        elif (c.r + c.g + c.b) <= 180:
            region.set_at((x, y), (105, 112, 135, 255))
        else:
            region.set_at((x, y), (c.r, c.g, c.b, 255))

# 2. Cria máscara dilatada (raio 2px) APENAS para unir cabeça + tronco + pés do MESMO boneco
# (a distância entre dois bonecos vizinhos na sheet é >= 6px, então nunca mistura dois bonecos!)
mask = [[False] * rw for _ in range(rh)]
for y in range(rh):
    for x in range(rw):
        if region.get_at((x, y)).a > 0:
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < rw and 0 <= ny < rh:
                        mask[ny][nx] = True

# 3. Encontra o retângulo exato de cada boneco inteiro
visited = [[False] * rw for _ in range(rh)]
boxes = []
for y in range(rh):
    for x in range(rw):
        if mask[y][x] and not visited[y][x]:
            stack = [(x, y)]
            visited[y][x] = True
            min_x = max_x = x
            min_y = max_y = y
            while stack:
                cx, cy = stack.pop()
                if cx < min_x: min_x = cx
                if cx > max_x: max_x = cx
                if cy < min_y: min_y = cy
                if cy > max_y: max_y = cy
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < rw and 0 <= ny < rh and mask[ny][nx] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            stack.append((nx, ny))
            # Remove a margem de dilatação de 2px
            bx = max(0, min_x + 2)
            by = max(0, min_y + 2)
            bw = max(1, (max_x - 2) - bx + 1)
            bh = max(1, (max_y - 2) - by + 1)
            if bw >= 4 and bh >= 6:
                boxes.append((bx, by, bw, bh))

# 4. Agrupa por linhas reais (tolerância vertical de 12px) e ordena da esquerda para a direita
boxes.sort(key=lambda b: b[1] + b[3] / 2.0)
rows = []
for box in boxes:
    cy = box[1] + box[3] / 2.0
    placed = False
    for row in rows:
        rcy = row[0][1] + row[0][3] / 2.0
        if abs(rcy - cy) < 12:
            row.append(box)
            placed = True
            break
    if not placed:
        rows.append([box])

for row in rows:
    row.sort(key=lambda b: b[0])

# 5. Coloca cada sprite intacto na sua posição (col, row) em células 24x28
COLS = 11
ROWS = len(rows)
CELL_W, CELL_H = 24, 28
out = pygame.Surface((COLS * CELL_W, ROWS * CELL_H), pygame.SRCALPHA)

for r_idx, row in enumerate(rows):
    for c_idx, (bx, by, bw, bh) in enumerate(row[:COLS]):
        sprite = region.subsurface(pygame.Rect(bx, by, min(bw, CELL_W), min(bh, CELL_H)))
        dx = (c_idx * CELL_W) + (CELL_W - sprite.get_width()) // 2
        dy = (r_idx * CELL_H) + (CELL_H - sprite.get_height())
        out.blit(sprite, (dx, dy))

pygame.image.save(out, OUT_PATH)
print(f"Extraídas {ROWS} linhas com sucesso!")

# 6. Mostra o preview para você confirmar visualmente
ZOOM = 2
font = pygame.font.SysFont("monospace", 10, bold=True)
win_w, win_h = out.get_width() * ZOOM, out.get_height() * ZOOM
screen = pygame.display.set_mode((win_w, win_h))
pygame.display.set_caption("Conferencia - Kurobon Inteiro (24x28)")
scaled = pygame.transform.scale(out, (win_w, win_h))

running = True
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            running = False
    screen.fill((28, 32, 38))
    screen.blit(scaled, (0, 0))
    for r in range(ROWS):
        for c in range(COLS):
            rect = pygame.Rect(c * CELL_W * ZOOM, r * CELL_H * ZOOM, CELL_W * ZOOM, CELL_H * ZOOM)
            pygame.draw.rect(screen, (255, 60, 60), rect, 1)
            screen.blit(font.render(f"{c},{r}", True, (255, 255, 0)), (rect.x + 2, rect.y + 2))
    pygame.display.flip()

pygame.quit()
sys.exit()
