"""Package optional audio packs (SFX, BGM, Voice) into ZIP archives for GitHub Releases.

Each ZIP preserves the top-level ``audio/`` folder so users can simply extract
any chosen pack directly into the application folder (next to ``run_roomba.bat``).

Usage:
    python pack_audio_releases.py
    python pack_audio_releases.py --out dist/audio_packs
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import zipfile
from typing import Iterable, Tuple

PACKS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("audio-sfx.zip", ("se", "me")),
    ("audio-bgm.zip", ("bgm",)),
    ("audio-voice.zip", ("voice",)),
)

# Extensions already compressed — storing avoids wasting CPU with zero size gain.
ALREADY_COMPRESSED_EXTS = {".mp3", ".ogg", ".opus", ".aac", ".m4a", ".flac"}


def iter_pack_files(audio_root: str, subdirs: Iterable[str]) -> list[Tuple[str, str]]:
    """Return sorted list of (abs_path, arcname) pairs under ``audio/<subdir>/...``."""
    items: list[Tuple[str, str]] = []
    for sub in subdirs:
        sub_path = os.path.join(audio_root, sub)
        if not os.path.isdir(sub_path):
            print(f"  [WARN] Missing folder: {sub_path}")
            continue
        for dirpath, _dirnames, filenames in os.walk(sub_path):
            for fname in sorted(filenames):
                abs_path = os.path.join(dirpath, fname)
                rel_from_audio = os.path.relpath(abs_path, audio_root)
                arcname = os.path.join("audio", rel_from_audio).replace("\\", "/")
                items.append((abs_path, arcname))
    return items


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_pack(audio_root: str, out_dir: str, zip_name: str, subdirs: Tuple[str, ...]) -> None:
    files = iter_pack_files(audio_root, subdirs)
    if not files:
        print(f"[SKIP] {zip_name}: no files found in {subdirs}")
        return

    out_path = os.path.join(out_dir, zip_name)
    raw_bytes = 0
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for abs_path, arcname in files:
            raw_bytes += os.path.getsize(abs_path)
            ext = os.path.splitext(abs_path)[1].lower()
            comp = zipfile.ZIP_STORED if ext in ALREADY_COMPRESSED_EXTS else zipfile.ZIP_DEFLATED
            zf.write(abs_path, arcname=arcname, compress_type=comp)

    zip_bytes = os.path.getsize(out_path)
    digest = sha256_file(out_path)
    print(
        f"[OK] {zip_name:<18} | {len(files):>3} files | "
        f"{raw_bytes / (1024 * 1024):>6.1f} MB -> {zip_bytes / (1024 * 1024):>6.1f} MB | "
        f"sha256: {digest[:12]}..."
    )


def main() -> int:
    repo_root = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Build optional audio ZIP packs for GitHub Releases.")
    parser.add_argument(
        "--audio-dir",
        default=os.path.join(repo_root, "audio"),
        help="Path to the source audio/ directory (default: ./audio)",
    )
    parser.add_argument(
        "--out",
        default=os.path.join(repo_root, "dist", "audio_packs"),
        help="Output directory for generated ZIP archives (default: ./dist/audio_packs)",
    )
    args = parser.parse_args()

    if not os.path.isdir(args.audio_dir):
        print(f"[ERROR] Audio directory not found: {args.audio_dir}", file=sys.stderr)
        return 1

    os.makedirs(args.out, exist_ok=True)
    print(f"Source : {args.audio_dir}")
    print(f"Output : {args.out}\n")

    for zip_name, subdirs in PACKS:
        build_pack(args.audio_dir, args.out, zip_name, subdirs)

    print("\nDone! Upload the generated ZIP files as assets on your GitHub Release.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
