"""Carregador modular de mapas Tiled (.tmj) para o Pygame (Kurobon's Revenge)."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pygame

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

TILE_SIZE = 48  # 16x16 original escalado 3x para o jogo

# Flags de flip do Tiled (32-bit GID)
FLIPPED_HORIZONTALLY_FLAG = 0x80000000
FLIPPED_VERTICALLY_FLAG = 0x40000000
FLIPPED_DIAGONALLY_FLAG = 0x20000000
GID_MASK = ~(
    FLIPPED_HORIZONTALLY_FLAG | FLIPPED_VERTICALLY_FLAG | FLIPPED_DIAGONALLY_FLAG
)


def apply_tile_flip(surface: pygame.Surface, raw_gid: int) -> pygame.Surface:
    """Aplica flips horizontal, vertical e diagonal conforme as flags do Tiled."""
    flip_h = bool(raw_gid & FLIPPED_HORIZONTALLY_FLAG)
    flip_v = bool(raw_gid & FLIPPED_VERTICALLY_FLAG)
    flip_d = bool(raw_gid & FLIPPED_DIAGONALLY_FLAG)

    if not (flip_h or flip_v or flip_d):
        return surface

    surf = surface.copy()
    if flip_d:
        surf = pygame.transform.rotate(surf, -90)
        surf = pygame.transform.flip(surf, True, False)
    if flip_h:
        surf = pygame.transform.flip(surf, True, False)
    if flip_v:
        surf = pygame.transform.flip(surf, False, True)
    return surf


_apply_flip = apply_tile_flip


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    candidate_local = (base_dir / p).resolve()
    if candidate_local.exists():
        return candidate_local
    candidate_root = (ROOT_DIR / p).resolve()
    if candidate_root.exists():
        return candidate_root
    return candidate_local


def _slice_sheet_to_tiles(
    sheet_path: Path,
    tile_w: int,
    tile_h: int,
    margin: int = 0,
    spacing: int = 0,
    columns: int | None = None,
    tilecount: int | None = None,
) -> list[pygame.Surface]:
    if not sheet_path.exists():
        print(f"[AVISO] Imagem do tileset não encontrada: {sheet_path}")
        return []

    raw_sheet = pygame.image.load(str(sheet_path))
    sheet = raw_sheet.convert_alpha() if pygame.display.get_surface() else raw_sheet
    sheet_w, sheet_h = sheet.get_size()

    if columns is None or columns <= 0:
        usable_w = max(0, sheet_w - 2 * margin + spacing)
        columns = max(1, usable_w // max(1, tile_w + spacing))

    usable_h = max(0, sheet_h - 2 * margin + spacing)
    rows = max(1, usable_h // max(1, tile_h + spacing))
    max_tiles = tilecount if tilecount is not None else columns * rows

    tiles: list[pygame.Surface] = []
    for idx in range(max_tiles):
        col = idx % columns
        row = idx // columns
        x = margin + col * (tile_w + spacing)
        y = margin + row * (tile_h + spacing)
        if x + tile_w > sheet_w or y + tile_h > sheet_h:
            break
        sub = sheet.subsurface(pygame.Rect(x, y, tile_w, tile_h)).copy()
        scaled = pygame.transform.scale(sub, (TILE_SIZE, TILE_SIZE))
        tiles.append(scaled)

    return tiles


def _load_external_tsx(tsx_path: Path) -> dict[str, Any]:
    tree = ET.parse(tsx_path)
    root = tree.getroot()

    tile_w = int(root.attrib.get("tilewidth", 16))
    tile_h = int(root.attrib.get("tileheight", 16))
    margin = int(root.attrib.get("margin", 0))
    spacing = int(root.attrib.get("spacing", 0))
    columns = int(root.attrib["columns"]) if "columns" in root.attrib else None
    tilecount = int(root.attrib["tilecount"]) if "tilecount" in root.attrib else None

    image_el = root.find("image")
    image_source = image_el.attrib.get("source", "") if image_el is not None else ""
    img_path = _resolve_path(tsx_path.parent, image_source)

    tiles = _slice_sheet_to_tiles(
        img_path,
        tile_w=tile_w,
        tile_h=tile_h,
        margin=margin,
        spacing=spacing,
        columns=columns,
        tilecount=tilecount,
    )
    return {"tiles": tiles, "img_path": img_path}


def _load_tilesets(tmj_data: dict[str, Any], tmj_dir: Path) -> dict[int, pygame.Surface]:
    tiles_by_gid: dict[int, pygame.Surface] = {}

    for ts in tmj_data.get("tilesets", []):
        firstgid = int(ts.get("firstgid", 1))

        if "source" in ts:
            tsx_path = _resolve_path(tmj_dir, ts["source"])
            if not tsx_path.exists():
                print(f"[AVISO] Tileset externo não encontrado: {tsx_path}")
                continue
            if tsx_path.suffix.lower() == ".tsx":
                info = _load_external_tsx(tsx_path)
                tiles = info["tiles"]
            elif tsx_path.suffix.lower() in (".tsj", ".json"):
                with tsx_path.open("r", encoding="utf-8") as f:
                    tsj = json.load(f)
                img_path = _resolve_path(tsx_path.parent, tsj.get("image", ""))
                tiles = _slice_sheet_to_tiles(
                    img_path,
                    tile_w=int(tsj.get("tilewidth", 16)),
                    tile_h=int(tsj.get("tileheight", 16)),
                    margin=int(tsj.get("margin", 0)),
                    spacing=int(tsj.get("spacing", 0)),
                    columns=tsj.get("columns"),
                    tilecount=tsj.get("tilecount"),
                )
            else:
                print(f"[AVISO] Formato de tileset não suportado: {tsx_path}")
                continue
        else:
            img_path = _resolve_path(tmj_dir, ts.get("image", ""))
            tiles = _slice_sheet_to_tiles(
                img_path,
                tile_w=int(ts.get("tilewidth", 16)),
                tile_h=int(ts.get("tileheight", 16)),
                margin=int(ts.get("margin", 0)),
                spacing=int(ts.get("spacing", 0)),
                columns=ts.get("columns"),
                tilecount=ts.get("tilecount"),
            )

        for offset, tile_surf in enumerate(tiles):
            tiles_by_gid[firstgid + offset] = tile_surf

    return tiles_by_gid


def _parse_properties(raw_props: list[dict[str, Any]] | None) -> dict[str, Any]:
    if not raw_props:
        return {}
    return {item["name"]: item.get("value") for item in raw_props if "name" in item}


def load_tiled_map(tmj_path: str | Path) -> dict[str, Any]:
    """Lê um arquivo .tmj do Tiled e devolve grid, tiles por GID, objetos e superfície."""
    path = Path(tmj_path).resolve()
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    cols = int(data.get("width", 16))
    rows = int(data.get("height", 13))
    map_props = _parse_properties(data.get("properties"))

    tiles_by_gid = _load_tilesets(data, path.parent)

    tile_layers: dict[str, list[list[int]]] = {}
    ordered_visible_layers: list[tuple[str, list[list[int]]]] = []
    objects: list[dict[str, Any]] = []

    for layer in data.get("layers", []):
        layer_type = layer.get("type")
        layer_name = layer.get("name", "layer")
        is_visible = bool(layer.get("visible", True))

        if layer_type == "tilelayer":
            raw_data = layer.get("data", [])
            grid: list[list[int]] = []
            for r in range(rows):
                row_vals: list[int] = []
                for c in range(cols):
                    idx = r * cols + c
                    val = int(raw_data[idx]) if idx < len(raw_data) else 0
                    row_vals.append(val)
                grid.append(row_vals)

            tile_layers[layer_name] = grid
            if is_visible:
                ordered_visible_layers.append((layer_name, grid))

        elif layer_type == "objectgroup":
            layer_props = _parse_properties(layer.get("properties"))
            scale_factor = TILE_SIZE / max(1, int(data.get("tilewidth", 16)))
            for obj in layer.get("objects", []):
                obj_props = _parse_properties(obj.get("properties"))
                objects.append(
                    {
                        "id": obj.get("id"),
                        "name": obj.get("name", ""),
                        "type": obj.get("type") or obj.get("class") or "",
                        "layer": layer_name,
                        "x": float(obj.get("x", 0.0)) * scale_factor,
                        "y": float(obj.get("y", 0.0)) * scale_factor,
                        "width": float(obj.get("width", 0.0)) * scale_factor,
                        "height": float(obj.get("height", 0.0)) * scale_factor,
                        "properties": {**layer_props, **obj_props},
                    }
                )

    surface = pygame.Surface((cols * TILE_SIZE, rows * TILE_SIZE), pygame.SRCALPHA)
    drawn_tiles = 0

    for _, grid in ordered_visible_layers:
        for r, row in enumerate(grid):
            for c, raw_gid in enumerate(row):
                if raw_gid == 0:
                    continue
                clean_gid = raw_gid & GID_MASK
                base_tile = tiles_by_gid.get(clean_gid)
                if base_tile is None:
                    continue
                tile_surf = apply_tile_flip(base_tile, raw_gid)
                surface.blit(tile_surf, (c * TILE_SIZE, r * TILE_SIZE))
                drawn_tiles += 1

    return {
        "cols": cols,
        "rows": rows,
        "tile_size": TILE_SIZE,
        "properties": map_props,
        "tile_layers": tile_layers,
        "tiles_by_gid": tiles_by_gid,
        "objects": objects,
        "surface": surface,
        "drawn_tiles": drawn_tiles,
    }


def _find_test_tmj() -> Path | None:
    search_roots = [
        ROOT_DIR / "assets" / "maps",
        ROOT_DIR / "assets",
        ROOT_DIR,
    ]
    found: list[Path] = []
    for folder in search_roots:
        if folder.exists():
            found.extend(sorted(folder.rglob("*.tmj")))
    return found[0] if found else None


if __name__ == "__main__":
    pygame.init()

    test_tmj = _find_test_tmj()
    print("Arquivo .tmj encontrado:", test_tmj)

    if test_tmj is None or not test_tmj.exists():
        print("[ERRO] Nenhum arquivo .tmj encontrado no projeto.")
        pygame.quit()
        raise SystemExit(1)

    loaded = load_tiled_map(test_tmj)
    print(f"Grid: {loaded['cols']}x{loaded['rows']} | TILE_SIZE: {loaded['tile_size']}")
    print("Camadas:", list(loaded["tile_layers"].keys()))
    print("Total de tiles fatiados em tiles_by_gid:", len(loaded["tiles_by_gid"]))
    print("Total de tiles desenhados na surface:", loaded["drawn_tiles"])

    width, height = loaded["surface"].get_size()
    screen = pygame.display.set_mode((max(1, width), max(1, height)))
    pygame.display.set_caption(f"Tiled Loader Test - {test_tmj.name}")

    clock = pygame.time.Clock()
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        screen.fill((18, 22, 30))
        screen.blit(loaded["surface"], (0, 0))
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()