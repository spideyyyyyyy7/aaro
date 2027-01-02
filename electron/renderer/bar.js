'use strict';

const shell = document.getElementById('shell');
const logoBtn = document.getElementById('logoBtn');
const goalInput = document.getElementById('goalInput');
const waveCanvas = document.getElementById('waveCanvas');
const closeBtn = document.getElementById('closeBtn');
const actionBtn = document.getElementById('actionBtn');
const micIcon = document.getElementById('micIcon');
const stopIcon = document.getElementById('stopIcon');
const sheet = document.getElementById('sheet');
const yieldBanner = document.getElementById('yieldBanner');
const bubbleCard = document.getElementById('bubbleCard');
const bubbleTag = document.getElementById('bubbleTag');
const bubbleText = document.getElementById('bubbleText');
const approvalCard = document.getElementById('approvalCard');
const approvalTitle = document.getElementById('approvalTitle');
const approvalReason = document.getElementById('approvalReason');
const approvalDetail = document.getElementById('approvalDetail');
const approveSession = document.getElementById('approveSession');

let appState = 'idle';
let sheetOpen = false;
let currentPage = 'home';
let settings = {};
let providerModels = {};
let providerUrls = {};
let modelLabels = {};
let windowsList = [];
let workflows = [];
let recentGoals = [];
let hubTab = 'apps';
let waveTimer = null;
let wavePhase = 0;

const SAFETY_DESC = {
  never: 'Runs all actions without prompts. Use carefully.',
  balanced: 'Silent UI actions; asks before destructive shell or protected paths.',
  strict: 'Asks before PowerShell commands, file writes, and system utilities.',
  ask_all: 'Confirms every single action before running.',
};

const QUICK_CMDS = [
  'show numbers',
  'hide numbers',
  'open notepad',
  'open chrome',
  'open youtube',
  'open downloads',
  'open calculator',
  'scroll down',
  'scroll up',
  'minimize',
  'screenshot',
];

function syncHeight() {
  requestAnimationFrame(() => {
    const h = Math.ceil(shell.getBoundingClientRect().height) + 12;
    window.aaro.resize(h);
  });
}

function setSegActive(segEl, val) {
  segEl.querySelectorAll('button').forEach((b) => {
    b.classList.toggle('active', b.dataset.val === String(val));
  });
}

const PROVIDER_NAMES = {
  gemini: 'Google',
  openai: 'OpenAI',
  openrouter: 'OpenRouter',
  anthropic: 'Claude',
  deepseek: 'DeepSeek',
  ollama: 'Local',
  custom: 'Custom',
};

const PROVIDER_META = {
  gemini: {
    name: 'Google',
    keyLabel: 'Gemini API Key',
    keyPlaceholder: 'AIza…',
    needsKey: true,
    needsUrl: false,
    note: 'Curated Gemini vision+JSON models only (image/video/audio hidden).',
  },
  openai: {
    name: 'OpenAI',
    keyLabel: 'OpenAI API Key',
    keyPlaceholder: 'sk-…',
    needsKey: true,
    needsUrl: false,
    note: 'Vision chat models only (DALL·E, Whisper, TTS & embeddings hidden).',
  },
  openrouter: {
    name: 'OpenRouter',
    keyLabel: 'OpenRouter API Key',
    keyPlaceholder: 'sk-or-…',
    needsKey: true,
    needsUrl: false,
    note: 'Filters to vision-capable desktop models supported by your key.',
  },
  anthropic: {
    name: 'Claude',
    keyLabel: 'Anthropic API Key',
    keyPlaceholder: 'sk-ant-…',
    needsKey: true,
    needsUrl: false,
    note: 'Verifies your key against Anthropic and shows Claude vision models.',
  },
  deepseek: {
    name: 'DeepSeek',
    keyLabel: 'DeepSeek API Key',
    keyPlaceholder: 'sk-…',
    needsKey: true,
    needsUrl: false,
    note: 'Warning: DeepSeek API is text-only; use Gemini/OpenAI/Claude for screen control.',
  },
  ollama: {
    name: 'Local',
    keyLabel: 'API Key (optional)',
    keyPlaceholder: 'Not needed for Ollama',
    needsKey: false,
    needsUrl: true,
    note: 'Runs offline via Ollama — vision models (Qwen2.5-VL, LLaVA, Gemma 3) recommended.',
  },
  custom: {
    name: 'Custom',
    keyLabel: 'API Key (optional)',
    keyPlaceholder: 'Bearer token (if required)',
    needsKey: true,
    needsUrl: true,
    note: 'OpenAI-compatible /v1 endpoint — media & embedding models hidden.',
  },
};

