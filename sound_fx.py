"""Zero-dependency Windows audio helpers: synthesized bonk/corner SFX + looped MP3/WAV music via MCI."""

from __future__ import annotations

import ctypes
import glob
import json
import math
import os
import random
import struct
import threading
import wave
import winsound

winmm = ctypes.windll.winmm
MUSIC_ALIAS = "femme_roomba_bgm"
VOICE_ALIAS = "femme_roomba_voice"
SFX_ALIAS = "femme_roomba_sfx"
_mci_lock = threading.Lock()


def _mci_cmd(cmd: str) -> int:
    with _mci_lock:
        try:
            buf = ctypes.create_unicode_buffer(256)
            return int(winmm.mciSendStringW(cmd, buf, 255, None))
        except Exception:
            return -1


def _write_wav(path: str, samples: list[float], sample_rate: int = 22050) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for s in samples:
            v = max(-1.0, min(1.0, s))
            frames.extend(struct.pack("<h", int(v * 32767)))
        wf.writeframes(bytes(frames))


def ensure_sfx_files(audio_dir: str) -> tuple[str, str]:
    """Generate soft cute bonk.wav and cheer_corner.wav if missing."""
    os.makedirs(audio_dir, exist_ok=True)
    bonk_path = os.path.join(audio_dir, "bonk.wav")
    corner_path = os.path.join(audio_dir, "corner_hit.wav")
    sr = 22050

    if not os.path.isfile(bonk_path):
        dur = 0.085
        n = int(sr * dur)
        samples = []
        for i in range(n):
            t = i / sr
            # Soft rubbery pitch drop (squeak-bonk)
            freq = 520.0 * math.exp(-t * 14.0) + 140.0
            env = math.sin(math.pi * min(1.0, t / 0.008)) * math.exp(-t * 28.0)
            samples.append(0.32 * env * math.sin(2.0 * math.pi * freq * t))
        _write_wav(bonk_path, samples, sr)

    if not os.path.isfile(corner_path):
        # Cheerful tiny C6-E6-G6-C7 sparkle chime
        notes = [(1046.5, 0.0, 0.14), (1318.5, 0.07, 0.16), (1568.0, 0.14, 0.18), (2093.0, 0.21, 0.28)]
        total_dur = 0.55
        n = int(sr * total_dur)
        samples = [0.0] * n
        for freq, start, ndur in notes:
            s_idx = int(start * sr)
            e_idx = min(n, int((start + ndur) * sr))
            for i in range(s_idx, e_idx):
                t = (i - s_idx) / sr
                env = min(1.0, t / 0.008) * math.exp(-t * 9.0)
                samples[i] += 0.22 * env * math.sin(2.0 * math.pi * freq * t)
        _write_wav(corner_path, samples, sr)

    return bonk_path, corner_path


def play_sfx(path: str, volume: int = 100, channel: str = "sfx") -> None:
    """Play a WAV/MP3 sound on an independent MCI channel ('sfx' or 'voice') with 0..100 volume."""
    if not path or not os.path.isfile(path):
        return
    vol = max(0, min(100, int(volume)))
    if vol <= 0:
        return
    alias = VOICE_ALIAS if channel == "voice" else SFX_ALIAS
    _mci_cmd(f"stop {alias}")
    _mci_cmd(f"close {alias}")
    rc = _mci_cmd(f'open "{path}" type mpegvideo alias {alias}')
    if rc == 0:
        _mci_cmd(f"setaudio {alias} volume to {vol * 10}")
        _mci_cmd(f"play {alias}")
        return
    try:
        winsound.PlaySound(
            path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        )
    except Exception:
        pass


def set_channel_volume(channel: str, volume: int) -> None:
    vol = max(0, min(100, int(volume)))
    alias = VOICE_ALIAS if channel == "voice" else SFX_ALIAS
    _mci_cmd(f"setaudio {alias} volume to {vol * 10}")


