"""Pré-visualização interativa e calibrador de montagem do Black Bomberman (fase 1-7)."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import pygame

from src.boss_black import (
    DEFEAT_FRAMES,
    GIANT_DEPTH_TILES,
    GIANT_WIDTH_TILES,
    load_assembly_config,
    load_black_boss_sprites,
)
from src.settings import TILE_SIZE

T = TILE_SIZE


def save_assembly_config(cfg: dict) -> str:
    path = os.path.join(ROOT_DIR, "assets", "sprites", "boss_black", "assembly.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return path


def bring_window_to_front_mac() -> None:
    if sys.platform == "darwin":
        try:
            subprocess.Popen(
                [
                    "osascript",
                    "-e",
                    f'tell application "System Events" to set frontmost of every process whose unix id is {os.getpid()} to true',
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass


def main() -> None:
    pygame.init()
    screen = pygame.display.set_mode((1160, 780))
    pygame.display.set_caption("Debug Preview - Montagem Completa Black Bomberman")
    bring_window_to_front_mac()

    clock = pygame.time.Clock()
    font = pygame.font.SysFont("monospace", 13)
    title_font = pygame.font.SysFont("monospace", 16, bold=True)

    sprites = load_black_boss_sprites(ROOT_DIR)
    print("=== SPRITES ENCONTRADOS ===", sorted(sprites.keys()), flush=True)

    cap_candidates = [k for k in sorted(sprites.keys()) if k.startswith("cap_") or "giant" in k]
    if not cap_candidates:
        cap_candidates = sorted(sprites.keys())

    cfg = load_assembly_config(ROOT_DIR)
    # Garante campos extras de sprite e ângulo diagonal
    cfg["vertical"].setdefault("glove_spr", "glove_v")
    cfg["vertical"].setdefault("cap_top_spr", "cap_front")
    cfg["vertical"].setdefault("cap_bot_spr", "cap_back")
    cfg["side"].setdefault("glove_spr", "glove_v")
    cfg["side"].setdefault("cap_spr", "cap_tilt")
    cfg["side"].setdefault("arm2_front", 0.25)
    cfg["side"].setdefault("arm2_y", 0.65)
    cfg["diag"].setdefault("cap_spr", "cap_tilt")
    cfg["diag"].setdefault("body_angle", 35)

    cache: dict[tuple, pygame.Surface] = {}

    modes = ("vertical", "side", "diag")
    mode_idx = 0
    part = "glove"  # "shoulder" | "arm" | "glove" | "cap"
    active_corner = "TL"
    tick = 0
    status_msg = "[TAB] Modo | [1] Ombro [2] Braco [3] Luva [4] Capsula | Setas: Mover | [N/M] Trocar Sprite | [S] Salvar"

    def spr(name: str, w: int, h: int, flip_x: bool = False, flip_y: bool = False, angle: float = 0.0):
        base = sprites.get(name)
        if base is None:
            return None
        key = (name, w, h, flip_x, flip_y, round(angle, 1))
        img = cache.get(key)
        if img is None:
            img = pygame.transform.scale(base, (w, h))
            if flip_x or flip_y:
                img = pygame.transform.flip(img, flip_x, flip_y)
            if angle != 0.0:
                img = pygame.transform.rotate(img, angle)
            cache[key] = img
        return img

    def draw_grid_box(cx: int, cy: int, label: str, highlight: bool = False) -> None:
        r = pygame.Rect(0, 0, T * 4, T * 4)
        r.center = (cx, cy)
        pygame.draw.rect(screen, (36, 44, 58), r)
        for gx in range(r.left, r.right + 1, T):
            pygame.draw.line(screen, (52, 64, 82), (gx, r.top), (gx, r.bottom))
        for gy in range(r.top, r.bottom + 1, T):
            pygame.draw.line(screen, (52, 64, 82), (r.left, gy), (r.right, gy))
        border_col = (255, 210, 90) if highlight else (95, 115, 145)
        pygame.draw.rect(screen, border_col, r, 2)
        txt = font.render(label, True, (220, 230, 245))
        screen.blit(txt, (r.left + 6, r.top + 4))

    def draw_robot_pose(cx: int, cy: int, facing: str) -> None:
        W, D = int(GIANT_WIDTH_TILES * T), int(GIANT_DEPTH_TILES * T)
        if facing in ("top", "bottom"):
            v = cfg["vertical"]
            fy = 1 if facing == "top" else -1
            body = spr("giant_down", W, D, flip_y=(facing == "bottom"))
            if body:
                screen.blit(body, body.get_rect(center=(cx, cy)))

            gl_spr_name = v.get("glove_spr", "glove_v")
            for sign in (-1, 1):
                for p_name, spr_name, fx_cond, fy_cond in (
                    ("shoulder", "shoulder", sign < 0, fy < 0),
                    ("arm", "arm_h", sign < 0, fy < 0),
                    ("glove", gl_spr_name, sign < 0, fy < 0),
                ):
                    sz = int(T * v[f"{p_name}_size"])
                    px = round(cx + sign * T * v[f"{p_name}_dx"])
                    py = round(cy + fy * T * v[f"{p_name}_dy"])
                    im = spr(spr_name, sz, sz, flip_x=fx_cond, flip_y=fy_cond)
                    if im:
                        screen.blit(im, im.get_rect(center=(px, py)))

            cap_sz = int(T * v["cap_size"])
            cap_name = v["cap_top_spr"] if facing == "top" else v["cap_bot_spr"]
            cap = spr(cap_name, cap_sz, cap_sz)
            if cap:
                screen.blit(cap, cap.get_rect(center=(round(cx + T * v["cap_dx"]), round(cy + fy * T * v["cap_dy"]))))
        else:
            s = cfg["side"]
            fx = 1 if facing == "left" else -1
            flip_side = facing == "left"
            body = spr("giant_side", D, W, flip_x=flip_side)
            if body:
                screen.blit(body, body.get_rect(center=(cx, cy)))

            cap_sz = int(T * s["cap_size"])
            cap = spr(s.get("cap_spr", "cap_tilt"), cap_sz, cap_sz, flip_x=flip_side)
            if cap:
                screen.blit(cap, cap.get_rect(center=(round(cx + fx * T * s["cap_dx"]), round(cy + T * s["cap_dy"]))))

            # Dois braços laterais (ombro + luva acoplada em ambos os lados do corpo)
            gl_spr_name = s.get("glove_spr", "glove_v")
            for side_sign in (-1, 1):
                y_mult = side_sign
                for p_name, spr_name, f_cond in (
                    ("shoulder", "shoulder", flip_side),
                    ("arm", "arm_h", flip_side),
                    ("glove", gl_spr_name, flip_side),
                ):
                    sz = int(T * s[f"{p_name}_size"])
                    px = round(cx + fx * T * s[f"{p_name}_front"])
                    py = round(cy + y_mult * T * abs(s[f"{p_name}_y"]))
                    im = spr(spr_name, sz, sz, flip_x=f_cond, flip_y=(side_sign < 0))
                    if im:
                        screen.blit(im, im.get_rect(center=(px, py)))

    def draw_diag_pose(cx: int, cy: int, cname: str) -> None:
        W, D = int(GIANT_WIDTH_TILES * T), int(GIANT_DEPTH_TILES * T)
        dcfg = cfg["diag"]
        flips = dcfg[cname]
        fx, fy = flips["flip_x"], flips["flip_y"]

        # Ângulo do corpo acompanhando o canto diagonal
        base_ang = dcfg.get("body_angle", 35)
        ang_map = {"TL": base_ang, "TR": -base_ang, "BL": -base_ang, "BR": base_ang}
        body = spr("giant_down", W, D, flip_y=fy, angle=ang_map[cname])
        if body:
            screen.blit(body, body.get_rect(center=(cx, cy)))

        sz = int(T * dcfg.get("arms_size", 3.1))
        ax = round(cx + (-1 if fx else 1) * T * dcfg["arms_dx"])
        ay = round(cy + (-1 if fy else 1) * T * dcfg["arms_dy"])
        arms = spr("giant_diag", sz, sz, flip_x=fx, flip_y=fy)
        if arms:
            screen.blit(arms, arms.get_rect(center=(ax, ay)))

        cap_sz = int(T * dcfg["cap_size"])
        cap_x = round(cx + (-1 if fx else 1) * T * dcfg["cap_dx"])
        cap_y = round(cy + (-1 if fy else 1) * T * dcfg["cap_dy"])
        cap = spr(dcfg.get("cap_spr", "cap_tilt"), cap_sz, cap_sz, flip_x=flips.get("cap_flip_x", fx))
        if cap:
            screen.blit(cap, cap.get_rect(center=(cap_x, cap_y)))

    def cycle_sprite(delta: int) -> None:
        nonlocal status_msg
        mode = modes[mode_idx]
        if part == "glove" and mode in ("vertical", "side"):
            cur = cfg[mode].get("glove_spr", "glove_v")
            nxt = "glove_h" if cur == "glove_v" else "glove_v"
            cfg[mode]["glove_spr"] = nxt
            status_msg = f"Luva ({mode}): {nxt}"
        elif part == "cap":
            if mode == "vertical":
                key = "cap_top_spr" if active_corner in ("TL", "TR") else "cap_bot_spr"
                cur = cfg["vertical"].get(key, "cap_front")
                idx = (cap_candidates.index(cur) + delta) % len(cap_candidates) if cur in cap_candidates else 0
                cfg["vertical"][key] = cap_candidates[idx]
                status_msg = f"Capsula {key}: {cap_candidates[idx]}"
            else:
                cur = cfg[mode].get("cap_spr", "cap_tilt")
                idx = (cap_candidates.index(cur) + delta) % len(cap_candidates) if cur in cap_candidates else 0
                cfg[mode]["cap_spr"] = cap_candidates[idx]
                status_msg = f"Capsula ({mode}): {cap_candidates[idx]}"

    running = True
    while running:
        tick += 1
        mode = modes[mode_idx]
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_TAB:
                    mode_idx = (mode_idx + 1) % len(modes)
                elif event.key == pygame.K_1:
                    part = "shoulder"
                elif event.key == pygame.K_2:
                    part = "arm"
                elif event.key == pygame.K_3:
                    part = "glove"
                elif event.key == pygame.K_4:
                    part = "cap"
                elif event.key in (pygame.K_q, pygame.K_w, pygame.K_e, pygame.K_r):
                    active_corner = {
                        pygame.K_q: "TL",
                        pygame.K_w: "TR",
                        pygame.K_e: "BL",
                        pygame.K_r: "BR",
                    }[event.key]
                elif event.key == pygame.K_x:
                    cfg["diag"][active_corner]["flip_x"] = not cfg["diag"][active_corner]["flip_x"]
                elif event.key == pygame.K_y:
                    cfg["diag"][active_corner]["flip_y"] = not cfg["diag"][active_corner]["flip_y"]
                elif event.key == pygame.K_c:
                    cfg["diag"][active_corner]["cap_flip_x"] = not cfg["diag"][active_corner].get("cap_flip_x", False)
                elif event.key == pygame.K_n:
                    cycle_sprite(-1)
                elif event.key == pygame.K_m:
                    cycle_sprite(1)
                elif event.key == pygame.K_z:
                    cfg["diag"]["body_angle"] = (cfg["diag"].get("body_angle", 35) - 5) % 360
                    status_msg = f"Angulo corpo diagonal: {cfg['diag']['body_angle']} graus"
                elif event.key == pygame.K_v:
                    cfg["diag"]["body_angle"] = (cfg["diag"].get("body_angle", 35) + 5) % 360
                    status_msg = f"Angulo corpo diagonal: {cfg['diag']['body_angle']} graus"
                elif event.key == pygame.K_s:
                    saved = save_assembly_config(cfg)
                    status_msg = f"Salvo em: {saved}"
                elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
                    dx = -0.05 if event.key == pygame.K_LEFT else (0.05 if event.key == pygame.K_RIGHT else 0.0)
                    dy = -0.05 if event.key == pygame.K_UP else (0.05 if event.key == pygame.K_DOWN else 0.0)
                    if mode == "vertical":
                        cfg["vertical"][f"{part}_dx"] = round(cfg["vertical"][f"{part}_dx"] + dx, 2)
                        cfg["vertical"][f"{part}_dy"] = round(cfg["vertical"][f"{part}_dy"] + dy, 2)
                    elif mode == "side":
                        if part == "cap":
                            cfg["side"]["cap_dx"] = round(cfg["side"]["cap_dx"] + dx, 2)
                            cfg["side"]["cap_dy"] = round(cfg["side"]["cap_dy"] + dy, 2)
                        else:
                            cfg["side"][f"{part}_front"] = round(cfg["side"][f"{part}_front"] + dx, 2)
                            cfg["side"][f"{part}_y"] = round(cfg["side"][f"{part}_y"] + dy, 2)
                    else:  # diag
                        if part == "cap":
                            cfg["diag"]["cap_dx"] = round(cfg["diag"]["cap_dx"] + dx, 2)
                            cfg["diag"]["cap_dy"] = round(cfg["diag"]["cap_dy"] + dy, 2)
                        else:
                            cfg["diag"]["arms_dx"] = round(cfg["diag"]["arms_dx"] + dx, 2)
                            cfg["diag"]["arms_dy"] = round(cfg["diag"]["arms_dy"] + dy, 2)

        screen.fill((22, 27, 36))

        ortho = [
            ("TOPO (parede sup.)", 150, 150, "top", mode == "vertical"),
            ("BAIXO (parede inf.)", 390, 150, "bottom", mode == "vertical"),
            ("ESQUERDA (parede esq.)", 150, 390, "left", mode == "side"),
            ("DIREITA (parede dir.)", 390, 390, "right", mode == "side"),
        ]
        for lbl, cx, cy, f, hi in ortho:
            draw_grid_box(cx, cy, lbl, highlight=hi)
            draw_robot_pose(cx, cy, f)

        corners = [
            ("TL [Q]", 680, 150, "TL"),
            ("TR [W]", 920, 150, "TR"),
            ("BL [E]", 680, 390, "BL"),
            ("BR [R]", 920, 390, "BR"),
        ]
        for lbl, cx, cy, cname in corners:
            draw_grid_box(cx, cy, f"Canto {lbl}", highlight=(mode == "diag" and active_corner == cname))
            draw_diag_pose(cx, cy, cname)

        # Lista os 33 sprites disponíveis na pasta para referência rápida
        list_box = pygame.Rect(30, 520, 500, 165)
        pygame.draw.rect(screen, (32, 38, 50), list_box, border_radius=8)
        pygame.draw.rect(screen, (80, 98, 125), list_box, 2, border_radius=8)
        screen.blit(font.render("Sprites carregados (use [4] Capsula ou [3] Luva + [N/M] para ciclar):", True, (220, 230, 245)), (40, 528))
        all_names = sorted(sprites.keys())
        for row_i in range(0, len(all_names), 4):
            line = " | ".join(all_names[row_i : row_i + 4])
            screen.blit(font.render(line, True, (165, 195, 225)), (40, 548 + (row_i // 4) * 16))

        # Preview derrota Forma 2
        anim_box = pygame.Rect(560, 520, 480, 165)
        pygame.draw.rect(screen, (36, 44, 58), anim_box, border_radius=8)
        pygame.draw.rect(screen, (95, 115, 145), anim_box, 2, border_radius=8)
        screen.blit(font.render("Derrota Forma 2 (Ejecao -> 3 Quicadas -> Curativo):", True, (220, 230, 245)), (572, 528))

        cycle = (tick % 210) / 210.0
        wreck_x, wreck_y = 640, 625
        wreck = spr("cap_wreck", int(T * 1.5), int(T * 1.5))
        if wreck:
            screen.blit(wreck, wreck.get_rect(center=(wreck_x, wreck_y)))

        if cycle < 0.62:
            p = cycle / 0.62
            arc = abs(math.sin(p * 3 * math.pi)) * ((1.0 - p) ** 0.7) * (T * 1.45)
            dx_ko = (T * 1.7) * p
            f_idx = min(4, int(p * 10) % 5)
            fname = DEFEAT_FRAMES[f_idx]
        else:
            arc = 0.0
            dx_ko = T * 1.7
            fname = "defeat_5"
        ko = spr(fname, int(T * 1.15), int(T * 1.05))
        if ko:
            screen.blit(ko, ko.get_rect(center=(round(wreck_x + dx_ko), round(wreck_y - arc))))

        info = f"Modo [TAB]: {mode.upper()} | Peca [1/2/3/4]: {part.upper()} | Canto: {active_corner} ([Z/V] Angulo corpo, [N/M] Sprite)"
        screen.blit(title_font.render(info, True, (255, 220, 110)), (24, 705))
        screen.blit(font.render(status_msg, True, (180, 210, 240)), (24, 735))

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()