"""Zero-dependency GitHub Releases auto-updater & optional audio pack installer.

Uses only Python standard library modules so it works identically from source
and inside PyInstaller onefile builds without extra packages.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import webbrowser
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

APP_VERSION = "1.2.0"
GITHUB_REPO = "ducanh040102/femme-roomba-pet"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=10"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
USER_AGENT = f"FemmeSouleRoomba/{APP_VERSION}"

AUDIO_EXTS = (".wav", ".mp3", ".ogg", ".wma", ".flac", ".m4a")
FALLBACK_AUDIO_NAMES = {"bonk.wav", "corner_hit.wav"}


@dataclass(frozen=True)
class PackSpec:
    pack_id: str
    asset_name: str
    subdirs: Tuple[str, ...]
    title_vi: str
    title_en: str
    desc_vi: str
    desc_en: str
    approx_mb: float


AUDIO_PACKS: Tuple[PackSpec, ...] = (
    PackSpec(
        pack_id="sfx",
        asset_name="audio-sfx.zip",
        subdirs=("se", "me"),
        title_vi="Gói Hiệu ứng & Nhạc hiệu (SFX / ME)",
        title_en="Sound Effects & Jingles (SFX / ME)",
        desc_vi="150 hiệu ứng va chạm, ly rượu, chuông, tung xu, thành tựu",
        desc_en="150 sound effects for bonks, glasses, bell, coin toss, achievements",
        approx_mb=36.6,
    ),
    PackSpec(
        pack_id="bgm",
        asset_name="audio-bgm.zip",
        subdirs=("bgm",),
        title_vi="Gói Nhạc nền Gothic Bar (BGM)",
        title_en="Gothic Bar Background Music (BGM)",
        desc_vi="31 bản nhạc nền gốc phát trong Jukebox",
        desc_en="31 original background music tracks for the Jukebox",
        approx_mb=67.6,
    ),
    PackSpec(
        pack_id="voice",
        asset_name="audio-voice.zip",
        subdirs=("voice",),
        title_vi="Gói Lồng tiếng Femme Soule (Voice)",
        title_en="Femme Soule Voice Lines (Voice)",
        desc_vi="709 câu lồng tiếng nhân vật khớp 1:1 với lời thoại",
        desc_en="709 character voice lines synced 1:1 with dialogue",
        approx_mb=240.0,
    ),
)

PACK_BY_ID: Dict[str, PackSpec] = {p.pack_id: p for p in AUDIO_PACKS}


@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str
    has_update: bool
    release_name: str
    release_notes: str
    html_url: str
    exe_asset_name: Optional[str] = None
    exe_download_url: Optional[str] = None
    exe_size: int = 0


@dataclass
class RemotePackAsset:
    pack_id: str
    asset_name: str
    download_url: str
    size: int
    release_tag: str


@dataclass
class PackLocalStatus:
    pack_id: str
    installed: bool
    file_count: int
    total_bytes: int


def parse_version(tag: str) -> Tuple[int, ...]:
    """Parse version string like 'v1.2.0' or '1.1' into an integer tuple."""
    cleaned = (tag or "").strip()
    if cleaned.lower().startswith("v"):
        cleaned = cleaned[1:]
    nums = [int(m) for m in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_tag: str, current_version: str = APP_VERSION) -> bool:
    r = parse_version(remote_tag)
    c = parse_version(current_version)
    n = max(len(r), len(c))
    r_pad = r + (0,) * (n - len(r))
    c_pad = c + (0,) * (n - len(c))
    return r_pad > c_pad


def format_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    mb = num_bytes / (1024 * 1024)
    if mb >= 1.0:
        return f"{mb:.1f} MB"
    kb = num_bytes / 1024
    return f"{kb:.0f} KB"


def is_frozen_exe() -> bool:
    return bool(getattr(sys, "frozen", False))


def can_git_update(app_dir: str) -> bool:
    if is_frozen_exe():
        return False
    if not os.path.isdir(os.path.join(app_dir, ".git")):
        return False
    return shutil.which("git") is not None


def open_releases_page(url: str = RELEASES_PAGE_URL) -> None:
    try:
        webbrowser.open(url)
    except Exception:
        pass


def fetch_releases(timeout: float = 12.0) -> List[dict]:
    """Fetch recent non-draft releases from GitHub API."""
    req = urllib.request.Request(
        RELEASES_API_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not isinstance(data, list):
        return []
    return [r for r in data if isinstance(r, dict) and not r.get("draft", False)]


def check_app_update(
    releases: Optional[List[dict]] = None,
    current_version: str = APP_VERSION,
    timeout: float = 12.0,
) -> UpdateInfo:
    """Check the latest non-prerelease GitHub Release against current_version."""
    if releases is None:
        releases = fetch_releases(timeout=timeout)
    stable = [r for r in releases if not r.get("prerelease", False)]
    target = stable[0] if stable else (releases[0] if releases else None)
    if not target:
        return UpdateInfo(
            current_version=current_version,
            latest_version=current_version,
            has_update=False,
            release_name="",
            release_notes="",
            html_url=RELEASES_PAGE_URL,
        )

    tag = str(target.get("tag_name") or "").strip()
    name = str(target.get("name") or tag).strip()
    body = str(target.get("body") or "").strip()
    html_url = str(target.get("html_url") or RELEASES_PAGE_URL).strip()

    exe_name: Optional[str] = None
    exe_url: Optional[str] = None
    exe_size = 0
    for asset in target.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        aname = str(asset.get("name") or "")
        if aname.lower().endswith(".exe"):
            exe_name = aname
            exe_url = str(asset.get("browser_download_url") or "")
            exe_size = int(asset.get("size") or 0)
            if "femmesouleroomba" in aname.lower():
                break

    return UpdateInfo(
        current_version=current_version,
        latest_version=tag or current_version,
        has_update=is_newer_version(tag, current_version),
        release_name=name,
        release_notes=body,
        html_url=html_url,
        exe_asset_name=exe_name,
        exe_download_url=exe_url,
        exe_size=exe_size,
    )


def resolve_pack_assets(
    releases: Optional[List[dict]] = None,
    timeout: float = 12.0,
) -> Dict[str, RemotePackAsset]:
    """Find the newest release asset for each optional audio pack.

    Searches releases newest-first so newer app releases don't have to re-upload
    large audio ZIPs if they haven't changed.
    """
    if releases is None:
        releases = fetch_releases(timeout=timeout)
    wanted = {p.asset_name.lower(): p.pack_id for p in AUDIO_PACKS}
    found: Dict[str, RemotePackAsset] = {}
    for rel in releases:
        tag = str(rel.get("tag_name") or "")
        for asset in rel.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            aname = str(asset.get("name") or "")
            pid = wanted.get(aname.lower())
            if pid and pid not in found:
                url = str(asset.get("browser_download_url") or "")
                if url:
                    found[pid] = RemotePackAsset(
                        pack_id=pid,
                        asset_name=aname,
                        download_url=url,
                        size=int(asset.get("size") or 0),
                        release_tag=tag,
                    )
        if len(found) == len(wanted):
            break
    return found


def get_pack_status(audio_dir: str, pack_id: str) -> PackLocalStatus:
    spec = PACK_BY_ID[pack_id]
    count = 0
    total_bytes = 0
    for sub in spec.subdirs:
        sub_dir = os.path.join(audio_dir, sub)
        if not os.path.isdir(sub_dir):
            continue
        for dirpath, _dirnames, filenames in os.walk(sub_dir):
            for fname in filenames:
                low = fname.lower()
                if low in FALLBACK_AUDIO_NAMES:
                    continue
                if low.endswith(AUDIO_EXTS):
                    count += 1
                    try:
                        total_bytes += os.path.getsize(os.path.join(dirpath, fname))
                    except OSError:
                        pass
    return PackLocalStatus(
        pack_id=pack_id,
        installed=count > 0,
        file_count=count,
        total_bytes=total_bytes,
    )


def get_all_pack_statuses(audio_dir: str) -> Dict[str, PackLocalStatus]:
    return {p.pack_id: get_pack_status(audio_dir, p.pack_id) for p in AUDIO_PACKS}


def _download_file(
    url: str,
    dest_path: str,
    expected_size: int = 0,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    timeout: float = 30.0,
) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    downloaded = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        hdr_len = resp.headers.get("Content-Length")
        total = int(hdr_len) if hdr_len and hdr_len.isdigit() else expected_size
        if progress_cb:
            progress_cb(0, total)
        with open(dest_path, "wb") as out:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Cancelled by user")
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    return downloaded


def extract_pack_zip(
    zip_path: str,
    user_dir: str,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> int:
    """Safely extract an audio pack ZIP into user_dir (must stay under user_dir/audio/)."""
    abs_user = os.path.abspath(user_dir)
    abs_audio = os.path.abspath(os.path.join(abs_user, "audio"))
    os.makedirs(abs_audio, exist_ok=True)

    extracted = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        total = len(infos)
        for idx, info in enumerate(infos, start=1):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Cancelled by user")
            norm = info.filename.replace("\\", "/").lstrip("/")
            if not norm or ".." in norm.split("/"):
                continue
            # Ensure target lands inside user_dir/audio/
            if not norm.lower().startswith("audio/"):
                norm = "audio/" + norm
            target_path = os.path.abspath(os.path.join(abs_user, norm))
            if os.path.commonpath([abs_audio, target_path]) != abs_audio:
                continue
            os.makedirs(os.path.dirname(target_path), exist_ok=True)
            with zf.open(info, "r") as src, open(target_path, "wb") as dst:
                shutil.copyfileobj(src, dst, length=65536)
            extracted += 1
            if progress_cb and (idx == total or idx % 5 == 0):
                progress_cb(idx, total)
    return extracted


def download_and_install_pack(
    asset: RemotePackAsset,
    user_dir: str,
    phase_cb: Optional[Callable[[str, int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> int:
    """Download a pack ZIP to a temp file, safely extract it into user_dir, and clean up."""
    tmp_dir = tempfile.mkdtemp(prefix="femme_pack_")
    tmp_zip = os.path.join(tmp_dir, asset.asset_name)
    try:
        _download_file(
            asset.download_url,
            tmp_zip,
            expected_size=asset.size,
            progress_cb=(lambda d, t: phase_cb("download", d, t)) if phase_cb else None,
            cancel_event=cancel_event,
        )
        if phase_cb:
            phase_cb("extract", 0, 1)
        count = extract_pack_zip(
            tmp_zip,
            user_dir,
            progress_cb=(lambda d, t: phase_cb("extract", d, t)) if phase_cb else None,
            cancel_event=cancel_event,
        )
        return count
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def remove_pack(audio_dir: str, pack_id: str) -> int:
    """Remove all installed files belonging to pack_id."""
    spec = PACK_BY_ID[pack_id]
    removed = 0
    for sub in spec.subdirs:
        sub_dir = os.path.join(audio_dir, sub)
        if not os.path.isdir(sub_dir):
            continue
        for dirpath, _dirnames, filenames in os.walk(sub_dir):
            for fname in filenames:
                if fname.lower() in FALLBACK_AUDIO_NAMES:
                    continue
                try:
                    os.remove(os.path.join(dirpath, fname))
                    removed += 1
                except OSError:
                    pass
        try:
            shutil.rmtree(sub_dir, ignore_errors=True)
        except OSError:
            pass
    return removed


def download_exe_update(
    info: UpdateInfo,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """Download the new .exe to a staging file next to the current executable."""
    if not info.exe_download_url:
        raise ValueError("Release does not contain an .exe asset")
    target_dir = (
        os.path.dirname(os.path.abspath(sys.executable))
        if is_frozen_exe()
        else tempfile.gettempdir()
    )
    staged_path = os.path.join(target_dir, "FemmeSouleRoomba.exe.update")
    try:
        _download_file(
            info.exe_download_url,
            staged_path,
            expected_size=info.exe_size,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )
        # Basic sanity check: Windows PE executable starts with 'MZ'
        with open(staged_path, "rb") as f:
            magic = f.read(2)
        if magic != b"MZ":
            raise ValueError("Downloaded file is not a valid Windows executable")
        return staged_path
    except Exception:
        try:
            if os.path.exists(staged_path):
                os.remove(staged_path)
        except OSError:
            pass
        raise


def launch_exe_swap_and_restart(staged_exe_path: str) -> None:
    """Spawn a detached Windows batch script to swap the running .exe and relaunch it."""
    if not is_frozen_exe():
        raise RuntimeError("Self-update swap is only available for frozen .exe builds")
    current_exe = os.path.abspath(sys.executable)
    pid = os.getpid()
    bat_path = os.path.join(tempfile.gettempdir(), f"femme_update_{pid}.bat")

    # Escape percent signs just in case a path contains '%'
    cur_esc = current_exe.replace("%", "%%")
    new_esc = os.path.abspath(staged_exe_path).replace("%", "%%")

    script = (
        "@echo off\r\n"
        "setlocal\r\n"
        f'set "PID={pid}"\r\n'
        f'set "TARGET={cur_esc}"\r\n'
        f'set "STAGED={new_esc}"\r\n'
        "set /a TRIES=0\r\n"
        ":wait_proc\r\n"
        'tasklist /FI "PID eq %PID%" 2>NUL | findstr /R /C:" %PID% " >NUL\r\n'
        "if %errorlevel%==0 (\r\n"
        "  set /a TRIES+=1\r\n"
        "  if %TRIES% LSS 40 (\r\n"
        "    ping -n 2 127.0.0.1 >NUL\r\n"
        "    goto wait_proc\r\n"
        "  )\r\n"
        ")\r\n"
        "set /a MTRIES=0\r\n"
        ":try_move\r\n"
        'move /Y "%STAGED%" "%TARGET%" >NUL 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        "  set /a MTRIES+=1\r\n"
        "  if %MTRIES% LSS 15 (\r\n"
        "    ping -n 2 127.0.0.1 >NUL\r\n"
        "    goto try_move\r\n"
        "  )\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        'start "" "%TARGET%"\r\n'
        'del "%~f0" >NUL 2>&1\r\n'
    )
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(script)

    creationflags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=creationflags,
        close_fds=True,
    )


def run_git_pull_update(app_dir: str) -> Tuple[bool, str]:
    """Run `git pull --ff-only` for source installs. Returns (ok, message)."""
    if not can_git_update(app_dir):
        return False, "Not a git repository"
    try:
        proc = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=app_dir,
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        )
        out = (proc.stdout or "").strip() or (proc.stderr or "").strip()
        return proc.returncode == 0, out
    except Exception as exc:
        return False, str(exc)


def relaunch_source_app(app_dir: str) -> None:
    """Relaunch the source version after a git pull update."""
    bat = os.path.join(app_dir, "run_roomba.bat")
    creationflags = 0x08000000 | 0x00000008
    if os.path.isfile(bat):
        subprocess.Popen(["cmd.exe", "/c", bat], cwd=app_dir, creationflags=creationflags, close_fds=True)
    else:
        script = os.path.join(app_dir, "taskbar_roomba.py")
        subprocess.Popen([sys.executable, script], cwd=app_dir, creationflags=creationflags, close_fds=True)
