"""Zero-dependency Windows audio helpers: synthesized bonk/corner SFX + looped MP3/WAV music via MCI."""

from __future__ import annotations

import ctypes
import math
import os
import struct
import wave
import winsound

winmm = ctypes.windll.winmm
MUSIC_ALIAS = "femme_roomba_bgm"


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


def play_sfx(path: str) -> None:
    if not path or not os.path.isfile(path):
        return
    try:
        winsound.PlaySound(
            path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        )
    except Exception:
        pass


def find_default_music(audio_dir: str) -> str | None:
    if not os.path.isdir(audio_dir):
        return None
    for name in sorted(os.listdir(audio_dir)):
        low = name.lower()
        if low in ("bonk.wav", "corner_hit.wav"):
            continue
        if low.endswith((".mp3", ".wav", ".wma")):
            return os.path.join(audio_dir, name)
    return None


class MusicPlayer:
    """Loop background MP3/WAV via Windows built-in WinMM MCI."""

    def __init__(self) -> None:
        self.playing_path: str | None = None

    def _mci(self, cmd: str) -> int:
        try:
            buf = ctypes.create_unicode_buffer(256)
            return int(winmm.mciSendStringW(cmd, buf, 255, None))
        except Exception:
            return -1

    def play_loop(self, path: str) -> bool:
        if not path or not os.path.isfile(path):
            return False
        self.stop()
        # Quote path for spaces/unicode
        ext = os.path.splitext(path)[1].lower()
        mci_type = "mpegvideo" if ext == ".mp3" else "waveaudio"
        rc = self._mci(f'open "{path}" type {mci_type} alias {MUSIC_ALIAS}')
        if rc != 0:
            # Retry auto-detect type
            rc = self._mci(f'open "{path}" alias {MUSIC_ALIAS}')
            if rc != 0:
                return False
        rc_play = self._mci(f"play {MUSIC_ALIAS} repeat")
        if rc_play != 0:
            # Some waveaudio drivers ignore 'repeat' — fall back to plain play
            self._mci(f"play {MUSIC_ALIAS}")
        self.playing_path = path
        return True

    def stop(self) -> None:
        self._mci(f"stop {MUSIC_ALIAS}")
        self._mci(f"close {MUSIC_ALIAS}")
        self.playing_path = None
