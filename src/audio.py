"""Gerenciador de áudio para Kurobon's Revenge (apenas arquivos reais: SFX + OST)."""

from __future__ import annotations

import os
import pygame

TRACK_ALIASES: dict[str, tuple[str, ...]] = {
    "menu": ("menu",),
    "world_1": ("world_1", "w1-ost", "w1_ost"),
    "world_2": ("world_2", "w2-ost", "w2_ost"),
    "boss_default": ("boss_default", "w1-boss", "w1_boss"),
    "boss_1-6": ("boss_1-6", "w1-boss", "w1_boss"),
    "w1-ost": ("w1-ost", "world_1"),
    "w1-boss": ("w1-boss", "boss_default"),
    "w2-boss": ("w2-boss", "boss_default"),
}


def _stage_candidate_keys(
    stage_code: str,
    is_boss: bool = False,
) -> list[str]:
    """Ordena as chaves da OST da mais específica para a mais genérica."""
    code = (stage_code or "").strip().lower()
    world = code.split("-", 1)[0] if "-" in code else ""

    keys: list[str] = []
    if is_boss:
        if code:
            keys.append(f"boss_{code}")
        if world:
            keys.append(f"w{world}-boss")
            keys.append(f"boss_world_{world}")
        keys.append("boss_default")
    if code:
        keys.append(f"stage_{code}")
    if world:
        keys.append(f"world_{world}")
        keys.append(f"w{world}-ost")
    keys.append("stage_default")
    return keys


class AudioManager:
    """Gerencia SFX curtos (Sound) e OST em streaming (mixer.music) sem fallback sintético."""

    AUDIO_EXTS: tuple[str, ...] = (".ogg", ".wav")

    def __init__(self) -> None:
        self.enabled = False
        self.muted = False
        self.current_track: str | None = None
        self.current_track_path: str | None = None
        self.sfx: dict[str, pygame.mixer.Sound] = {}
        self._track_paths: dict[str, str | None] = {}
        self._last_play_ms: dict[str, int] = {}

        if not self._init_mixer():
            return

        self._load_sfx()
        print(f"[AUDIO] init={pygame.mixer.get_init()} | sfx={list(self.sfx.keys())}")

    def _init_mixer(self) -> bool:
        configs = (
            {"frequency": 44100, "size": -16, "channels": 2, "buffer": 2048},
            {"frequency": 22050, "size": -16, "channels": 2, "buffer": 2048},
            {},
        )
        last_exc: Exception | None = None
        for cfg in configs:
            try:
                if pygame.mixer.get_init() is not None:
                    pygame.mixer.quit()
                pygame.mixer.init(**cfg)
                pygame.mixer.set_num_channels(16)
                pygame.mixer.music.set_volume(0.65)
                self.enabled = True
                return True
            except Exception as exc:
                last_exc = exc
        print(f"[AUDIO] desabilitado: {last_exc}")
        self.enabled = False
        return False

    def _base_dir(self) -> str:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _find_audio_file(self, *rel_bases: str) -> str | None:
        root = self._base_dir()
        for rel_base in rel_bases:
            for ext in self.AUDIO_EXTS:
                full = os.path.join(root, rel_base + ext)
                if os.path.isfile(full):
                    return full
        return None

    def _load_sfx(self) -> None:
        sfx_map = {
            "menu_move": ("assets/audio/sfx/menu_move", "assets/audio/menu_move"),
            "menu_confirm": ("assets/audio/sfx/menu_confirm", "assets/audio/menu_confirm"),
            "bomb_place": ("assets/audio/sfx/bomb_place", "assets/audio/bomb_place"),
            "bomb_explode": ("assets/audio/sfx/bomb_explode", "assets/audio/bomb_explode"),
        }
        for key, paths in sfx_map.items():
            found = self._find_audio_file(*paths)
            if not found:
                continue
            try:
                snd = pygame.mixer.Sound(found)
                snd.set_volume(0.75)
                self.sfx[key] = snd
            except Exception as exc:
                print(f"[AUDIO] falha SFX '{key}' ({found}): {exc}")

    def _resolve_track_path(self, key: str) -> str | None:
        if key in self._track_paths:
            return self._track_paths[key]

        candidates = TRACK_ALIASES.get(key, (key,))
        rel_bases: list[str] = []
        for name in candidates:
            rel_bases.append(f"assets/audio/ost/{name}")
            rel_bases.append(f"assets/audio/{name}")

        found = self._find_audio_file(*rel_bases)
        self._track_paths[key] = found
        return found

    def play_sfx(self, name: str, cooldown_ms: int = 60) -> None:
        if not self.enabled or self.muted:
            return
        snd = self.sfx.get(name)
        if snd is None:
            return
        now = pygame.time.get_ticks()
        last = self._last_play_ms.get(name, -999999)
        if now - last < cooldown_ms:
            return
        self._last_play_ms[name] = now
        snd.play()

    def play_music(
        self,
        track_name: str,
        fade_ms: int = 180,
        force_restart: bool = False,
    ) -> None:
        if not self.enabled:
            return
        path = self._resolve_track_path(track_name)
        if path is None:
            print(f"[AUDIO] faixa não encontrada: {track_name}")
            return

        if (
            not force_restart
            and self.current_track_path == path
            and pygame.mixer.music.get_busy()
        ):
            return

        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(path)
            self.current_track = track_name
            self.current_track_path = path
            print(f"[AUDIO] tocando OST '{track_name}' -> {path}")
            if not self.muted:
                if fade_ms > 0:
                    pygame.mixer.music.play(loops=-1, fade_ms=fade_ms)
                else:
                    pygame.mixer.music.play(loops=-1)
        except Exception as exc:
            print(f"[AUDIO] falha OST '{track_name}' ({path}): {exc}")

    def play_stage_music(
        self,
        stage_code: str,
        is_boss: bool = False,
        force_restart: bool = False,
    ) -> None:
        if not self.enabled:
            return
        for key in _stage_candidate_keys(stage_code, is_boss=is_boss):
            if self._resolve_track_path(key) is not None:
                self.play_music(key, force_restart=force_restart)
                return
        print(f"[AUDIO] nenhuma OST casou para stage={stage_code!r} boss={is_boss}")

    def restart_music(self, fade_ms: int = 0) -> None:
        if not self.enabled or not self.current_track_path:
            return
        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(self.current_track_path)
            if not self.muted:
                if fade_ms > 0:
                    pygame.mixer.music.play(loops=-1, fade_ms=fade_ms)
                else:
                    pygame.mixer.music.play(loops=-1)
        except Exception as exc:
            print(f"[AUDIO] falha ao reiniciar OST: {exc}")

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if not self.enabled:
            return self.muted
        if self.muted:
            pygame.mixer.music.pause()
        else:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.unpause()
            elif self.current_track_path:
                try:
                    pygame.mixer.music.load(self.current_track_path)
                    pygame.mixer.music.play(loops=-1, fade_ms=120)
                except Exception as exc:
                    print(f"[AUDIO] falha ao retomar OST: {exc}")
        return self.muted


AUDIO = AudioManager()