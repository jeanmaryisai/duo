/* Screen blasts — a reaction that takes over the whole page for a moment.

   One fixed, pointer-transparent canvas over everything, drawn on a coarse
   pixel grid with smoothing off so it matches the rest of the art. The canvas
   only exists while something is happening: when the last particle dies the
   loop stops and the element goes away, so there is no permanent rAF loop
   burning battery on a phone.

   Anyone who asked their OS for reduced motion gets a short, still flash of
   the same colour instead of the animation.
*/
import { prefersReducedMotion } from './bus.js';

const PX = 4;
const INK_ONE = '#f0426b';
const INK_TWO = '#4fbf6a';
const BUTTER = '#f2c94c';

// 5x5 pixel stamps. 1 = draw, 0 = skip; small enough to read, big enough to
// recognise at a glance.
const STAMPS = {
  heart: [
    [0, 1, 0, 1, 0],
    [1, 1, 1, 1, 1],
    [1, 1, 1, 1, 1],
    [0, 1, 1, 1, 0],
    [0, 0, 1, 0, 0],
  ],
  star: [
    [0, 0, 1, 0, 0],
    [0, 1, 1, 1, 0],
    [1, 1, 1, 1, 1],
    [0, 1, 1, 1, 0],
    [0, 0, 1, 0, 0],
  ],
  block: [
    [1, 1, 1],
    [1, 1, 1],
    [1, 1, 1],
  ],
  drop: [
    [0, 1, 0],
    [1, 1, 1],
    [0, 1, 0],
  ],
  kiss: [
    [1, 1, 0, 1, 1],
    [1, 1, 1, 1, 1],
    [0, 1, 1, 1, 0],
    [1, 1, 1, 1, 1],
    [1, 1, 0, 1, 1],
  ],
};

export const BLASTS = ['hearts', 'confetti', 'storm', 'stars', 'kiss', 'shake'];

export const BLAST_LABEL = {
  hearts: 'Pluie de cœurs',
  confetti: 'Confettis',
  storm: 'Orage',
  stars: 'Étoiles',
  kiss: 'Bisou',
  shake: 'Secousse',
};

