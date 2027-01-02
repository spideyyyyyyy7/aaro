'use strict';

const path = require('path');
const fs = require('fs');
const readline = require('readline');
const { spawn } = require('child_process');
const {
  app,
  BrowserWindow,
  Tray,
  Menu,
  ipcMain,
  globalShortcut,
  screen,
  nativeImage,
  shell,
} = require('electron');

const APP_ROOT = app.isPackaged ? process.resourcesPath : path.resolve(__dirname, '..');
const BAR_WIDTH = 344;
const PILL_HEIGHT = 56;
let dragOffset = null;

let barWin = null;
let overlayWin = null;
let tray = null;
let pyProc = null;
let restartTimer = null;
let restartDelay = 1000;
let nextReqId = 1;
const pending = new Map();
let isQuitting = false;
let currentShowMode = 'both';
let contentProtection = true;
let lastPosition = null;

function createTrayIcon() {
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
      <defs>
        <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#38bdf8"/>
          <stop offset="100%" stop-color="#6366f1"/>
        </linearGradient>
      </defs>
      <rect x="3" y="3" width="58" height="58" rx="16" fill="#0b132b" stroke="url(#g)" stroke-width="3.5"/>
      <polygon points="32,14 49,44 32,35 15,44" fill="url(#g)"/>
      <polygon points="32,39 42,50 32,44 22,50" fill="#bae6fd"/>
    </svg>`;
  const dataUrl = 'data:image/svg+xml;base64,' + Buffer.from(svg).toString('base64');
  return nativeImage.createFromDataURL(dataUrl).resize({ width: 16, height: 16 });
}

function getPythonCommand() {
  return process.platform === 'win32' ? 'python' : 'python3';
}

function startPythonBridge() {
  const cmd = getPythonCommand();
  pyProc = spawn(cmd, ['-u', '-m', 'aaro.bridge'], {
    cwd: APP_ROOT,
    stdio: ['pipe', 'pipe', 'pipe'],
    env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
  });

  const rl = readline.createInterface({ input: pyProc.stdout });
  rl.on('line', (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let msg;
    try {
      msg = JSON.parse(trimmed);
    } catch {
      return;
    }

    if (msg.type === 'reply' && msg.id != null) {
      const handler = pending.get(msg.id);
      if (handler) {
        pending.delete(msg.id);
        clearTimeout(handler.timer);
        restartDelay = 1000;
        if (msg.ok) handler.resolve(msg.data);
        else handler.reject(new Error(msg.error || 'Bridge error'));
      }
      return;
    }

    if (msg.type === 'event') {
      if (msg.event === 'overlay' && overlayWin && !overlayWin.isDestroyed()) {
        const kind = msg.hint && msg.hint.kind;
        if (kind === 'clear') {
          overlayWin.webContents.send('aaro:overlay', msg);
          overlayWin.hide();
        } else {
          if (!overlayWin.isVisible()) overlayWin.showInactive();
          overlayWin.webContents.send('aaro:overlay', msg);
        }
      }
      if (msg.event === 'state' && overlayWin && !overlayWin.isDestroyed()) {
        if (msg.state === 'idle' || msg.state === 'done' || msg.state === 'error') {
          overlayWin.webContents.send('aaro:state', msg.state);
          setTimeout(() => {
            if (overlayWin && !overlayWin.isDestroyed()) overlayWin.hide();
          }, 900);
        } else {
          if (!overlayWin.isVisible()) overlayWin.showInactive();
          overlayWin.webContents.send('aaro:state', msg.state);
        }
      }
      if (barWin && !barWin.isDestroyed()) {
        barWin.webContents.send('aaro:event', msg);
      }
    }
  });

  pyProc.stderr.on('data', (chunk) => {
    const text = chunk.toString('utf8').trim();
    if (text && barWin && !barWin.isDestroyed()) {
      barWin.webContents.send('aaro:event', { event: 'feed', text: `[py] ${text.slice(0, 200)}` });
    }
  });

  const child = pyProc;
  const recover = (error) => {
    if (pyProc !== child) return;
    pyProc = null;
    for (const [, h] of pending) {
      clearTimeout(h.timer);
      h.reject(new Error('Python engine stopped'));
    }
    pending.clear();
    if (barWin && !barWin.isDestroyed()) {
      barWin.webContents.send('aaro:event', {event:'state', state:'error'});
      barWin.webContents.send('aaro:event', {event:'bubble', kind:'error', text:'Engine disconnected. Reconnecting; previous actions will not be replayed.'});
    }
    if (!isQuitting && !restartTimer) {
      restartTimer = setTimeout(() => { restartTimer = null; if (!isQuitting) startPythonBridge(); }, restartDelay);
      restartDelay = Math.min(restartDelay * 2, 30000);
    }
  };
  child.on('error', recover);
  child.stdin.on('error', recover);
  child.on('exit', recover);
}

function sendBridge(cmd, payload = {}) {
  return new Promise((resolve, reject) => {
    if (!pyProc || !pyProc.stdin.writable) {
      reject(new Error('Python engine is not running'));
      return;
    }
    const id = nextReqId++;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error('Engine request timed out; check task status before retrying'));
    }, 120000);
    pending.set(id, { resolve, reject, timer });
    const msg = JSON.stringify({ ...payload, id, cmd });
    pyProc.stdin.write(msg + '\n', (error) => {
      if (!error) return;
      clearTimeout(timer);
      pending.delete(id);
      reject(error);
    });
  });
}

function syncOverlayToDisplay() {
  if (!overlayWin || overlayWin.isDestroyed()) return;
  const primary = screen.getPrimaryDisplay();
  overlayWin.setBounds({
    x: primary.bounds.x,
    y: primary.bounds.y,
    width: primary.bounds.width,
    height: primary.bounds.height,
  });
  overlayWin.webContents.send('aaro:display', {
    x: primary.bounds.x,
    y: primary.bounds.y,
    width: primary.bounds.width,
    height: primary.bounds.height,
    scaleFactor: primary.scaleFactor || 1,
  });
}

function clampBarToDisplay() {
  if (!barWin || barWin.isDestroyed()) return;
  const [x, y] = barWin.getPosition();
  const [, h] = barWin.getSize();
  const work = screen.getDisplayNearestPoint({ x, y }).workArea;
  const nx = Math.max(work.x + 4, Math.min(x, work.x + work.width - BAR_WIDTH - 4));
  const ny = Math.max(work.y + 4, Math.min(y, work.y + work.height - h - 4));
  if (nx !== x || ny !== y) {
    barWin.setBounds({ x: nx, y: ny, width: BAR_WIDTH, height: h });
  }
}

function createOverlayWindow() {
  const primary = screen.getPrimaryDisplay();
  overlayWin = new BrowserWindow({
    x: primary.bounds.x,
    y: primary.bounds.y,
    width: primary.bounds.width,
    height: primary.bounds.height,
    show: false,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: false,
    hasShadow: false,
    resizable: false,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  overlayWin.setIgnoreMouseEvents(true, { forward: true });
  overlayWin.setAlwaysOnTop(true, 'screen-saver');
  overlayWin.setContentProtection(contentProtection);
  overlayWin.loadFile(path.join(__dirname, 'renderer', 'overlay.html'));
  overlayWin.webContents.on('did-finish-load', syncOverlayToDisplay);
}

function getInitialBarBounds() {
  const work = screen.getPrimaryDisplay().workArea;
  const x = lastPosition ? lastPosition.x : Math.round(work.x + (work.width - BAR_WIDTH) / 2);
  const y = lastPosition ? lastPosition.y : work.y + 14;
  return { x, y, width: BAR_WIDTH, height: PILL_HEIGHT };
}

function createBarWindow() {
  const bounds = getInitialBarBounds();
  barWin = new BrowserWindow({
    ...bounds,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    maximizable: false,
    minimizable: false,
    hasShadow: false,
    roundedCorners: false,
    skipTaskbar: currentShowMode === 'tray',
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  barWin.setAlwaysOnTop(true, 'floating');
  barWin.setContentProtection(contentProtection);
  barWin.loadFile(path.join(__dirname, 'renderer', 'bar.html'));

  barWin.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  barWin.webContents.on('will-navigate', (e) => e.preventDefault());

  barWin.on('moved', () => {
    if (!barWin) return;
    const [x, y] = barWin.getPosition();
    lastPosition = { x, y };
  });

  barWin.on('close', (e) => {
    if (!isQuitting && currentShowMode !== 'top') {
      e.preventDefault();
      barWin.hide();
    }
  });
}

function applyShowMode(mode) {
  currentShowMode = ['top', 'tray', 'both'].includes(mode) ? mode : 'both';
  if (barWin && !barWin.isDestroyed()) {
    barWin.setSkipTaskbar(currentShowMode === 'tray');
    if (currentShowMode === 'tray') barWin.hide();
    else barWin.show();
  }
  if (tray) {
    if (currentShowMode === 'top') tray.destroy(), (tray = null);
  } else if (currentShowMode !== 'top') {
    createTray();
  }
}

function createTray() {
  if (tray) return;
  tray = new Tray(createTrayIcon());
  tray.setToolTip('Aaro — Ctrl+Shift+Space');
  const menu = Menu.buildFromTemplate([
    { label: 'Ask Aaro…', click: () => summonBar() },
    { label: 'Open Hub & Search', click: () => sendToBar('open_hub') },
    { label: 'YouTube / Video Analyzer', click: () => sendToBar('open_video') },
    { label: 'Settings', click: () => sendToBar('open_ai') },
    { type: 'separator' },
    {
      label: 'Quit Aaro',
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on('click', () => summonBar());
}

function summonBar() {
  if (!barWin || barWin.isDestroyed()) return;
  if (barWin.isMinimized()) barWin.restore();
  barWin.show();
  barWin.focus();
  barWin.webContents.send('aaro:ui', { action: 'focus_input' });
}

function sendToBar(action) {
  if (!barWin || barWin.isDestroyed()) return;
  barWin.show();
  barWin.focus();
  barWin.webContents.send('aaro:ui', { action });
}

function registerIpc() {
  ipcMain.handle('aaro:call', async (_evt, cmd, payload) => {
    const res = await sendBridge(cmd, payload);
    if (cmd === 'save_settings' && res) {
      if (typeof res.hide_overlay_from_capture === 'boolean') {
        contentProtection = res.hide_overlay_from_capture;
        if (barWin) barWin.setContentProtection(contentProtection);
        if (overlayWin) overlayWin.setContentProtection(contentProtection);
      }
      if (res.show_in_mode) applyShowMode(res.show_in_mode);
    }
    return res;
  });

  ipcMain.on('aaro:resize', (_evt, height) => {
    if (!barWin || barWin.isDestroyed()) return;
    const h = Math.max(PILL_HEIGHT, Math.min(540, Math.round(Number(height) || PILL_HEIGHT)));
    const [x, y] = barWin.getPosition();
    const work = screen.getDisplayNearestPoint({ x, y }).workArea;
    const clampedY = Math.max(work.y + 4, Math.min(y, work.y + work.height - h - 4));
    barWin.setBounds({ x, y: clampedY, width: BAR_WIDTH, height: h });
  });

  ipcMain.on('aaro:drag-start', () => {
    if (!barWin || barWin.isDestroyed()) return;
    const cur = screen.getCursorScreenPoint();
    const [wx, wy] = barWin.getPosition();
    dragOffset = { dx: cur.x - wx, dy: cur.y - wy };
  });

  ipcMain.on('aaro:drag-move', () => {
    if (!barWin || barWin.isDestroyed() || !dragOffset) return;
    const cur = screen.getCursorScreenPoint();
    const nx = cur.x - dragOffset.dx;
    const ny = cur.y - dragOffset.dy;
    const work = screen.getDisplayNearestPoint({ x: cur.x, y: cur.y }).workArea;
    const [, h] = barWin.getSize();
    const cx = Math.max(work.x + 2, Math.min(nx, work.x + work.width - BAR_WIDTH - 2));
    const cy = Math.max(work.y + 2, Math.min(ny, work.y + work.height - h - 2));
    barWin.setPosition(Math.round(cx), Math.round(cy), false);
    lastPosition = { x: Math.round(cx), y: Math.round(cy) };
  });

  ipcMain.on('aaro:drag-end', () => {
    dragOffset = null;
  });

  ipcMain.on('aaro:reset-pos', () => {
    if (!barWin || barWin.isDestroyed()) return;
    const work = screen.getPrimaryDisplay().workArea;
    const x = Math.round(work.x + (work.width - BAR_WIDTH) / 2);
    const y = work.y + 14;
    lastPosition = { x, y };
    const [, h] = barWin.getSize();
    barWin.setBounds({ x, y, width: BAR_WIDTH, height: h });
  });

  ipcMain.handle('aaro:get-autostart', () => {
    try {
      return Boolean(app.getLoginItemSettings().openAtLogin);
    } catch {
      return false;
    }
  });

  ipcMain.handle('aaro:set-autostart', (_evt, enabled) => {
    try {
      app.setLoginItemSettings({ openAtLogin: Boolean(enabled) });
      return true;
    } catch {
      return false;
    }
  });

  ipcMain.on('aaro:open-external', (_evt, url) => {
    if (typeof url === 'string' && /^https:\/\//i.test(url)) {
      shell.openExternal(url);
    }
  });

  ipcMain.on('aaro:quit', () => {
    isQuitting = true;
    app.quit();
  });
}

app.whenReady().then(() => {
  startPythonBridge();
  registerIpc();
  createOverlayWindow();
  createBarWindow();
  createTray();

  globalShortcut.register('CommandOrControl+Shift+Space', summonBar);
  globalShortcut.register('CommandOrControl+Shift+K', () => sendToBar('open_hub'));

  // Auto-adapt overlay & bar alignment whenever screen resolution or DPI changes
  screen.on('display-metrics-changed', () => {
    syncOverlayToDisplay();
    clampBarToDisplay();
  });
  screen.on('display-added', () => {
    syncOverlayToDisplay();
    clampBarToDisplay();
  });
  screen.on('display-removed', () => {
    syncOverlayToDisplay();
    clampBarToDisplay();
  });
});

app.on('will-quit', () => {
  isQuitting = true;
  if (restartTimer) clearTimeout(restartTimer);
  globalShortcut.unregisterAll();
  if (pyProc) {
    try {
      pyProc.kill();
    } catch {}
  }
});
