# Femme Soule Roomba Desktop Pet — Project Handoff

## Project Path
- Primary project folder: `D:\Projects\femme-roomba-pet`
- Standalone executable: `D:\Projects\femme-roomba-pet\dist\FemmeSouleRoomba.exe` (~37.3 MB, `--onefile --windowed`, custom `tray.ico`)
- Rebuild script: `D:\Projects\femme-roomba-pet\build_exe.bat`
- Source launch: `D:\Projects\femme-roomba-pet\run_roomba.bat` (runs `pythonw taskbar_roomba.py`)

## Runtime & Dependencies
- Windows 10/11, Python 3.13.17, **Pillow (`PIL`)** only at runtime (PyInstaller used only for `.exe` builds).
- Zero extra third-party packages — Win32 API (`ctypes`), WASAPI COM (`ole32`), `winreg`, `winsound`, `winmm` MCI, and `tkinter` are built in.
- PyInstaller-frozen safe: read-only assets load from `sys._MEIPASS`, while `config.json`, `audio/`, and optional custom `quotes.json` live next to `FemmeSouleRoomba.exe`.

## Architecture (10 Python modules)
- **`taskbar_roomba.py`** — Main controller (`TaskbarRoombaApp`), single/clone/companion actor (`PetActor`), shared LRU clip cache (`MAX_CACHED_CLIPS = 14`), shuffle-bag random clip picker (full cycle without repeats), full Vietnamese right-click menu, atomic `config.json` persistence, thread-safe tray & global hotkey command queue.
- **`win_utils.py`** — Pure-`ctypes` Win32 helpers: DPI awareness, multi-monitor work bounds, perchable window detection, `is_fullscreen_app_active()`, foreground app context detector (`get_foreground_window_info`, `classify_foreground_context`), `SetWindowPos` fast window mover (`move_window_fast`), refcounted 1ms multimedia timer (`begin_high_res_timer`/`end_high_res_timer`), HKCU auto-start (`is_autostart_enabled`/`set_autostart_enabled`), click-through toggle, and `TrayIcon` with native popup menu + `RegisterHotKey` global hotkeys.
- **`audio_meter.py`** — Pure-`ctypes` Windows Core Audio WASAPI `IAudioMeterInformation::GetPeakValue` across all active render devices for intensity-based music clip switching.
- **`fx_overlay.py`** — Visual polish overlays: `GroundShadow` (soft translucent taskbar/window shadow shrinking with altitude), `ThrowSparkleTrail` (particle trail during throws), `DizzyHalo` (orbiting stars above head while shaken), and `QuickHud` (floating quick-action toolbar on middle-click or menu).
- **`drink_drop.py`** — `DroppedDrink` shot glass prop (`Ctrl+Alt+D` or menu) that drops with gravity onto the taskbar for Femme Soule to chase and drink.
- **`stats_ui.py`** — Lifetime stats (`clicks`, `throws`, `shakes`, `dvd_corners`, `pomo_done`, `roulette_wins`, `drinks_served`), 11 unlockable achievements with tray notifications, and dark-themed `StatsWindow` popup.
- **`shot_roulette.py`** — Borderless transparent inline 2-glass mystery shot minigame (`ShotRouletteWindow`).
- **`speech.py`** — Comic-style click-through `SpeechBubble` with typewriter reveal, lockstep 1:1 tracking via `move_window_fast`, and tail flipping near top edge.
- **`confetti.py`** — Transparent click-through 44-particle `ConfettiBurst`.
- **`sound_fx.py`** — Auto-synthesizes `audio/bonk.wav` & `audio/corner_hit.wav`; loops `.mp3`/`.wav` BGM via WinMM MCI.

## Completed Features
1. **Smooth Movement & Throw Physics:** Delta-time (`perf_counter`) gravity/drag/bounce/floor-skid with 1ms Windows timer & `SetWindowPos`, hover/idle disabled while airborne. Modes: `bottom`, `top`, `left`, `right`, `perimeter`, `window_perch`, `dvd`, `follow_mouse`.
2. **Unlimited Shake + Throw-to-Puke:** Sliding-window 2D shake detector (shake as long as you want; orbiting `DizzyHalo` stars appear once dizzy; on release, plays Puke `~3.5–5s` immediately if dropped gently or right on landing if thrown!).
3. **Shuffle-Bag Random Clips:** Every clip in `hover`, `click`, `idle`, `puke`, and `darling` plays once per full cycle without back-to-back repeats across cycle boundaries.
4. **Intensity-Matched Music Mode:** WASAPI audio detection switches smoothly between `FemmeSoule_Result_A2` (soft), `FemmeSoule_Result_B2` (medium), and `FemmeSoule_Result_C` (high/drop) with adaptive gain and hysteresis.
5. **Desktop Interactions:** `Drop Drink` (`Ctrl+Alt+D`), `Cursor Ambush` (occasional or on-demand), `Context-aware` foreground app reactions (Code/Music/Video/Chat/Gaming), `Time-of-day` greetings & late-night sleep reminders, `Clone Party` (clones Cheers & bounce when meeting), `Darling` companion & character switch, `Shot Roulette`, `Drunk Meter`, `Mini Pomodoro`.
6. **Visual Polish & UX:** Soft `GroundShadow`, `ThrowSparkleTrail`, `DizzyHalo`, `QuickHud` (middle-click), lockstep smooth `SpeechBubble`, farewell quit clip (`FemmeSoule_Standby_A08.gif`).
7. **System & Presets:** Global hotkeys (`Ctrl+Alt+R` click-through, `Ctrl+Alt+H` hide/show, `Ctrl+Alt+P` pause, `Ctrl+Alt+D` drop drink), Windows auto-start toggle, 4 one-click presets (*Chill Taskbar*, *DVD Chaos*, *Study Pomodoro*, *Darling Duo*), `StatsWindow` achievements popup, standalone `.exe` packaging.