function labelForModel(m) {
  return modelLabels[m] || m;
}

function renderModelOptions(models) {
  const sel = document.getElementById('modelSelect');
  sel.innerHTML = '';
  (models || []).forEach((m) => {
    const opt = document.createElement('option');
    opt.value = m;
    opt.textContent = labelForModel(m);
    sel.appendChild(opt);
  });
}

function updateSummaries() {
  const pName = PROVIDER_NAMES[settings.ai_provider] || 'Google';
  const curModel = settings.model_name || 'gemini-3.5-flash-lite';
  document.getElementById('sumAi').textContent = `${pName}, ${labelForModel(curModel).split(' · ')[0]}`;
  const langLabel = { 'ta-IN': 'Tamil (ta-IN)', 'en-IN': 'English (IN)', 'en-US': 'English (US)' }[settings.voice_language] || settings.voice_language;
  document.getElementById('sumVoice').textContent = `${langLabel} · ${settings.tts_enabled ? 'TTS on' : 'TTS off'}`;
  const sLabel = { never: 'Never asks', balanced: 'Balanced', strict: 'Strict', ask_all: 'Every action' }[settings.safety_mode] || settings.safety_mode;
  document.getElementById('sumSafety').textContent = sLabel;
  document.getElementById('safetyDesc').textContent = SAFETY_DESC[settings.safety_mode] || '';
  const parts = [];
  if (settings.show_ai_cursor) parts.push('Cursor');
  if (settings.redact_sensitive_windows) parts.push('Redact');
  if (settings.hide_overlay_from_capture) parts.push('Stealth');
  document.getElementById('sumAccess').textContent = parts.join(' · ') || 'Custom';
}

function syncProviderUi() {
  const prov = settings.ai_provider || 'gemini';
  const meta = PROVIDER_META[prov] || PROVIDER_META.gemini;
  document.getElementById('providerSelect').value = prov;
  document.getElementById('baseUrlField').classList.toggle('hidden', !meta.needsUrl);
  document.getElementById('baseUrlInput').value = settings.api_base_url || providerUrls[prov] || '';
  document.getElementById('apiKeyField').classList.toggle('hidden', !meta.needsKey);
  document.getElementById('apiKeyLabel').textContent = meta.keyLabel;
  document.getElementById('apiKeyInput').placeholder = meta.keyPlaceholder;
  document.getElementById('providerNote').textContent = meta.note;
}

function applySettingsToUi(s, models) {
  settings = { ...settings, ...s };
  document.body.dataset.theme = settings.ui_theme || 'frosted';
  syncProviderUi();
  document.getElementById('apiKeyInput').value = settings.api_key || '';
  document.getElementById('turnsInput').value = settings.max_steps || 35;
  document.getElementById('delayInput').value = settings.step_delay_seconds ?? 0.15;
  document.getElementById('edgeInput').value = settings.capture_max_edge || 1280;
  document.getElementById('ttsChk').checked = Boolean(settings.tts_enabled);
  document.getElementById('yieldChk').checked = Boolean(settings.mouse_yield_enabled);
  document.getElementById('redactChk').checked = Boolean(settings.redact_sensitive_windows);
  document.getElementById('cursorChk').checked = Boolean(settings.show_ai_cursor);
  document.getElementById('glowChk').checked = Boolean(settings.show_border_glow);
  document.getElementById('hideChk').checked = Boolean(settings.hide_overlay_from_capture);

  const sel = document.getElementById('modelSelect');
  if (Array.isArray(models) && models.length) {
    renderModelOptions(models);
  }
  if (settings.model_name) {
    if (![...sel.options].some((o) => o.value === settings.model_name)) {
      const opt = document.createElement('option');
      opt.value = settings.model_name;
      opt.textContent = labelForModel(settings.model_name);
      sel.prepend(opt);
    }
    sel.value = settings.model_name;
  }

  setSegActive(document.getElementById('showInSeg'), settings.show_in_mode || 'both');
  setSegActive(document.getElementById('langSeg'), settings.voice_language || 'ta-IN');
  const p = Number(settings.voice_pause_seconds || 1.6);
  setSegActive(document.getElementById('pauseSeg'), p >= 2.0 ? '2.4' : p <= 1.2 ? '1.0' : '1.6');
  setSegActive(document.getElementById('safetySeg'), settings.safety_mode || 'balanced');
  setSegActive(document.getElementById('themeSeg'), settings.ui_theme || 'frosted');
  updateSummaries();
}

