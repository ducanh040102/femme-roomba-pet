<a id="readme-top"></a>

<div align="center">

<img src="TYPEC_01_pet.webp" alt="Femme Soule Roomba Pet" width="155" />

# ✦ FEMME SOULE // ROOMBA DESKTOP PET ✦

**A Gothic-Bar Windows Desktop Companion inspired by *PUKEY GODDESS: SHOT TRICK***

> *"I'm Femme Soule. The demon of drink, fated to be bound to you, Darling."*

<p>
  <a href="README.md"><img src="https://img.shields.io/badge/Lang-English-E94D88?style=for-the-badge&labelColor=1B1626" alt="English" /></a>
  <a href="README.vi.md"><img src="https://img.shields.io/badge/Lang-Ti%E1%BA%BFng%20Vi%E1%BB%87t-261F36?style=for-the-badge&labelColor=1B1626" alt="Tiếng Việt" /></a>
</p>

<p>
  <img src="https://img.shields.io/badge/OS-Windows%2010%20%2F%2011-0B0910?style=flat-square&logo=windows&logoColor=E94D88&labelColor=1B1626" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-0B0910?style=flat-square&logo=python&logoColor=F5C469&labelColor=1B1626" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Dependencies-Pillow%20Only-0B0910?style=flat-square&logoColor=E94D88&labelColor=1B1626" alt="Pillow Only" />
  <img src="https://img.shields.io/badge/Animations-78%20HD%20WebP%20%2F%20GIF-8E2851?style=flat-square&labelColor=1B1626" alt="78 HD Animations" />
  <img src="https://img.shields.io/badge/Voice%20Lines-313%2B%20Synced-E94D88?style=flat-square&labelColor=1B1626" alt="313+ Voice Lines" />
</p>

<p>
  <a href="#-showcase">Showcase</a> •
  <a href="#-features">Features</a> •
  <a href="#-controls--hotkeys">Controls</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-architecture">Architecture</a>
</p>

</div>

---

## ✦ Showcase

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/desktop_peek.png" alt="Roomba Peek Mode & Typing Cheer on Desktop" width="100%" /><br/>
      <sub><b>Roomba Peek Mode & Typing Cheer</b> — Peeks cleanly from the taskbar edge and bounces to your typing cadence</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/shot_roulette.png" alt="Shot Roulette Minigame on Desktop" width="100%" /><br/>
      <sub><b>Shot Roulette (2 Glasses)</b> — Pick the safe shot right on your desktop; winner drinks water, loser takes liquor</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/settings_ui.png" alt="Gothic Bar Settings UI" width="100%" /><br/>
      <sub><b>Gothic Bar Settings UI</b> — 6 categorized tabs, 4 one-click presets & sidebar quick actions</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/achievements_ui.png" alt="Lifetime Stats & Achievements" width="100%" /><br/>
      <sub><b>Lifetime Stats & 11 Achievements</b> — Persistent progress tracked automatically in <code>config.json</code></sub>
    </td>
  </tr>
</table>

<div align="center">
  <img src="library/femme_soule/FemmeSoule_Cheers_A.webp" height="104" alt="Femme Cheers" />
  &nbsp;&nbsp;&nbsp;
  <img src="library/femme_soule/FemmeSoule_Drink_A2.webp" height="104" alt="Femme Alcohol Shot" />
  &nbsp;&nbsp;&nbsp;
  <img src="library/femme_soule/FemmeSoule_Drink_A1.webp" height="104" alt="Femme Water Shot" />
  &nbsp;&nbsp;&nbsp;
  <img src="library/darling/Darling_Cheers.gif" height="104" alt="Darling Cheers" />
</div>

---

## ✦ Features