def stop_sfx_channels() -> None:
    for alias in (VOICE_ALIAS, SFX_ALIAS):
        _mci_cmd(f"stop {alias}")
        _mci_cmd(f"close {alias}")


class GameAudioBank:
    """Maps pet events to extracted game SE / ME / Voice WAVs, with exact synced dialogue lines."""

    def __init__(
        self,
        audio_dir: str,
        fallback_bonk: str,
        fallback_corner: str,
        voice_lines_path: str | None = None,
    ) -> None:
        self.audio_dir = audio_dir
        self.fallback_bonk = fallback_bonk
        self.fallback_corner = fallback_corner
        self._last_picked: dict[str, str] = {}
        self.pools: dict[str, list[str]] = {}
        self.voice_lines: dict[str, dict[str, str]] = {}
        self._load_voice_lines(voice_lines_path)
        self._scan()

    def _load_voice_lines(self, path: str | None) -> None:
        if not path or not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.voice_lines = data
        except Exception:
            self.voice_lines = {}

    def _existing(self, *rel_paths: str) -> list[str]:
        out: list[str] = []
        for rp in rel_paths:
            p = os.path.join(self.audio_dir, rp)
            if os.path.isfile(p):
                out.append(p)
        return out

    def _glob(self, pattern: str, require_line: bool = False) -> list[str]:
        paths = sorted(glob.glob(os.path.join(self.audio_dir, pattern)))
        if require_line and self.voice_lines:
            filtered = [p for p in paths if os.path.splitext(os.path.basename(p))[0] in self.voice_lines]
            if filtered:
                return filtered
        return paths

    def _scan(self) -> None:
        self.pools = {
            "bonk": self._existing("se/Bodyfall.wav", "se/PutGlass.wav"),
            "throw": self._existing("se/ClickHand.wav", "se/FocusGlass.wav", "se/Bodyfall.wav"),
            "drop_drink": self._existing("se/PutGlass.wav", "se/SelectGlass.wav"),
            "drink": self._glob("voice/BATTLE_D-HIGH_*.wav", require_line=True)
            or self._existing("se/Drinking.wav", "se/DrinkingReaction.wav"),
            "puke": self._glob("voice/BATTLE_WIN_*.wav", require_line=True)
            or self._existing("se/KeyPuke.wav", "se/PaperPuke.wav", "se/LEVEL4_OVERKILL_PUKE_SE.wav"),
            "cheers": self._glob("voice/BATTLE_CHEERS_*.wav", require_line=True)
            or self._existing("se/CheersReaction.wav", "se/GainCoins.wav"),
            "corner": self._glob("voice/BATTLE_CHEERS_*.wav", require_line=True)
            or self._existing("se/CheersReaction.wav", "se/GainCoins.wav", "me/me001.wav"),
            "click": (
                self._glob("voice/BAR_TALK_*.wav", require_line=True)
                + self._glob("voice/BAR_F_*.wav", require_line=True)
                + self._glob("voice/BATTLE_B-CONFIRM_*.wav", require_line=True)
            )
            or self._existing("se/ClickButton.wav"),
            "ambush": (
                self._glob("voice/BATTLE_B-CONFIRM_*.wav", require_line=True)
                + self._glob("voice/BATTLE_B-CHOICE_*.wav", require_line=True)
            )
            or self._existing("se/DoorBell.wav", "se/CheersReaction.wav"),
            "roulette_open": self._glob("voice/BATTLE_B-CHOICE_*.wav", require_line=True)
            or self._existing("se/SelectGlass.wav"),
            "roulette_win": self._glob("voice/BATTLE_WIN_*.wav", require_line=True)
            or self._existing("se/GainCoins.wav", "se/CheersReaction.wav"),
            "roulette_lose": (
                self._glob("voice/BATTLE_B-CONFIRM_*.wav", require_line=True)
                + self._glob("voice/BATTLE_D-HIGH_*.wav", require_line=True)
            )
            or self._existing("se/LoseCoins.wav"),
            "break": (
                self._glob("voice/BAR_F_*.wav", require_line=True)
                + self._glob("voice/BATTLE_CHEERS_*.wav", require_line=True)
            )
            or self._existing("me/me001.wav", "me/me002.wav", "se/DoorBell.wav"),
            "achievement": self._existing("me/me001.wav", "me/me007.wav", "se/GainCoins.wav"),
            "bell": self._existing("se/DoorBell.wav", "se/CheersReaction.wav"),
            "cointoss": self._existing("se/Cointoss.wav", "se/ClickButton.wav"),
            "cointoss_done": self._existing("se/Cointoss_Decided.wav", "se/GainCoins.wav"),
            "headpat": self._existing(
                "voice/BATTLE_B-CANCEL_PHASE000_000.wav",   # Hee hee.
                "voice/BATTLE_B-CONFIRM_PHASE000_000.wav",  # Hee hee.
                "voice/BATTLE_D-HIGH_PHASE000_000.wav",     # Mmm!
                "voice/BATTLE_B-CONFIRM_PHASE000_020.wav",  # Nice!
                "voice/BATTLE_B-CONFIRM_PHASE020_030.wav",  # Yay!
                "voice/BATTLE_D-HIGH_PHASE040_010.wav",     # Ahaha!
            )
            or self._existing("se/ClickButton.wav"),
            "wakeup": self._existing(
                "voice/BATTLE_D-LOW_PHASE040_000.wav",      # Huh?
                "voice/BATTLE_B-CANCEL_PHASE020_010.wav",   # Oh?
                "voice/BATTLE_D-LOW_PHASE000_000.wav",      # Hmm?
                "voice/BATTLE_D-LOW_PHASE040_010.wav",      # Mm?
            )
            or self._existing("se/ClickButton.wav"),
            "short_vocal": self._existing(
                "voice/BATTLE_B-CANCEL_PHASE000_000.wav",   # Hee hee.
                "voice/BATTLE_B-CONFIRM_PHASE000_000.wav",  # Hee hee.
                "voice/BATTLE_B-CANCEL_PHASE020_010.wav",   # Oh?
                "voice/BATTLE_B-CONFIRM_PHASE000_020.wav",  # Nice!
                "voice/BATTLE_B-CONFIRM_PHASE000_030.wav",  # Okay!
                "voice/BATTLE_B-CONFIRM_PHASE020_030.wav",  # Yay!
                "voice/BATTLE_CHEERS_PHASE020_040.wav",     # Yaaay!
                "voice/BATTLE_CHEERS_PHASE020_050.wav",     # Whoo whoo!
                "voice/BATTLE_CHEERS_PHASE040_040.wav",     # Ahahaha!
                "voice/BATTLE_D-HIGH_PHASE000_000.wav",     # Mmm!
                "voice/BATTLE_D-HIGH_PHASE040_010.wav",     # Ahaha!
                "voice/BATTLE_D-HIGH_PHASE040_020.wav",     # Hahaha!
                "voice/BATTLE_D-LOW_PHASE000_000.wav",      # Hmm?
                "voice/BATTLE_D-LOW_PHASE000_010.wav",      # Hmm.
                "voice/BATTLE_D-LOW_PHASE000_020.wav",      # Meh.
                "voice/BATTLE_D-LOW_PHASE000_030.wav",      # Aww.
                "voice/BATTLE_D-LOW_PHASE040_000.wav",      # Huh?
                "voice/BATTLE_D-LOW_PHASE040_010.wav",      # Mm?
                "voice/BATTLE_BOTTLE_PHASE000_480.wav",     # Ta-daaa!
                "voice/BATTLE_TRICK_PUKEYKISS_000.wav",     # Darling...?
            )
            or self._existing("se/ClickButton.wav"),
        }

    def pick(self, event: str) -> str:
        pool = self.pools.get(event)
        if not pool:
            return self.fallback_corner if event in ("corner", "cheers", "roulette_win", "achievement", "break") else self.fallback_bonk
        if len(pool) == 1:
            return pool[0]
        bags = getattr(self, "_bags", None)
        if bags is None:
            bags = {}
            self._bags = bags
        bag = bags.get(event)
        if not bag:
            bag = list(pool)
            random.shuffle(bag)
            last = self._last_picked.get(event)
            if last and len(bag) > 1 and bag[-1] == last:
                bag[0], bag[-1] = bag[-1], bag[0]
            bags[event] = bag
        chosen = bag.pop()
        self._last_picked[event] = chosen
        return chosen

    def get_line_for_path(self, wav_path: str, lang: str = "en") -> str | None:
        if not wav_path or not self.voice_lines:
            return None
        stem = os.path.splitext(os.path.basename(wav_path))[0]
        entry = self.voice_lines.get(stem)
        if not entry:
            return None
        if lang == "jp":
            return entry.get("jp") or entry.get("en")
        return entry.get("en") or entry.get("jp")

    def is_voice_path(self, wav_path: str) -> bool:
        norm = wav_path.replace("\\", "/").lower()
        return "/voice/" in norm

    def play(
        self,
        event: str,
        lang: str = "en",
        play_audio: bool = True,
        voice_volume: int = 85,
        sfx_volume: int = 80,
    ) -> str | None:
        path = self.pick(event)
        if play_audio:
            is_v = self.is_voice_path(path)
            play_sfx(
                path,
                volume=voice_volume if is_v else sfx_volume,
                channel="voice" if is_v else "sfx",
            )
        return self.get_line_for_path(path, lang=lang)