async function savePatch(patch) {
  settings = { ...settings, ...patch };
  updateSummaries();
  try {
    const updated = await window.aaro.call('save_settings', { settings: patch });
    settings = { ...settings, ...updated };
    document.body.dataset.theme = settings.ui_theme || 'frosted';
  } catch (err) {
    showBubble(err.message, 'error');
  }
}

function drawWave() {
  const ctx = waveCanvas.getContext('2d');
  const w = waveCanvas.width;
  const h = waveCanvas.height;
  ctx.clearRect(0, 0, w, h);
  const dark = document.body.dataset.theme !== 'clear';
  const baseY = h - 6;
  const amp = appState === 'listening' ? 11.5 : appState === 'acting' ? 8.5 : 6.0;

  const layer = (shift, scale, color) => {
    ctx.beginPath();
    ctx.moveTo(4, baseY);
    for (let i = 0; i <= 56; i++) {
      const t = i / 56;
      const x = 4 + t * (w - 8);
      const env = Math.pow(Math.sin(Math.PI * t), 1.65);
      const wave =
        0.55 * Math.sin(t * 11 + wavePhase + shift) +
        0.30 * Math.sin(t * 20 - wavePhase * 1.3 + shift) +
        0.15 * Math.cos(t * 7 + wavePhase * 0.7);
      const y = baseY - Math.abs(wave) * amp * scale * env - env * 2.2;
      ctx.lineTo(x, y);
    }
    ctx.lineTo(w - 4, baseY);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  };

  if (dark) {
    layer(1.3, 1.08, 'rgba(99, 102, 241, 0.50)');
    layer(0.0, 0.82, 'rgba(56, 189, 248, 0.92)');
  } else {
    layer(1.3, 1.08, 'rgba(79, 70, 229, 0.44)');
    layer(0.0, 0.82, 'rgba(2, 132, 199, 0.88)');
  }
  wavePhase += appState === 'listening' ? 0.16 : 0.10;
}

function setRunState(state) {
  appState = state;
  const active = ['listening', 'thinking', 'acting', 'waiting_approval', 'waiting_user'].includes(state);
  if (active && !sheetOpen) {
    goalInput.classList.add('hidden');
    waveCanvas.classList.remove('hidden');
    if (!waveTimer) waveTimer = setInterval(drawWave, 24);
  } else {
    goalInput.classList.remove('hidden');
    waveCanvas.classList.add('hidden');
    if (waveTimer) clearInterval(waveTimer), (waveTimer = null);
  }

  actionBtn.classList.toggle('stopping', active);
  micIcon.classList.toggle('hidden', active);
  stopIcon.classList.toggle('hidden', !active);
  yieldBanner.classList.toggle('hidden', state !== 'yielded');
  goalInput.placeholder = state === 'yielded' ? 'Paused — press Enter to resume…' : 'Ask Aaro…';
  syncHeight();
}

function showBubble(text, kind = 'info') {
  bubbleCard.classList.remove('hidden', 'warn', 'error');
  if (kind === 'warn' || kind === 'error') bubbleCard.classList.add(kind);
  bubbleTag.textContent = kind === 'error' ? 'Aaro · Problem' : kind === 'warn' ? 'Aaro · Notice' : 'Aaro';
  bubbleText.textContent = text;
  syncHeight();
}

function addFeed(text) {
  const box = document.getElementById('feedBox');
  const div = document.createElement('div');
  div.className = 'feed-line';
  div.textContent = text;
  box.appendChild(div);
  while (box.children.length > 80) box.removeChild(box.firstChild);
  box.scrollTop = box.scrollHeight;
}

function openPage(name) {
  currentPage = name;
  sheetOpen = true;
  sheet.classList.remove('hidden');
  shell.classList.add('expanded');
  closeBtn.classList.remove('hidden');
  sheet.querySelectorAll('.page').forEach((p) => p.classList.toggle('active', p.dataset.page === name));
  setRunState(appState);
  if (name === 'hub') refreshHub();
  syncHeight();
}

