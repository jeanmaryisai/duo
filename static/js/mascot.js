/* Mascots — a small pixel-art sprite engine.

   Each partner has one animal rendered on its own <canvas> at a 16x18 logical
   resolution, scaled up with `image-rendering: pixelated` so the pixels stay
   crisp. The character art lives in ./sprites.js as string pixel maps; this
   file tints the accent with the partner's ink, animates a subtle idle, a
   speed-driven walk cycle, a facing flip, and a library of expressive
   gestures (waves, hugs, spins, hearts, tears…), then blits everything to the
   canvas each frame.

   Two motions are kept separate:
   - Position across the stage is spring-eased and applied to the element via a
     CSS translate — smooth, sub-pixel, the consequence of a player tapping.
   - The sprite itself animates on discrete pixel frames drawn to the canvas
     (poses, squash & stretch, hops, overlays), for a retro-arcade feel.

   Nothing loops on a timer for its own sake. The idle breath/blink is the one
   deliberate "feels alive" touch and, like the walk cycle, it is gated on
   `prefers-reduced-motion`; when that is set, the sprite holds a static idle
   frame. A gesture is always the consequence of an explicit action, so it may
   still play once even under reduced motion. */
import { prefersReducedMotion } from './bus.js';
import {
  SPRITE_W, SPRITE_H, GLYPHS, resolveSkin, SKIN_KEYS, SKIN_LABELS,
} from './sprites.js';

// Visible canvas is a square logical grid; the 16x18 sprite is centred in it
// so hops, rotations and floating overlays (hearts, Zzz) have headroom without
// clipping. The sprite's centre lands on the canvas centre.
const V = 32;
const SX = (V - SPRITE_W) / 2;        // sprite left within the canvas (=8)
const SY = 7;                         // sprite top within the canvas
const CX = V / 2;                     // sprite centre x on the canvas (=16)
const CY = SY + SPRITE_H / 2;         // sprite centre y on the canvas (=16)
const ANCHOR = 26 / V;                // element vertical anchor (matches old 52/64)

const INK_FALLBACK = { '--ink-one': '#f0426b', '--ink-two': '#4fbf6a' };
const TEAR = '#7fc3e8';               // soft blue for crying
const SHARED = '#f2c94c';             // butter yellow shared accent (sparkles)

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const clamp01 = (v) => clamp(v, 0, 1);
const smooth = (t) => { t = clamp01(t); return t * t * (3 - 2 * t); };

// Spring easing for position (unchanged behaviour from the original mascot).
const spring = (current, target, velocity, stiffness, damping, dt) => {
  const force = (target - current) * stiffness;
  const nextV = (velocity + force * dt) * damping;
  return [current + nextV * dt, nextV];
};

/* --- colour helpers ---------------------------------------------------- */

// Accept an ink as a hex, an rgb()/rgba(), or a `var(--ink-one)` reference
// (which is what the room passes). CSS variables are resolved live off the
// stylesheet so the mascot always matches the current theme; if the property
// is unset (e.g. a standalone page with no stylesheet) fall back to the
// Verger palette.
function resolveInk(ink) {
  if (typeof ink !== 'string') return '#f0426b';
  const s = ink.trim();
  const m = s.match(/^var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+))?\)$/);
  if (!m) return s || '#f0426b';
  let value = '';
  try {
    value = getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim();
  } catch (_) { /* no DOM/stylesheet */ }
  if (value) return value;
  if (m[2]) return m[2].trim();
  return INK_FALLBACK[m[1]] || '#f0426b';
}