def find_default_music(audio_dir: str) -> str | None:
    if not os.path.isdir(audio_dir):
        return None
    for folder in (audio_dir, os.path.join(audio_dir, "bgm")):
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            low = name.lower()
            if low in ("bonk.wav", "corner_hit.wav"):
                continue
            if low.endswith((".mp3", ".wav", ".wma")):
                return os.path.join(folder, name)
    return None


class MusicPlayer:
    """Loop background MP3/WAV via Windows built-in WinMM MCI with live volume control."""

    def __init__(self) -> None:
        self.playing_path: str | None = None
        self.volume: int = 70  # 0..100
        self.paused: bool = False

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(100, int(volume)))
        if self.playing_path:
            _mci_cmd(f"setaudio {MUSIC_ALIAS} volume to {self.volume * 10}")

    def play_loop(self, path: str, volume: int | None = None) -> bool:
        if not path or not os.path.isfile(path):
            return False
        if volume is not None:
            self.volume = max(0, min(100, int(volume)))
        self.stop()
        rc = _mci_cmd(f'open "{path}" type mpegvideo alias {MUSIC_ALIAS}')
        if rc != 0:
            rc = _mci_cmd(f'open "{path}" alias {MUSIC_ALIAS}')
            if rc != 0:
                return False
        _mci_cmd(f"setaudio {MUSIC_ALIAS} volume to {self.volume * 10}")
        rc_play = _mci_cmd(f"play {MUSIC_ALIAS} repeat")
        if rc_play != 0:
            _mci_cmd(f"play {MUSIC_ALIAS}")
        self.playing_path = path
        self.paused = False
        return True

    def pause(self) -> None:
        if self.playing_path and not self.paused:
            _mci_cmd(f"pause {MUSIC_ALIAS}")
            self.paused = True

    def resume(self) -> None:
        if self.playing_path and self.paused:
            _mci_cmd(f"setaudio {MUSIC_ALIAS} volume to {self.volume * 10}")
            rc = _mci_cmd(f"resume {MUSIC_ALIAS}")
            if rc != 0:
                _mci_cmd(f"play {MUSIC_ALIAS} repeat")
            self.paused = False

    def stop(self) -> None:
        _mci_cmd(f"stop {MUSIC_ALIAS}")
        _mci_cmd(f"close {MUSIC_ALIAS}")
        self.playing_path = None
        self.paused = False