function closeSheet() {
  sheetOpen = false;
  sheet.classList.add('hidden');
  shell.classList.remove('expanded');
  closeBtn.classList.add('hidden');
  setRunState(appState);
  syncHeight();
}

async function refreshHub() {
  const q = document.getElementById('hubSearch').value.trim().toLowerCase();
  const list = document.getElementById('hubList');
  const videoBox = document.getElementById('hubVideoBox');
  const flowBtns = document.getElementById('hubFlowBtns');
  const searchEl = document.getElementById('hubSearch');

  const isVideo = hubTab === 'video';
  list.classList.toggle('hidden', isVideo);
  searchEl.classList.toggle('hidden', isVideo);
  videoBox.classList.toggle('hidden', !isVideo);
  flowBtns.classList.toggle('hidden', hubTab !== 'flows');

  if (isVideo) {
    syncHeight();
    return;
  }

  list.innerHTML = '';
  let rows = [];
  if (hubTab === 'apps') {
    try {
      const r = await window.aaro.call('list_windows');
      windowsList = r.windows || [];
    } catch {}
    rows = windowsList
      .filter((t) => !q || t.toLowerCase().includes(q))
      .map((t) => ({ label: `▣  ${t}`, onClick: () => (closeSheet(), window.aaro.call('focus_window', { title: t })) }));
  } else if (hubTab === 'quick') {
    rows = QUICK_CMDS
      .filter((c) => !q || c.includes(q))
      .map((c) => ({ label: `⚡  ${c}`, onClick: () => (closeSheet(), window.aaro.call('run_goal', { goal: c })) }));
  } else if (hubTab === 'flows') {
    rows = workflows
      .filter((w) => !q || `${w.name} ${w.goal}`.toLowerCase().includes(q))
      .map((w) => ({ label: `★  ${w.name} — ${w.goal}`, onClick: () => (closeSheet(), window.aaro.call('run_goal', { goal: w.goal })) }));
  } else if (hubTab === 'recent') {
    rows = [...recentGoals]
      .reverse()
      .filter((g) => !q || g.toLowerCase().includes(q))
      .map((g) => ({ label: `↻  ${g}`, onClick: () => (closeSheet(), window.aaro.call('run_goal', { goal: g })) }));
  }

  if (!rows.length) {
    const empty = document.createElement('div');
    empty.className = 'hub-item';
    empty.textContent = 'No matches — press Enter to run.';
    list.appendChild(empty);
  } else {
    rows.forEach((r) => {
      const el = document.createElement('div');
      el.className = 'hub-item';
      el.textContent = r.label;
      el.addEventListener('click', r.onClick);
      list.appendChild(el);
    });
  }
  syncHeight();
}

// --- Smooth OS-native pointer dragging (works everywhere on Windows, zero -webkit-app-region bugs) ---
const barRow = document.getElementById('barRow');
const dragGrip = document.getElementById('dragGrip');
let dragState = null;
let suppressNextLogoClick = false;

function beginDragCandidate(e, sourceEl) {
  if (e.button !== 0) return;
  dragState = {
    x0: e.screenX,
    y0: e.screenY,
    active: false,
    sourceEl,
  };
}

function handlePointerMove(e) {
  if (!dragState) return;
  const dist = Math.hypot(e.screenX - dragState.x0, e.screenY - dragState.y0);
  if (!dragState.active && dist >= 4) {
    dragState.active = true;
    if (dragState.sourceEl === goalInput) goalInput.blur();
    barRow.classList.add('dragging');
    dragGrip.classList.add('dragging');
    window.aaro.dragStart();
  }
  if (dragState.active) {
    window.aaro.dragMove();
  }
}

function handlePointerUp() {
  if (!dragState) return;
  const wasDragging = dragState.active;
  const src = dragState.sourceEl;
  dragState = null;
  barRow.classList.remove('dragging');
  dragGrip.classList.remove('dragging');
  if (wasDragging) {
    window.aaro.dragEnd();
    if (src === logoBtn) suppressNextLogoClick = true;
  }
}