function hexToRgb(hex) {
  let h = String(hex).trim().replace('#', '');
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const n = parseInt(h, 16);
  if (Number.isNaN(n) || h.length !== 6) return [240, 66, 107];
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function rgba(hex, a) { const [r, g, b] = hexToRgb(hex); return `rgba(${r},${g},${b},${a})`; }

/* --- low-level pixel plotting (into the 16x18 sprite canvas) ------------ */

function px(ctx, x, y, color) {
  if (!color || x < 0 || y < 0 || x >= SPRITE_W || y >= SPRITE_H) return;
  ctx.fillStyle = color;
  ctx.fillRect(x | 0, y | 0, 1, 1);
}
function rect(ctx, x, y, w, h, color) {
  if (!color) return;
  ctx.fillStyle = color;
  ctx.fillRect(x | 0, y | 0, w, h);
}

/* --- face & limbs drawn procedurally over the body --------------------- */
// Bodies carry no mouth (and only a plain baked eye), so every character gets
// the whole expression set from these few routines.

function drawEyes(ctx, skin, colors, expr) {
  if (expr === 'idle' || expr === 'surprised' || expr === 'angry') return; // keep baked eyes
  const bg = colors[skin.eyeBg] || colors['#'];
  const line = colors.o;
  for (const [x, y, w, h] of skin.eyes) {
    rect(ctx, x, y, w, h, bg);                       // paint over the baked eye
    const cx = x + (w >> 1);
    const cy = y + (h >> 1);
    if (expr === 'blink' || expr === 'sleepy') {
      rect(ctx, x, cy, w, 1, line);                  // gentle closed slit
    } else if (expr === 'happy' || expr === 'love') {
      px(ctx, cx - 1, cy + 1, line);                 // ^ happy caret
      px(ctx, cx, cy, line);
      px(ctx, cx + 1, cy + 1, line);
    } else if (expr === 'cry') {
      px(ctx, x, y, line);                           // >< squeezed shut
      px(ctx, x + Math.min(1, w - 1), y + 1, line);
      px(ctx, x + w - 1, y, line);
      px(ctx, x + w - 1 - Math.min(1, w - 1), y + 1, line);
    }
  }
}

function drawBrows(ctx, skin, colors) {
  const line = colors.o;
  const [l, r] = skin.eyes;
  const by = skin.browY;
  // Furrowed inward-and-down: outer pixel high, inner pixel a row lower.
  px(ctx, l[0] - 1, by, line); px(ctx, l[0], by, line); px(ctx, l[0] + 1, by + 1, line);
  const rx = r[0] + r[2] - 1;
  px(ctx, rx + 1, by, line); px(ctx, rx, by, line); px(ctx, rx - 1, by + 1, line);
}

function drawMouth(ctx, skin, colors, kind) {
  if (!skin.hasMouth) return;                        // frog/owl keep their beak/wide mouth
  const line = colors.o;
  const [mx, my] = skin.mouth;
  if (kind === 'smile') {                            // ‿  ends up, middle down
    px(ctx, mx - 1, my - 1, line); px(ctx, mx, my, line); px(ctx, mx + 1, my - 1, line);
  } else if (kind === 'frown') {                     // ∩
    px(ctx, mx - 1, my, line); px(ctx, mx, my - 1, line); px(ctx, mx + 1, my, line);
  } else if (kind === 'o') {                         // surprised
    rect(ctx, mx, my - 1, 1, 2, line);
  } else {                                           // neutral line
    rect(ctx, mx - 1, my - 1, 3, 1, line);
  }
}

function drawFace(ctx, skin, colors, expr) {
  drawEyes(ctx, skin, colors, expr);
  if (expr === 'angry') drawBrows(ctx, skin, colors);
  let kind = 'line';
  if (expr === 'happy' || expr === 'love') kind = 'smile';
  else if (expr === 'angry' || expr === 'cry') kind = 'frown';
  else if (expr === 'surprised') kind = 'o';
  drawMouth(ctx, skin, colors, kind);
}

// A raised paw for wave / high-five / hug, and crossed arms for a sulk. These
// are additive overlays on forgiving spots, so a pixel of drift still reads.
function drawArms(ctx, skin, colors, arm) {
  const body = colors['#'];
  const line = colors.o;
  if (!arm) return;
  if (arm.cross) {
    rect(ctx, 6, 12, 2, 2, body); px(ctx, 6, 12, line);
    rect(ctx, 8, 12, 2, 2, body); px(ctx, 9, 13, line);
    return;
  }
  for (const side of ['l', 'r']) {
    const raise = clamp01(side === 'l' ? arm.l : arm.r);
    if (raise <= 0) continue;
    const sh = skin.arm[side];
    const dir = side === 'l' ? -1 : 1;
    const hx = Math.round(sh[0] + dir + (arm.wig || 0) * dir);
    const hy = Math.round(sh[1] - raise * 6);
    rect(ctx, sh[0], sh[1] - 1, 1, 2, body);          // upper arm stub
    rect(ctx, hx, hy, 2, 2, body);                    // paw
    px(ctx, hx + (dir > 0 ? 1 : 0), hy, line);        // outline hint
  }
}

/* --- overlay glyphs drawn in canvas "world" space ---------------------- */
// These float above/around the head and do NOT flip or rotate with the body.
function drawGlyph(ctx, name, cx, cy, color, scale, alpha) {
  const g = GLYPHS[name];
  if (!g) return;
  ctx.globalAlpha = clamp01(alpha == null ? 1 : alpha);
  ctx.fillStyle = color;
  const w = g[0].length;
  const x0 = cx - (w * scale) / 2;
  const y0 = cy - (g.length * scale) / 2;
  for (let gy = 0; gy < g.length; gy++) {
    const row = g[gy];
    for (let gx = 0; gx < w; gx++) {
      if (row[gx] !== '.') ctx.fillRect(Math.round(x0 + gx * scale), Math.round(y0 + gy * scale), Math.ceil(scale), Math.ceil(scale));
    }
  }
  ctx.globalAlpha = 1;
}

/* --- gestures ----------------------------------------------------------
   Each returns a pose partial for local time `t` (seconds). Fields:
     dur                 total length; the gesture ends and returns to idle
     dx,dy               screen-space offset (px), dx respects `facing`
     rot                 rotation in degrees (a symmetric wiggle/spin)
     sx,sy               scale — squash & stretch
     expr                face expression name
     arm                 {l,r,wig} raised paws, or {cross:true}
     overlays            [{glyph,cx,cy,color,scale,alpha}] floating stamps
   `self` exposes .facing and .ink for direction- and partner-aware bits. */
const GESTURES = {
  // coucou — a happy lean-wiggle with a waving paw.
  wave: (t, self) => {
    const dur = 1.4; const k = 1 - t / dur;
    return {
      dur, expr: 'happy',
      rot: Math.sin(t * 16) * 7 * k,
      arm: { r: 1, wig: Math.sin(t * 16) * 1.3 },
      overlays: [{ glyph: 'spark', cx: CX + self.facing * 8, cy: 6, color: SHARED, scale: 0.7, alpha: (0.5 + 0.5 * Math.sin(t * 16)) * k }],
    };
  },

  // câlin — hop in, arms forward, a heart puffs out at the end.
  hug: (t, self) => {
    const dur = 1.6; const p = t / dur;
    const hop = Math.sin(clamp01(p * 1.4) * Math.PI);
    const ov = [];
    if (p > 0.45) ov.push({ glyph: 'heart', cx: CX, cy: 10 - (p - 0.45) * 16, color: self.ink, scale: 1, alpha: (1 - p) * 1.7 });
    return { dur, expr: 'happy', dy: -hop * 4, sx: 1 + hop * 0.05, sy: 1 - hop * 0.05, arm: { l: 0.7, r: 0.7 }, overlays: ov };
  },

  // boop — a quick lunge forward and back with a surprised blip.
  poke: (t, self) => {
    const dur = 0.9; const p = t / dur;
    const lunge = Math.sin(clamp01(p * 2) * Math.PI);
    const contact = p > 0.35 && p < 0.6;
    return {
      dur, expr: p < 0.5 ? 'surprised' : 'happy',
      dx: self.facing * lunge * 4,
      sx: contact ? 1.1 : 1, sy: contact ? 0.9 : 1,
      overlays: contact ? [{ glyph: 'excl', cx: CX + self.facing * 7, cy: 6, color: SHARED, scale: 1, alpha: 1 }] : [],
    };
  },

  // tourner — two full spins with a sparkle orbit.
  spin: (t) => {
    const dur = 1.1; const p = t / dur;
    const rot = 720 * smooth(p);
    const pop = Math.sin(p * Math.PI) * 0.08;
    const a = (rot * Math.PI) / 180;
    return {
      dur, expr: 'happy', rot, sx: 1 + pop, sy: 1 + pop,
      overlays: [0, 2.1, 4.2].map((o) => ({ glyph: 'spark', cx: CX + Math.cos(a + o) * 9, cy: CY - SY + Math.sin(a + o) * 6 - 4, color: SHARED, scale: 0.6, alpha: Math.sin(p * Math.PI) })),
    };
  },

  // bouder — hunch, cross arms, grumpy cloud and a huff.
  sulk: (t) => {
    const dur = 1.8; const p = t / dur;
    return {
      dur, expr: 'angry',
      dy: 1.5 * smooth(clamp01(p * 3)),
      rot: p < 0.25 ? Math.sin(t * 22) * 1.4 : 0,
      sx: 0.98, sy: 0.96,
      arm: { cross: true },
      overlays: [
        { glyph: 'cloud', cx: CX, cy: 3, color: '#7d8a80', scale: 1, alpha: 0.9 },
        { glyph: 'excl', cx: CX + 6, cy: 2, color: SHARED, scale: 0.8, alpha: p < 0.6 ? 1 : clamp01((1 - p) / 0.4) },
      ],
    };
  },

  // danser — a bouncy two-step with music notes.
  dance: (t, self) => {
    const dur = 2.0; const beat = t * 6;
    return {
      dur, expr: 'happy',
      dx: Math.sin(beat) * 3,
      rot: Math.sin(beat) * 10,
      dy: -Math.abs(Math.sin(beat * 2)) * 3,
      sx: 1 + Math.sin(beat * 2) * 0.05, sy: 1 - Math.sin(beat * 2) * 0.05,
      overlays: [
        { glyph: 'note', cx: CX - 7 + Math.sin(beat) * 2, cy: 5 - Math.abs(Math.cos(beat)) * 2, color: self.ink, scale: 1, alpha: 0.9 },
        { glyph: 'note', cx: CX + 7 - Math.sin(beat) * 2, cy: 4 - Math.abs(Math.sin(beat)) * 2, color: SHARED, scale: 1, alpha: 0.9 },
      ],
    };
  },

  // cœur — a rising, growing heart with a soft bounce.
  heart: (t, self) => {
    const dur = 1.6; const p = t / dur;
    return {
      dur, expr: 'love',
      dy: -Math.abs(Math.sin(t * 6)) * 2 * (1 - p),
      sx: 1 + Math.sin(t * 8) * 0.03,
      overlays: [{ glyph: 'heart', cx: CX, cy: 12 - p * 12, color: self.ink, scale: 1 + p * 0.7, alpha: p < 0.15 ? p / 0.15 : (1 - p) * 1.15 }],
    };
  },

  // dodo — settle down, breathe slowly, and float a Zzz.
  sleep: (t) => {
    const dur = 2.4; const breathe = Math.sin(t * 2.5);
    const zs = [0, 1, 2].map((i) => {
      const ph = ((t * 0.7 + i * 0.34) % 1);
      return { glyph: 'z', cx: CX + 5 + i * 1.6 + ph * 3, cy: 8 - ph * 7, color: '#f6f1e4', scale: 0.8 + i * 0.25, alpha: 1 - ph };
    });
    return { dur, expr: 'sleepy', dy: 1 + breathe * 0.4, sx: 1 - breathe * 0.02, sy: 1 + breathe * 0.03, rot: 6, overlays: zs };
  },

  // high-five — crouch, spring up, paw to the sky, a star on impact.
  highfive: (t, self) => {
    const dur = 1.2; const p = t / dur;
    const up = Math.sin(clamp01(p * 1.5) * Math.PI);
    return {
      dur, expr: 'happy',
      dy: -up * 5,
      sy: p < 0.15 ? 0.9 : 1, sx: p < 0.15 ? 1.08 : 1,
      arm: { r: 0.6 + up * 0.4 },
      overlays: up > 0.7 ? [{ glyph: 'star', cx: CX + self.facing * 6, cy: 3, color: SHARED, scale: 1, alpha: clamp01((up - 0.7) / 0.3) }] : [],
    };
  },

  // pleurer — tremble, slump, and shed repeating tears from both eyes.
  cry: (t) => {
    const dur = 2.0; const p = t / dur;
    const tears = [];
    for (const ex of [CX - 3.5, CX + 3.5]) {
      for (const off of [0, 0.5]) {
        const ph = ((t * 1.2 + off) % 1);
        tears.push({ glyph: 'drop', cx: ex, cy: 11 + ph * 8, color: TEAR, scale: 0.7, alpha: (1 - ph) * 0.95 });
      }
    }
    return {
      dur, expr: 'cry',
      dx: Math.sin(t * 30) * 0.6 * (1 - p * 0.5),
      dy: 1 * smooth(clamp01(p * 3)),
      sx: 1 - 0.05 * smooth(p), sy: 1 - 0.03 * smooth(p),
      overlays: tears,
    };
  },
};

/* --- the mascot -------------------------------------------------------- */

/* Accessories.

   A second axis on top of the species, so a mascot can be made to look like
   its player rather than just "the cat". Each entry is a list of
   [x, y, colorKey] in sprite space — the head sits around y=2..7 — so a new
   one is a few rows of data, not new code. '@' is the player's own ink.
*/
const ACCESSORIES = {
  neutral: [],
  bow: [
    [4, 1, '@'], [5, 1, '@'], [7, 1, '@'], [8, 1, '@'],
    [5, 2, '@'], [6, 2, 'k'], [7, 2, '@'],
  ],
  flower: [
    [4, 0, '@'], [3, 1, '@'], [5, 1, '@'], [4, 2, 'y'],
  ],
  cap: [
    [4, 1, '@'], [5, 1, '@'], [6, 1, '@'], [7, 1, '@'], [8, 1, '@'],
    [3, 2, '@'], [4, 2, '@'], [5, 2, '@'], [6, 2, '@'], [7, 2, '@'], [8, 2, '@'],
    [9, 2, 'k'], [10, 2, 'k'],
  ],
  glasses: [
    [4, 5, 'k'], [5, 5, 'w'], [6, 5, 'k'], [7, 5, 'w'], [8, 5, 'k'],
  ],
  crown: [
    [4, 1, 'y'], [6, 1, 'y'], [8, 1, 'y'],
    [4, 2, 'y'], [5, 2, 'y'], [6, 2, 'y'], [7, 2, 'y'], [8, 2, 'y'],
  ],
};

const ACCESSORY_KEYS = Object.keys(ACCESSORIES);

export class Mascot {
  constructor({ root, skin = 'cat', style = 'neutral', ink = '#f0426b', mirrored = false }) {
    this.skin = resolveSkin(skin);
    this.ink = resolveInk(ink);
    this.mirrored = mirrored;
    this.accessory = ACCESSORIES[style] ? style : 'neutral';

    // The colour lookup: the character palette, the two ink-driven slots, and
    // the fixed colours accessories draw with.
    this.colors = {
      ...this.skin.palette,
      '@': this.ink,
      c: rgba(this.ink, 0.45),
      k: '#1b2b22',   // outline / dark
      w: '#f2ede0',   // lens / highlight
      y: '#f2c94c',   // gold
    };

    // Element + visible canvas (fills the .mascot box, kept crisp).
    this.el = document.createElement('div');
    this.el.className = 'mascot';
    this.canvas = document.createElement('canvas');
    this.canvas.width = V;
    this.canvas.height = V;
    Object.assign(this.canvas.style, { width: '100%', height: '100%', display: 'block', imageRendering: 'pixelated' });
    this.el.appendChild(this.canvas);
    root.appendChild(this.el);
    this.ctx = this.canvas.getContext('2d');
    this.ctx.imageSmoothingEnabled = false;

    // Offscreen 16x18 sprite the body is composed into, then blitted.
    this.spr = document.createElement('canvas');
    this.spr.width = SPRITE_W;
    this.spr.height = SPRITE_H;
    this.sctx = this.spr.getContext('2d');
    this.sctx.imageSmoothingEnabled = false;

    // Precompute the static base pixels (body only, no face/limbs) once.
    this.basePixels = [];
    this.skin.rows.forEach((row, y) => {
      for (let x = 0; x < row.length; x++) {
        const ch = row[x];
        if (ch === '.') continue;
        const color = this.colors[ch];
        if (color) this.basePixels.push([x, y, color]);
      }
    });

    // Position / motion state.
    this.x = mirrored ? 0.85 : 0.15;
    this.y = 0.62;
    this.tx = this.x;
    this.ty = this.y;
    this.vx = 0; this.vy = 0;
    this.facing = mirrored ? -1 : 1;

    // Animation state.
    this.clock = 0;
    this.walkPhase = 0;
    this.gesture = null;
    this.gestureT = 0;
    this.blinkIn = 2 + Math.random() * 3;
    this.blinking = 0;

    this.render(this.basePose());   // draw an initial static frame
  }

  /* public API */
  moveTo(x, y) { this.tx = clamp01(x); this.ty = clamp01(y); }
  setRemote(x, y, facing) { this.tx = clamp01(x); this.ty = clamp01(y); if (facing) this.facing = facing < 0 ? -1 : 1; }
  play(name) { if (GESTURES[name]) { this.gesture = name; this.gestureT = 0; } }

  basePose() {
    return { dx: 0, dy: 0, rot: 0, sx: 1, sy: 1, expr: 'idle', arm: null, overlays: [], flip: this.facing };
  }

  update(dt, bounds) {
    // Spring the body toward its target; derive facing from horizontal motion.
    [this.x, this.vx] = spring(this.x, this.tx, this.vx, 90, 0.86, dt);
    [this.y, this.vy] = spring(this.y, this.ty, this.vy, 90, 0.86, dt);
    if (Math.abs(this.vx) > 0.02) this.facing = this.vx > 0 ? 1 : -1;

    const reduced = prefersReducedMotion();
    this.clock += dt;
    const pose = this.basePose();

    if (this.gesture) {
      // A gesture owns the frame; it plays fully even under reduced motion.
      this.gestureT += dt;
      const g = GESTURES[this.gesture](this.gestureT, this);
      Object.assign(pose, { ...g, flip: this.facing });
      pose.overlays = g.overlays || [];
      if (this.gestureT >= g.dur) { this.gesture = null; this.gestureT = 0; }
    } else if (!reduced) {
      // Idle breath + blink, and a walk cycle that exists only while moving.
      const speed = clamp01(Math.abs(this.vx) * 3);
      const breathe = Math.sin(this.clock * 2);
      pose.sy = 1 + breathe * 0.02;
      pose.dy = breathe * 0.3;

      if (speed > 0.05) {
        this.walkPhase += dt * (7 + speed * 9);
        pose.dy += -Math.abs(Math.sin(this.walkPhase)) * 2 * speed;
        pose.rot += Math.sin(this.walkPhase) * 3 * speed;
      }

      this.blinkIn -= dt;
      if (this.blinkIn <= 0) { this.blinking = 0.12; this.blinkIn = 2.5 + Math.random() * 4; }
      if (this.blinking > 0) { this.blinking -= dt; pose.expr = 'blink'; }
    }
    // (reduced motion, no gesture) -> the static idle base pose is used as-is.

    this.render(pose);

    // Position the element (pure translate; sprite-internal motion is on the
    // canvas). Offsets scale with the box so any .mascot size stays anchored.
    const elW = this.el.offsetWidth || 64;
    const elH = this.el.offsetHeight || 64;
    const pxx = this.x * bounds.width - elW / 2;
    const pyy = this.y * bounds.height - elH * ANCHOR;
    this.el.style.transform = `translate3d(${pxx.toFixed(1)}px, ${pyy.toFixed(1)}px, 0)`;
  }

  render(pose) {
    // 1. Compose the body into the offscreen sprite.
    const s = this.sctx;
    s.clearRect(0, 0, SPRITE_W, SPRITE_H);
    for (const [x, y, color] of this.basePixels) { s.fillStyle = color; s.fillRect(x, y, 1, 1); }
    drawArms(s, this.skin, this.colors, pose.arm);
    drawFace(s, this.skin, this.colors, pose.expr);
    // On top of the head, and it moves with the body because it is part of the
    // sprite rather than a floating overlay.
    for (const [ax, ay, key] of ACCESSORIES[this.accessory]) {
      const color = this.colors[key];
      if (color) { s.fillStyle = color; s.fillRect(ax, ay, 1, 1); }
    }

    // 2. Clear the visible canvas and lay down a ground shadow that shrinks
    //    as the sprite lifts off (dy < 0).
    const c = this.ctx;
    c.clearRect(0, 0, V, V);
    const lift = clamp01(-pose.dy / 5);
    c.globalAlpha = 0.26 * (1 - lift * 0.7);
    c.fillStyle = '#0a120d';
    const shW = (SPRITE_W * 0.42) * (1 - lift * 0.4);
    c.beginPath();
    c.ellipse(CX, SY + SPRITE_H - 1, shW, 1.7, 0, 0, Math.PI * 2);
    c.fill();
    c.globalAlpha = 1;

    // 3. Blit the sprite with the pose transform (rotate/scale/flip about its
    //    centre). imageSmoothingEnabled=false keeps the upscale blocky.
    c.save();
    c.translate(CX + pose.dx, CY + pose.dy);
    if (pose.rot) c.rotate((pose.rot * Math.PI) / 180);
    c.scale(pose.sx * (pose.flip || 1), pose.sy);
    c.imageSmoothingEnabled = false;
    c.drawImage(this.spr, -SPRITE_W / 2, -SPRITE_H / 2);
    c.restore();

    // 4. Floating overlays (hearts, Zzz, sparks) in upright world space.
    for (const o of pose.overlays) {
      drawGlyph(c, o.glyph, o.cx, o.cy, o.color, o.scale == null ? 1 : o.scale, o.alpha);
    }
  }
}

// Re-exported so a settings/preview screen can list the roster without
// reaching into the data module.
export { SKIN_KEYS, SKIN_LABELS, ACCESSORY_KEYS };
