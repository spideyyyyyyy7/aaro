<p align="center">
  <img src="assets/aaro_logo.svg" alt="Aaro Logo" width="88" height="88" />
</p>

<h1 align="center">Aaro (ஆரோ) v3.0</h1>

<p align="center">
  <strong>Tamil-first Windows desktop AI agent blending the best of OpenSky and Freefall.</strong><br/>
  True Electron frosted-glass pill · Black AI cursor (grey border) · Zero-token local commands · Silent actions · Windows <code>.exe</code> installer.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-111827.svg" /></a>
  <img alt="Electron 35+" src="https://img.shields.io/badge/Electron-35%2B-374151.svg" />
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-6b7280.svg" />
  <img alt="Platform: Windows" src="https://img.shields.io/badge/Platform-Windows-111827.svg" />
</p>

---

## Best-of-Both Architecture (OpenSky + Freefall)

| Sector | Source Inspiration | How Aaro v3.0 Implements It |
| :--- | :--- | :--- |
| **Frosted Glass Bar & Menu** | [saadkamal/opensky](https://github.com/saadkamal/opensky) (MIT) | Minimal Electron pill (`[Aaro] Ask Aaro… [Mic]`), live dual-layer waveform + Stop circle, hairline-divider sheet with in-sheet subpages & `backdrop-filter: blur(28px)` |
| **Zero-Token Local Commands** | OpenSky | Instant offline EN + Tamil/Tanglish commands (`open chrome`, `இதை மினிமைஸ் பண்ணு`, `scroll down`, `show numbers`, `click 2`, `screenshot`) |
| **Live Overlay, Annotations & Safety** | [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) (MIT) | Click-through HTML5 Canvas overlay, highlight boxes/callouts, "Your Mouse Wins" auto-pause, `Esc × 2` kill switch, password-manager blackout |
| **Windows UI Grounding & Loop** | [microsoft/UFO](https://github.com/microsoft/UFO) & [simular-ai/Agent-S](https://github.com/simular-ai/Agent-S) | Win32 UI control bounds (`ui_elements`) + screen-diff reflection + duplicate-intent carryover |

## Quick Start (Electron Glass UI — Recommended)
```powershell
git clone https://github.com/spideyyyyyyy7/aaro.git
cd aaro

# 1. Install Python engine dependencies (once)
python -m pip install -r requirements.txt

# 2. Launch Aaro v3.0 (auto-installs Electron on first run)
.\start_aaro.bat
```
*(You can also run the standalone Python fallback UI anytime via `python run_aaro.py`.)*

## Build Windows Installer `.exe` (Like OpenSky)
```powershell
.\build_desktop_exe.bat
```
Produces **`dist-electron\Aaro-3.0.0-win-x64-Setup.exe`** (NSIS installer with desktop/Start Menu shortcut).

## Hotkeys
| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Shift + Space` | Summon / focus Aaro bar |
| `Ctrl + Shift + K` | Open Hub (`Apps`, `Quick`, `Flows`, `Video`, `Recent`) |
| `Esc × 2` | Emergency stop |
| Drag empty bar area | Move Aaro smoothly anywhere |
| Move physical mouse | **Your Mouse Wins** — instant auto-pause |

## Security & Privacy
- Electron renderer runs with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict CSP.
- Never commit `.env` or API keys (blocked by `.gitignore` and verified by `.github/workflows/ci.yml`).
- See [SECURITY.md](SECURITY.md).

## License
[MIT](LICENSE)