dragGrip.addEventListener('pointerdown', (e) => {
  e.preventDefault();
  dragState = { x0: e.screenX, y0: e.screenY, active: true, sourceEl: dragGrip };
  barRow.classList.add('dragging');
  dragGrip.classList.add('dragging');
  window.aaro.dragStart();
});
barRow.addEventListener('pointerdown', (e) => {
  if (e.target === barRow || e.target === waveCanvas) {
    e.preventDefault();
    dragState = { x0: e.screenX, y0: e.screenY, active: true, sourceEl: barRow };
    barRow.classList.add('dragging');
    window.aaro.dragStart();
  }
});
logoBtn.addEventListener('pointerdown', (e) => beginDragCandidate(e, logoBtn));
goalInput.addEventListener('pointerdown', (e) => beginDragCandidate(e, goalInput));
window.addEventListener('pointermove', handlePointerMove);
window.addEventListener('pointerup', handlePointerUp);
window.addEventListener('pointercancel', handlePointerUp);

// --- Event wiring ---
logoBtn.addEventListener('click', () => {
  if (suppressNextLogoClick) {
    suppressNextLogoClick = false;
    return;
  }
  sheetOpen ? closeSheet() : openPage('home');
});
closeBtn.addEventListener('click', closeSheet);

actionBtn.addEventListener('click', () => {
  if (['listening', 'thinking', 'acting', 'paused', 'yielded'].includes(appState)) {
    window.aaro.call('stop');
  } else {
    window.aaro.call('mic_listen').catch((err) => showBubble(String(err.message || err), 'error'));
  }
});

goalInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    const txt = goalInput.value.trim();
    if (!txt) {
      if (appState === 'yielded' || appState === 'paused') window.aaro.call('resume');
      return;
    }
    goalInput.value = '';
    bubbleCard.classList.add('hidden');
    closeSheet();
    recentGoals.push(txt);
    if (recentGoals.length > 20) recentGoals.shift();
    window.aaro.call('run_goal', { goal: txt }).catch((err) => { goalInput.value = txt; showBubble(String(err.message || err), 'error'); });
  } else if (e.key === 'Escape' && sheetOpen) {
    closeSheet();
  }
});

document.querySelectorAll('[data-go]').forEach((btn) => {
  btn.addEventListener('click', () => openPage(btn.dataset.go));
});

document.getElementById('resumeBtn').addEventListener('click', () => window.aaro.call('resume'));
document.getElementById('bubbleClose').addEventListener('click', () => (bubbleCard.classList.add('hidden'), syncHeight()));
document.getElementById('bubbleCopy').addEventListener('click', () => {
  navigator.clipboard.writeText(bubbleText.textContent || '');
  document.getElementById('bubbleCopy').textContent = 'Copied';
});

document.getElementById('approveDeny').addEventListener('click', () => (approvalCard.classList.add('hidden'), syncHeight(), window.aaro.call('approve', { verdict: 'deny' })));
document.getElementById('approveSession').addEventListener('click', () => (approvalCard.classList.add('hidden'), syncHeight(), window.aaro.call('approve', { verdict: 'allow_session' })));
document.getElementById('approveAllow').addEventListener('click', () => (approvalCard.classList.add('hidden'), syncHeight(), window.aaro.call('approve', { verdict: 'allow' })));

// Segmented controls
document.getElementById('showInSeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  setSegActive(e.currentTarget, e.target.dataset.val);
  savePatch({ show_in_mode: e.target.dataset.val });
});
document.getElementById('langSeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  setSegActive(e.currentTarget, e.target.dataset.val);
  savePatch({ voice_language: e.target.dataset.val });
});
document.getElementById('pauseSeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  setSegActive(e.currentTarget, e.target.dataset.val);
  savePatch({ voice_pause_seconds: Number(e.target.dataset.val) });
});
document.getElementById('safetySeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  setSegActive(e.currentTarget, e.target.dataset.val);
  savePatch({ safety_mode: e.target.dataset.val });
});
document.getElementById('themeSeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  setSegActive(e.currentTarget, e.target.dataset.val);
  savePatch({ ui_theme: e.target.dataset.val });
});
document.getElementById('hubSeg').addEventListener('click', (e) => {
  if (!e.target.dataset.val) return;
  hubTab = e.target.dataset.val;
  setSegActive(e.currentTarget, hubTab);
  refreshHub();
});

