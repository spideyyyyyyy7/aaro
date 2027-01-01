'use strict';

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');

let state = 'idle';
let cursorVisible = false;
let curX = 0, curY = 0;
let startX = 0, startY = 0;
let targetX = 0, targetY = 0;
let animStart = 0;
let animDur = 220;
let cursorLabel = '';

let trail = [];
let ripples = [];
let highlights = [];
let badges = [];
let dragLine = null;
let pulsePhase = 0;
let dpr = window.devicePixelRatio || 1;
let activeRegion = null;

function resize() {
  dpr = window.devicePixelRatio || 1;
  canvas.width = Math.floor(window.innerWidth * dpr);
  canvas.height = Math.floor(window.innerHeight * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener('resize', resize);
resize();

if (window.aaro.onDisplay) {
  window.aaro.onDisplay((info) => {
    if (info && info.width > 0 && info.height > 0) {
      resize();
    }
  });
}

function toLocal(px, py) {
  // Pinpoint mapping: normalize physical desktop pixels against the captured monitor region
  // so 100%, 125%, 150%, 2K, 4K, and multi-monitor origins align cleanly.
  if (activeRegion && activeRegion.width > 0 && activeRegion.height > 0) {
    return {
      x: ((px - activeRegion.left) / activeRegion.width) * window.innerWidth,
      y: ((py - activeRegion.top) / activeRegion.height) * window.innerHeight,
    };
  }
  return { x: px / dpr, y: py / dpr };
}

function edgeColor() {
  if (state === 'yielded' || state === 'paused') return 'rgba(245, 158, 11, ';
  if (state === 'waiting_approval') return 'rgba(251, 146, 60, ';
  if (state === 'done') return 'rgba(16, 185, 129, ';
  if (state === 'error') return 'rgba(239, 68, 68, ';
  if (state === 'listening') return 'rgba(129, 140, 248, ';
  return 'rgba(56, 189, 248, ';
}

window.aaro.onState((s) => {
  state = s || 'idle';
  if (state === 'idle') {
    cursorVisible = false;
    dragLine = null;
  }
});

window.aaro.onOverlay((msg) => {
  if (msg.region && msg.region.width > 0 && msg.region.height > 0) {
    activeRegion = msg.region;
  }
  const h = msg.hint || {};
  const now = performance.now();

  if (h.kind === 'clear') {
    highlights = [];
    ripples = [];
    badges = [];
    trail = [];
    dragLine = null;
    cursorVisible = false;
    return;
  }

  if (h.kind === 'badges') {
    badges = Array.isArray(h.badges) ? h.badges : [];
    return;
  }

  const p = toLocal(h.x || 0, h.y || 0);
  if (h.kind === 'cursor' || h.kind === 'click') {
    startX = cursorVisible ? curX : p.x;
    startY = cursorVisible ? curY : p.y;
    targetX = p.x;
    targetY = p.y;
    animStart = now;
    animDur = 220;
    cursorVisible = true;
    cursorLabel = (h.label || '').slice(0, 26);
    if (h.kind === 'click') {
      ripples.push({ x: p.x, y: p.y, start: now, dur: 650 });
    }
  } else if (h.kind === 'drag') {
    const p2 = toLocal(h.x2 || 0, h.y2 || 0);
    dragLine = { x1: p.x, y1: p.y, x2: p2.x, y2: p2.y, exp: now + 900 };
    startX = p.x; startY = p.y;
    targetX = p2.x; targetY = p2.y;
    animStart = now;
    animDur = 360;
    cursorVisible = true;
    cursorLabel = (h.label || 'Drag').slice(0, 22);
  } else if (h.kind === 'highlight') {
    highlights.push({
      x: p.x,
      y: p.y,
      w: Math.max(12, (h.w || 80) / dpr),
      h: Math.max(12, (h.h || 40) / dpr),
      label: (h.label || '').slice(0, 48),
      exp: now + Math.max(900, h.duration_ms || 2500),
    });
  }
});

function roundRect(x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function draw() {
  const now = performance.now();
  const W = window.innerWidth;
  const H = window.innerHeight;
  ctx.clearRect(0, 0, W, H);
  pulsePhase += 0.06;

  // 1. Subtle breathing edge aura when active
  if (state !== 'idle') {
    const pulse = 0.6 + 0.4 * (0.5 + 0.5 * Math.sin(pulsePhase));
    const prefix = edgeColor();
    for (const [lw, a] of [[8, 0.14], [4, 0.28], [1.6, 0.65]]) {
      ctx.strokeStyle = `${prefix}${(a * pulse).toFixed(3)})`;
      ctx.lineWidth = lw;
      ctx.strokeRect(lw / 2, lw / 2, W - lw, H - lw);
    }
  }

  // 2. Drag path
  if (dragLine && now < dragLine.exp) {
    ctx.save();
    ctx.setLineDash([7, 6]);
    ctx.strokeStyle = 'rgba(156, 163, 175, 0.78)';
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.moveTo(dragLine.x1, dragLine.y1);
    ctx.lineTo(dragLine.x2, dragLine.y2);
    ctx.stroke();
    ctx.restore();
  } else {
    dragLine = null;
  }

  // 3. Highlight annotations
  highlights = highlights.filter((hl) => now < hl.exp);
  for (const hl of highlights) {
    const fade = Math.min(1, (hl.exp - now) / 400);
    roundRect(hl.x, hl.y, hl.w, hl.h, 10);
    ctx.fillStyle = `rgba(156, 163, 175, ${(0.18 * fade).toFixed(3)})`;
    ctx.fill();
    ctx.strokeStyle = `rgba(17, 24, 39, ${(0.88 * fade).toFixed(3)})`;
    ctx.lineWidth = 2.2;
    ctx.stroke();

    if (hl.label) {
      ctx.font = '600 12px "Segoe UI", sans-serif';
      const tw = ctx.measureText(hl.label).width + 18;
      const th = 24;
      const bx = hl.x;
      const by = Math.max(8, hl.y - th - 6);
      roundRect(bx, by, tw, th, 8);
      ctx.fillStyle = `rgba(17, 24, 39, ${(0.92 * fade).toFixed(3)})`;
      ctx.fill();
      ctx.strokeStyle = `rgba(156, 163, 175, ${(0.85 * fade).toFixed(3)})`;
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.fillStyle = `rgba(249, 250, 251, ${fade.toFixed(3)})`;
      ctx.fillText(hl.label, bx + 9, by + 16);
    }
  }

  // 4. OpenSky-style numbered control badges
  for (const b of badges) {
    const bp = toLocal(b.px || 0, b.py || 0);
    const num = String(b.id || '');
    roundRect(bp.x - 12, bp.y - 12, 24, 24, 7);
    ctx.fillStyle = 'rgba(17, 24, 39, 0.92)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(156, 163, 175, 0.9)';
    ctx.lineWidth = 1.3;
    ctx.stroke();
    ctx.font = '700 12px "Segoe UI", sans-serif';
    ctx.fillStyle = '#f9fafb';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(num, bp.x, bp.y + 0.5);
  }
  ctx.textAlign = 'start';
  ctx.textBaseline = 'alphabetic';

  // 5. Click ripple rings
  ripples = ripples.filter((r) => now - r.start < r.dur);
  for (const r of ripples) {
    const p = (now - r.start) / r.dur;
    ctx.beginPath();
    ctx.arc(r.x, r.y, 8 + p * 34, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(107, 114, 128, ${(0.85 * (1 - p)).toFixed(3)})`;
    ctx.lineWidth = 2.8 * (1 - p * 0.5);
    ctx.stroke();
  }

  // 6. Black AI cursor with soft grey border + subtle grey trail
  if (cursorVisible) {
    const t = Math.min(1, (now - animStart) / Math.max(1, animDur));
    const eased = 1 - Math.pow(1 - t, 3);
    curX = startX + (targetX - startX) * eased;
    curY = startY + (targetY - startY) * eased;
    trail.push({ x: curX, y: curY, t: now });
    if (trail.length > 22) trail = trail.slice(-22);
    trail = trail.filter((pt) => now - pt.t < 350);

    for (let i = 1; i < trail.length; i++) {
      const a = trail[i - 1];
      const b = trail[i];
      const age = Math.max(0, 1 - (now - a.t) / 350);
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = `rgba(156, 163, 175, ${(0.4 * age * (i / trail.length)).toFixed(3)})`;
      ctx.lineWidth = 2 * age + 0.6;
      ctx.stroke();
    }

    // Soft grey halo
    ctx.beginPath();
    ctx.arc(curX + 2, curY + 2, 13, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(107, 114, 128, 0.18)';
    ctx.fill();

    // Black arrow vector cursor with soft grey border
    ctx.beginPath();
    ctx.moveTo(curX, curY);
    ctx.lineTo(curX, curY + 22);
    ctx.lineTo(curX + 6, curY + 16);
    ctx.lineTo(curX + 10, curY + 25);
    ctx.lineTo(curX + 13.5, curY + 23.5);
    ctx.lineTo(curX + 9.5, curY + 14.5);
    ctx.lineTo(curX + 17, curY + 14.5);
    ctx.closePath();

    const grad = ctx.createLinearGradient(curX, curY, curX + 16, curY + 24);
    grad.addColorStop(0, '#111827');
    grad.addColorStop(1, '#000000');
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.strokeStyle = '#9ca3af';
    ctx.lineWidth = 1.6;
    ctx.stroke();

    if (cursorLabel) {
      ctx.font = '600 11px "Segoe UI", sans-serif';
      const tw = ctx.measureText(cursorLabel).width + 14;
      const th = 21;
      const px = curX + 18;
      const py = curY + 18;
      roundRect(px, py, tw, th, 9);
      ctx.fillStyle = 'rgba(17, 24, 39, 0.86)';
      ctx.fill();
      ctx.strokeStyle = 'rgba(156, 163, 175, 0.78)';
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.fillStyle = '#f3f4f6';
      ctx.fillText(cursorLabel, px + 7, py + 14);
    }
  }

  requestAnimationFrame(draw);
}

requestAnimationFrame(draw);