<table>
  <tr>
    <td valign="top" width="50%">
      <h3>🥃 Movement & Roomba Physics</h3>
      <ul>
        <li><b>Roomba Peek Mode</b>: Tucks neatly along the taskbar, screen edges, or window titlebars — pops up to full height when grabbed, thrown, or reacting.</li>
        <li><b>8 Movement Modes</b>: Bottom, Top, Left, Right, 4-Edge Perimeter, Window Perch, DVD Bounce (with corner confetti), and Follow Mouse.</li>
        <li><b>120Hz Throw & Shake Physics</b>: Delta-time gravity, wall bounces, throw-to-perch on open windows, and shake-to-dizzy with orbiting stars.</li>
        <li><b>Multi-Monitor & Fine Speed</b>: Glide across monitors with smooth fractional speeds (<code>0.5</code> / <code>1</code> / <code>2</code> / <code>4</code> px/tick).</li>
      </ul>
    </td>
    <td valign="top" width="50%">
      <h3>🎯 Interactive Play & Minigames</h3>
      <ul>
        <li><b>Cursor Steal Ambush</b>: Dashes to your pointer and smoothly hauls it away (yank the mouse to break free instantly).</li>
        <li><b>Shot Roulette & Coin Toss</b>: 2-glass mystery shot game — strong liquor uses <code>Drink A2/B2/C2</code> (+25% drunk), water uses <code>Drink A1/B1/C1</code> (-10% drunk).</li>
        <li><b>Drunk Meter & Roomba Vibration</b>: Serve alcohol (+25%), drop a shot (<code>Ctrl+Alt+D</code>), or give water (-25% / sober up). Gently vibrates like sitting on a vacuum motor when tipsy, and pukes at 100%.</li>
        <li><b>Typing Cheer Combo</b>: Privacy-safe keystroke cadence counter (never logs characters) — bops to your typing speed and bursts confetti + cheers at <code>50 / 100 / 200 / 350 / 500+</code> combos.</li>
      </ul>
    </td>
  </tr>
  <tr>
    <td valign="top" width="50%">
      <h3>🎵 Audio, Clips & Dialogue</h3>
      <ul>
        <li><b>WASAPI Audio Bounce</b>: Reacts in real time to your Windows system music intensity with zero extra drivers.</li>
        <li><b>Hold Last Frame Option</b>: Play reaction clips once and hold the final frame for the remaining time instead of looping.</li>
        <li><b>313+ Voice & Context Lines (EN / JP / VI)</b>: Shuffle-bag dialogue combining app-aware lines (Coding, Music, Video, Chat, Gaming, Time-of-Day) with game voice lines.</li>
      </ul>
    </td>
    <td valign="top" width="50%">
      <h3>✨ Companions & System Polish</h3>
      <ul>
        <li><b>Darling & Clone Party</b>: Summon Darling as a companion, switch main character, or spawn up to 25 clones that clink glasses when meeting.</li>
        <li><b>Daily Companion Perks</b>: Headpat hearts, AFK sleepy mode (3 min), Pomodoro break reminders, and auto-hide for fullscreen games/videos.</li>
        <li><b>4 One-Click Presets</b>: <i>Chill</i>, <i>DVD Chaos</i>, <i>Study</i>, and <i>Darling Duo</i>, plus System Tray & Windows auto-start.</li>
      </ul>
    </td>
  </tr>
</table>

---

## ✦ Controls & Hotkeys

| Input / Shortcut | Action |
|---|---|
| **Left Click** | Trigger random reaction clip & dialogue |
| **Left Drag / Flick / Shake** | Pick up, throw with physics (or land on a window), or shake until dizzy |
| **Right Click** | Open **Quick Menu** (Settings, Roulette, Coin Toss, Serve Alcohol / Water, Ambush, Hold Last Frame, Music Bounce, Pause, Click-through) |
| **Rub Cursor Over Head** | Headpat — spawns floating hearts & giggle |
| `Space` | Pause / Resume |
| `Ctrl + Alt + D` | Drop a shot glass onto the taskbar for Femme to chase & drink |
| `Ctrl + Alt + R` | Toggle Click-through (ghost mode) |
| `Ctrl + Alt + H` | Hide / Show pet globally |
| `Ctrl + Alt + P` | Pause / Resume globally |

---

## ✦ Quick Start

### Prerequisites
- **Windows 10 / 11**
- **Python 3.10+** (tested on Python 3.13)
- **Single runtime dependency**: `Pillow` (Win32 Tray, Hotkeys, WASAPI Audio Meter, and Cursor APIs all use pure `ctypes`).

### Run from Source
```bash
git clone https://github.com/ducanh040102/femme-roomba-pet.git
cd femme-roomba-pet
pip install pillow
```

Launch silently (no console window):
```bat
run_roomba.bat
```
Or run directly from terminal:
```bash
python taskbar_roomba.py
```

### Build Standalone `.exe` *(Optional)*
```bash
pip install pyinstaller
build_exe.bat
```
Outputs a single-file executable at `dist/FemmeSouleRoomba.exe`.

---

## ✦ Architecture

<details>
<summary><b>Click to expand project structure</b></summary>

```text
femme-roomba-pet/
├── taskbar_roomba.py     # Main controller, PetActor, 120Hz physics, Typing Cheer, Ambush
├── settings_ui.py        # Gothic-bar Settings window (6 tabs + 4 presets + quick actions)
├── win_utils.py          # Pure ctypes Win32: Tray, Hotkeys, Multi-monitor, Cursor, KeyActivityPoller
├── fx_overlay.py         # GroundShadow, ThrowSparkleTrail, DizzyHalo
├── shot_roulette.py      # 2-glass Shot Roulette desktop minigame
├── coin_toss.py          # Heads / Tails coin toss minigame
├── drink_drop.py         # Gravity-driven dropped shot glass prop
├── audio_meter.py        # Windows WASAPI peak audio meter (IAudioMeterInformation)
├── sound_fx.py           # SFX, BGM loop & shuffle-bag voice bank
├── speech.py             # Lockstep comic-style SpeechBubble with typewriter reveal
├── confetti.py           # Transparent 44-particle ConfettiBurst overlay
├── stats_ui.py           # Lifetime stats & 11 unlockable achievements
├── quotes.json           # Contextual dialogue lines (EN / VI)
├── voice_lines.json      # 662 game voice subtitles (EN / JP)
├── hover/ & library/     # HD WebP / GIF animation library (Femme Soule & Darling)
└── docs/screenshots/     # Live desktop screenshots for README
```

</details>

---

<div align="center">

<sub>✦ Fan-made desktop companion inspired by <b>PUKEY GODDESS: SHOT TRICK</b> ✦</sub><br/>
<sub><a href="#readme-top">▲ Back to top</a></sub>

</div>