export function mountBlasts(bus) {
  let canvas = null;
  let ctx = null;
  let particles = [];
  let running = false;
  let tint = null;
  let tintUntil = 0;

  function ensureCanvas() {
    if (canvas) return;
    canvas = document.createElement('canvas');
    canvas.className = 'blast-field';
    document.body.appendChild(canvas);
    ctx = canvas.getContext('2d');
    resize();
    window.addEventListener('resize', resize);
  }

  function resize() {
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(window.innerWidth * dpr);
    canvas.height = Math.round(window.innerHeight * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
  }

  function teardown() {
    running = false;
    window.removeEventListener('resize', resize);
    canvas?.remove();
    canvas = null;
    ctx = null;
    particles = [];
  }

  function stamp(kind, x, y, color, scale, alpha) {
    const grid = STAMPS[kind] || STAMPS.block;
    const size = PX * scale;
    ctx.globalAlpha = alpha;
    ctx.fillStyle = color;
    const ox = x - (grid[0].length * size) / 2;
    const oy = y - (grid.length * size) / 2;
    for (let r = 0; r < grid.length; r += 1) {
      for (let c = 0; c < grid[r].length; c += 1) {
        if (grid[r][c]) ctx.fillRect(ox + c * size, oy + r * size, size, size);
      }
    }
  }

  function loop() {
    if (!running) return;
    requestAnimationFrame(loop);
    const w = window.innerWidth;
    const h = window.innerHeight;
    ctx.clearRect(0, 0, w, h);

    const now = performance.now();
    if (tint && now < tintUntil) {
      ctx.globalAlpha = 0.16 * ((tintUntil - now) / 420);
      ctx.fillStyle = tint;
      ctx.fillRect(0, 0, w, h);
      ctx.globalAlpha = 1;
    }

    for (let i = particles.length - 1; i >= 0; i -= 1) {
      const p = particles[i];
      p.life -= 1 / 60;
      if (p.life <= 0) { particles.splice(i, 1); continue; }
      p.vy += p.gravity / 60;
      p.x += p.vx / 60;
      p.y += p.vy / 60;
      p.spin += p.spinRate / 60;
      stamp(p.kind, p.x, p.y, p.color, p.scale, Math.min(1, p.life / p.fade));
    }
    ctx.globalAlpha = 1;

    if (!particles.length && now >= tintUntil) teardown();
  }

  function start() {
    ensureCanvas();
    if (running) return;
    running = true;
    requestAnimationFrame(loop);
  }

  function add(count, make) {
    for (let i = 0; i < count; i += 1) particles.push(make(i));
  }

  function shakeScreen() {
    document.body.classList.add('is-shaking');
    setTimeout(() => document.body.classList.remove('is-shaking'), 520);
  }

  bus.on('room.blast', ({ name, user }) => {
    const w = window.innerWidth;
    const h = window.innerHeight;
    const color = user === bus.you ? INK_ONE : INK_TWO;

    if (prefersReducedMotion()) {
      // No flying pixels; a brief, still wash of the same colour so the
      // reaction still registers.
      ensureCanvas();
      tint = name === 'storm' ? '#6f8a78' : color;
      tintUntil = performance.now() + 420;
      start();
      return;
    }

    switch (name) {
      case 'hearts':
        add(34, () => ({
          kind: 'heart', color, scale: 1 + Math.random(),
          x: Math.random() * w, y: -30 - Math.random() * h * 0.5,
          vx: (Math.random() - 0.5) * 40, vy: 90 + Math.random() * 120,
          gravity: 30, spin: 0, spinRate: 0, life: 3.2, fade: 1.2,
        }));
        break;
      case 'confetti':
        add(70, () => {
          const a = Math.random() * Math.PI * 2;
          const s = 220 + Math.random() * 380;
          return {
            kind: 'block',
            color: [INK_ONE, INK_TWO, BUTTER][Math.floor(Math.random() * 3)],
            scale: 1 + Math.random() * 1.2,
            x: w / 2, y: h * 0.55,
            vx: Math.cos(a) * s, vy: Math.sin(a) * s - 120,
            gravity: 520, spin: 0, spinRate: 0, life: 2.4, fade: 0.9,
          };
        });
        break;
      case 'storm':
        tint = '#6f8a78';
        tintUntil = performance.now() + 420;
        add(90, () => ({
          kind: 'drop', color: '#9db4a4', scale: 1,
          x: Math.random() * w, y: -20 - Math.random() * h,
          vx: -60, vy: 700 + Math.random() * 300,
          gravity: 0, spin: 0, spinRate: 0, life: 1.8, fade: 0.5,
        }));
        shakeScreen();
        break;
      case 'stars':
        add(40, () => ({
          kind: 'star', color: BUTTER, scale: 1 + Math.random(),
          x: Math.random() * w, y: Math.random() * h,
          vx: 0, vy: -30 - Math.random() * 60,
          gravity: 0, spin: 0, spinRate: 0, life: 1.6, fade: 0.8,
        }));
        break;
      case 'kiss':
        add(14, (i) => ({
          kind: 'kiss', color: INK_ONE, scale: 2 + (i % 3),
          x: w / 2 + (Math.random() - 0.5) * w * 0.5, y: h * 0.75,
          vx: (Math.random() - 0.5) * 90, vy: -140 - Math.random() * 90,
          gravity: 40, spin: 0, spinRate: 0, life: 2.6, fade: 1.1,
        }));
        break;
      case 'shake':
        shakeScreen();
        add(24, () => ({
          kind: 'block', color, scale: 1,
          x: Math.random() * w, y: Math.random() * h,
          vx: (Math.random() - 0.5) * 300, vy: (Math.random() - 0.5) * 300,
          gravity: 0, spin: 0, spinRate: 0, life: 0.7, fade: 0.4,
        }));
        break;
      default:
        return;
    }
    start();
  });
}