// Inputs & toggles
document.getElementById('autostartChk').addEventListener('change', (e) => window.aaro.setAutostart(e.target.checked));
document.getElementById('ttsChk').addEventListener('change', (e) => savePatch({ tts_enabled: e.target.checked }));
document.getElementById('yieldChk').addEventListener('change', (e) => savePatch({ mouse_yield_enabled: e.target.checked }));
document.getElementById('redactChk').addEventListener('change', (e) => savePatch({ redact_sensitive_windows: e.target.checked }));
document.getElementById('cursorChk').addEventListener('change', (e) => savePatch({ show_ai_cursor: e.target.checked }));
document.getElementById('glowChk').addEventListener('change', (e) => savePatch({ show_border_glow: e.target.checked }));
document.getElementById('hideChk').addEventListener('change', (e) => savePatch({ hide_overlay_from_capture: e.target.checked }));

document.getElementById('eyeBtn').addEventListener('click', () => {
  const el = document.getElementById('apiKeyInput');
  const isPwd = el.type === 'password';
  el.type = isPwd ? 'text' : 'password';
  document.getElementById('eyeBtn').textContent = isPwd ? 'Hide' : 'Show';
});
document.getElementById('providerSelect').addEventListener('change', (e) => {
  const prov = e.target.value;
  const defaults = providerModels[prov] || [];
  renderModelOptions(defaults);
  const nextModel = defaults[0] || settings.model_name;
  const nextUrl = providerUrls[prov] || '';
  settings.ai_provider = prov;
  settings.api_base_url = nextUrl;
  settings.model_name = nextModel;
  syncProviderUi();
  document.getElementById('aiStatus').textContent = 'Click Test Key & Fetch Models to verify this key.';
  savePatch({ ai_provider: prov, api_base_url: nextUrl, model_name: nextModel });
  syncHeight();
});
document.getElementById('baseUrlInput').addEventListener('change', (e) => savePatch({ api_base_url: e.target.value.trim() }));
document.getElementById('apiKeyInput').addEventListener('change', (e) => savePatch({ api_key: e.target.value.trim() }));
document.getElementById('modelSelect').addEventListener('change', (e) => savePatch({ model_name: e.target.value }));
document.getElementById('turnsInput').addEventListener('change', (e) => savePatch({ max_steps: Number(e.target.value) }));
document.getElementById('delayInput').addEventListener('change', (e) => savePatch({ step_delay_seconds: Number(e.target.value) }));
document.getElementById('edgeInput').addEventListener('change', (e) => savePatch({ capture_max_edge: Number(e.target.value) }));

document.getElementById('fetchModelsBtn').addEventListener('click', async () => {
  const status = document.getElementById('aiStatus');
  const prov = document.getElementById('providerSelect').value;
  const key = document.getElementById('apiKeyInput').value.trim();
  const baseUrl = document.getElementById('baseUrlInput').value.trim();
  status.textContent = `Checking ${PROVIDER_NAMES[prov] || prov} API…`;
  try {
    const res = await window.aaro.call('fetch_models', { provider: prov, api_key: key, base_url: baseUrl });
    if (res.error) {
      status.textContent = `Error: ${res.error}`;
      return;
    }
    if (res.model_labels) modelLabels = { ...modelLabels, ...res.model_labels };
    const list = res.models || [];
    renderModelOptions(list);
    const sel = document.getElementById('modelSelect');
    const chosen = list.includes(settings.model_name) ? settings.model_name : list[0];
    const switched = chosen && settings.model_name && chosen !== settings.model_name;
    if (chosen) {
      sel.value = chosen;
      await savePatch({ ai_provider: prov, api_base_url: baseUrl, api_key: key, model_name: chosen });
    }
    const hidden = Number(res.hidden_count || 0);
    const hiddenNote = hidden > 0 ? ` (${hidden} incompatible hidden)` : '';
    const switchNote = switched ? ` · switched to ${labelForModel(chosen).split(' · ')[0]}` : '';
    status.textContent = `Key OK · ${list.length} usable model${list.length === 1 ? '' : 's'}${hiddenNote}${switchNote}.`;
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  }
});

