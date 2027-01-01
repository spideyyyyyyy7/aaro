# Changelog

## 3.0.0 — 2027-01-01
- Rebuilt **Aaro** UI as a true **Electron (HTML/CSS/JS)** frosted-glass desktop app blending the best of **OpenSky** and **Freefall**!
- Native Chromium `backdrop-filter: blur(28px) saturate(180%)` glass pill (`356×52px`), OS-native `-webkit-app-region: drag`, smooth 60 FPS canvas dual-layer waveform, circular Mic/Stop buttons, and hairline-divider dropdown sheet with all 8 in-sheet pages.
- Fullscreen click-through HTML5 Canvas overlay rendering the black AI cursor (soft grey border `#9ca3af`), subtle grey trail, click ripples, Freefall-style highlight annotations, OpenSky-style numbered control badges, and breathing screen-edge aura.
- Added stdio JSON-lines bridge (`aaro/bridge.py`) connecting Electron cleanly to the existing Python engine (zero-token EN + Tamil/Tanglish local commands, `gemini-3.6-flash` Vision batching, YouTube/local video reader, saved workflows, password blackout, `Esc×2` kill switch, "Your Mouse Wins").
- Added **`electron-builder` NSIS installer** (`build_desktop_exe.bat` → `dist-electron/Aaro-3.0.0-win-x64-Setup.exe`) plus `start_aaro.bat`.

## 2.0.0 — 2026-12-28
- Unified frosted-glass UI rebuild (Qt), system tray, HKCU startup helper, natural Tamil phrase matching, external-window minimize targeting, and 20s API timeout.

## 1.0.0 — 2026-12-28
- Initial public release of **Aaro**.
