/* Mascots.
   Each partner has one animal drawn as inline SVG so its parts can be posed
   individually. Motion is spring-based: a target position is set, the body
   eases toward it and the ears/tail lag behind by a frame's worth of velocity.
   Nothing here loops on a timer for its own sake — every animation is the
   consequence of an input, a gesture or a message. */
import { prefersReducedMotion } from './bus.js';

const SKINS = {
  cat:  { body: '#ffb0d8', ear: 'triangle', tail: 'curl' },
  fox:  { body: '#ff9f5a', ear: 'triangle', tail: 'bushy' },
  bun:  { body: '#f5e6ff', ear: 'long', tail: 'puff' },
  frog: { body: '#8ce68c', ear: 'none', tail: 'none' },
};

const spring = (current, target, velocity, stiffness, damping, dt) => {
  const force = (target - current) * stiffness;
  const nextV = (velocity + force * dt) * damping;
  return [current + nextV * dt, nextV];
};

export class Mascot {
  constructor({ root, skin = 'cat', ink = 'var(--ink-one)', mirrored = false }) {
    this.skin = SKINS[skin] || SKINS.cat;
    this.ink = ink;
    this.mirrored = mirrored;
    this.el = document.createElement('div');
    this.el.className = 'mascot';
    this.el.innerHTML = this.markup();
    root.appendChild(this.el);

    this.x = mirrored ? 0.85 : 0.15;
    this.y = 0.62;
    this.tx = this.x;
    this.ty = this.y;
    this.vx = 0; this.vy = 0;
    this.hop = 0; this.hopV = 0;
    this.facing = mirrored ? -1 : 1;
    this.gesture = null;
    this.gestureT = 0;
    this.blinkIn = 2 + Math.random() * 3;
    this.blinking = 0;

    this.parts = {
      root: this.el.querySelector('[data-part="root"]'),
      head: this.el.querySelector('[data-part="head"]'),
      earL: this.el.querySelector('[data-part="ear-l"]'),
      earR: this.el.querySelector('[data-part="ear-r"]'),
      tail: this.el.querySelector('[data-part="tail"]'),
      eyes: this.el.querySelectorAll('[data-part="eye"]'),
      mouth: this.el.querySelector('[data-part="mouth"]'),
      heart: this.el.querySelector('[data-part="heart"]'),
    };
  }

  markup() {
    const { body } = this.skin;
    return `
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <g data-part="root">
          <path data-part="tail" d="M46 44 q12 2 10 -10" fill="none"
                stroke="${body}" stroke-width="5" stroke-linecap="round"/>
          <ellipse cx="32" cy="44" rx="15" ry="13" fill="${body}"/>
          <g data-part="head">
            <path data-part="ear-l" d="M20 22 l-3 -12 l12 6 z" fill="${body}"/>
            <path data-part="ear-r" d="M44 22 l3 -12 l-12 6 z" fill="${body}"/>
            <circle cx="32" cy="24" r="14" fill="${body}"/>
            <ellipse data-part="eye" cx="26" cy="23" rx="2.2" ry="3" fill="#231038"/>
            <ellipse data-part="eye" cx="38" cy="23" rx="2.2" ry="3" fill="#231038"/>
            <path data-part="mouth" d="M28 30 q4 3 8 0" fill="none" stroke="#231038"
                  stroke-width="1.8" stroke-linecap="round"/>
            <circle cx="21" cy="29" r="3" fill="${this.ink}" opacity="0.45"/>
            <circle cx="43" cy="29" r="3" fill="${this.ink}" opacity="0.45"/>
          </g>
          <path data-part="heart" d="M32 6 c3 -5 11 -1 0 8 c-11 -9 -3 -13 0 -8z"
                fill="${this.ink}" opacity="0"/>
        </g>
      </svg>`;
  }

  moveTo(x, y) { this.tx = Math.min(1, Math.max(0, x)); this.ty = Math.min(1, Math.max(0, y)); }
  setRemote(x, y, facing) { this.tx = x; this.ty = y; this.facing = facing; }
  play(name) { this.gesture = name; this.gestureT = 0; if (name === 'hug' || name === 'heart') this.hopV = 2.4; }

  update(dt, bounds) {
    [this.x, this.vx] = spring(this.x, this.tx, this.vx, 90, 0.86, dt);
    [this.y, this.vy] = spring(this.y, this.ty, this.vy, 90, 0.86, dt);
    if (Math.abs(this.vx) > 0.02) this.facing = this.vx > 0 ? 1 : -1;

    // Walking bob: driven by horizontal speed, so a still mascot is still.
    const speed = Math.min(1, Math.abs(this.vx) * 3);
    this.hopV += (-this.hop * 60 - this.hopV * 6) * dt;
    this.hop += this.hopV * dt;
    const bob = Math.sin(performance.now() / 120) * 2.5 * speed + this.hop * 6;

    // The blink is a deliberate "feels alive" touch, gated off for anyone who
    // asked their OS for reduced motion — eyes just stay open.
    if (prefersReducedMotion()) {
      this.blinking = 0;
    } else {
      this.blinkIn -= dt;
      if (this.blinkIn <= 0) { this.blinking = 0.11; this.blinkIn = 2.5 + Math.random() * 4; }
      if (this.blinking > 0) this.blinking -= dt;
    }
    const lidOpen = this.blinking > 0 ? 0.12 : 1;
    this.parts.eyes.forEach((eye) => { eye.setAttribute('ry', (3 * lidOpen).toFixed(2)); });

    let tilt = this.vx * 6;
    let scale = 1;
    let heart = 0;
    if (this.gesture) {
      this.gestureT += dt;
      const t = this.gestureT;
      switch (this.gesture) {
        case 'wave': tilt += Math.sin(t * 16) * 14 * Math.max(0, 1 - t / 1.2); break;
        case 'spin': tilt = 0; scale = 1; this.parts.root.style.transform = `rotate(${t * 720}deg)`; break;
        case 'sulk': tilt = -8; this.parts.head.style.transform = `translateY(${Math.min(4, t * 8)}px)`; break;
        case 'dance': tilt += Math.sin(t * 9) * 18; scale = 1 + Math.sin(t * 18) * 0.06; break;
        case 'heart': heart = Math.max(0, 1 - t / 1.6); break;
        case 'poke': scale = 1 - Math.max(0, 0.12 - t) * 1.5; break;
        default: break;
      }
      if (t > 1.8) { this.gesture = null; this.parts.root.style.transform = ''; this.parts.head.style.transform = ''; }
    }

    this.parts.heart.setAttribute('opacity', heart.toFixed(2));
    this.parts.tail.setAttribute('transform', `rotate(${(-this.vx * 40).toFixed(1)} 46 44)`);

    const px = this.x * bounds.width - 32;
    const py = this.y * bounds.height - 52 - bob;
    this.el.style.transform =
      `translate3d(${px.toFixed(1)}px, ${py.toFixed(1)}px, 0) rotate(${tilt.toFixed(1)}deg) scale(${(scale * this.facing).toFixed(3)}, ${scale.toFixed(3)})`;
  }
}