document.getElementById('testCursorBtn').addEventListener('click', () => window.aaro.call('test_cursor'));
document.getElementById('showNumbersBtn').addEventListener('click', () => (closeSheet(), window.aaro.call('run_goal', { goal: 'show numbers' })));
document.getElementById('resetPosBtn').addEventListener('click', () => window.aaro.resetPosition());
document.getElementById('quitBtn').addEventListener('click', () => window.aaro.quit());
document.getElementById('ghBtn').addEventListener('click', () => window.aaro.openExternal('https://github.com/spideyyyyyyy7/aaro'));
document.querySelectorAll('[data-path]').forEach((b) => b.addEventListener('click', () => window.aaro.call('open_path', { target: b.dataset.path })));

document.getElementById('hubSearch').addEventListener('input', refreshHub);
document.getElementById('hubSearch').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    const txt = e.target.value.trim();
    if (txt) {
      e.target.value = '';
      closeSheet();
      window.aaro.call('run_goal', { goal: txt });
    }
  }
});

document.getElementById('addFlowBtn').addEventListener('click', async () => {
  const name = prompt('Workflow name:');
  if (!name) return;
  const goal = prompt('Command / goal:');
  if (!goal) return;
  const res = await window.aaro.call('save_workflow', { name, goal });
  workflows = res.workflows || [];
  refreshHub();
});

document.getElementById('ytRunBtn').addEventListener('click', async () => {
  const src = document.getElementById('ytUrl').value.trim();
  const mode = document.getElementById('ytMode').value;
  const st = document.getElementById('ytStatus');
  const out = document.getElementById('ytOutput');
  if (!src) {
    st.textContent = 'Enter a YouTube URL or local video path.';
    return;
  }
  st.textContent = 'Analyzing video with Gemini…';
  out.classList.add('hidden');
  syncHeight();
  const res = await window.aaro.call('analyze_video', { source: src, mode });
  if (res.error) {
    st.textContent = `Error: ${res.error}`;
    return;
  }
  out.textContent = res.text || '';
  out.classList.remove('hidden');
  st.textContent = res.saved ? `Saved: ${res.saved}` : 'Done.';
  syncHeight();
});

// Events from Python engine
window.aaro.onEvent((msg) => {
  if (msg.event === 'ready') {
    init();
  } else if (msg.event === 'state') {
    setRunState(msg.state);
  } else if (msg.event === 'feed') {
    addFeed(msg.text);
  } else if (msg.event === 'bubble') {
    showBubble(msg.text, msg.kind || 'info');
  } else if (msg.event === 'approval') {
    approvalTitle.textContent = `Safety check · ${(msg.risk || '').toUpperCase()}`;
    approvalReason.textContent = msg.reason || '';
    approvalDetail.textContent = JSON.stringify(msg.action || {}, null, 2).slice(0, 360);
    approveSession.classList.toggle('hidden', !(msg.risk === 'moderate' && msg.action?.action === 'run_shell'));
    approvalCard.classList.remove('hidden');
    syncHeight();
  } else if (msg.event === 'ask') {
    const ans = prompt(msg.question || 'Input needed:');
    window.aaro.call('answer_user', { answer: ans });
  } else if (msg.event === 'open_video') {
    hubTab = 'video';
    setSegActive(document.getElementById('hubSeg'), 'video');
    document.getElementById('ytUrl').value = msg.url || '';
    openPage('hub');
  }
});

window.aaro.onUi((msg) => {
  if (msg.action === 'focus_input') goalInput.focus();
  else if (msg.action === 'open_hub') openPage('hub');
  else if (msg.action === 'open_ai') openPage('ai');
  else if (msg.action === 'open_video') {
    hubTab = 'video';
    setSegActive(document.getElementById('hubSeg'), 'video');
    openPage('hub');
  }
});

async function init() {
  try {
    const data = await window.aaro.call('get_state');
    document.getElementById('verTxt').textContent = `Version ${data.version || '3.0.0'}`;
    windowsList = data.windows || [];
    workflows = data.workflows || [];
    recentGoals = data.recent || [];
    document.getElementById('micStatus').textContent = data.mic_available
      ? 'Microphone ready (PyAudio detected).'
      : 'Optional: run `pip install SpeechRecognition pyaudio` for voice input.';
    providerModels = data.provider_models || {};
    providerUrls = data.provider_urls || {};
    modelLabels = data.model_labels || {};
    applySettingsToUi(data.settings || {}, data.models || []);
    document.getElementById('autostartChk').checked = await window.aaro.getAutostart();
  } catch (err) { showBubble(String(err.message || err), 'error'); }
  syncHeight();
}

setTimeout(init, 350);
