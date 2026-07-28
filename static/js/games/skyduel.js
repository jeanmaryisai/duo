/* Duel aérien — renderer + input.

   The server owns the truth at 20 snapshots a second; the canvas runs at
   display rate and interpolates between the last two, so nothing teleports or
   strobes. Everything is drawn on a pixel grid with smoothing off: chunky
   sprites, hard edges, no anti-aliased gradients.

   Controls are twin-stick on both devices, so neither one is the worse one to
   play on:
     · touch  — left stick flies (point where you want to go), right stick aims
                and fires. Landscape, ideally full screen.
     · keys   — arrows/WASD to fly, the mouse aims, click or space fires.
*/
import { mountStick, mountTouchToggle } from '../joystick.js';

const W = 1600;
const H = 900;
// Verger inks, in step with duo.css: raspberry then leaf.
const INK = ['#f0426b', '#4fbf6a'];
const SKY = '#0f1813';
const STAR = '#8fae97';
const SPARK = '#f2c94c';
const ROCK = '#2c4636';
const ROCK_HI = '#3d6049';
const SLAB = '#243a2c';
const SLAB_HI = '#436b51';
const PX = 4; // world units per drawn "pixel" — keeps art on a coarse grid

const BOON_COLOR = '#f2c94c';
const CURSE_COLOR = '#b06cf0';
const MYSTERY_COLOR = '#9ad7ff';
const CURSE_KEYS = ['reverse', 'slow', 'jam', 'heavy', 'leak', 'smoke'];
const GLYPH = {
  shield: 'S', rapid: 'R', spread: 'W', boost: '>', heal: '+',
  reverse: '~', slow: 'Z', jam: 'X', heavy: '#', leak: '%', smoke: '&',
};
const LABEL = {
  shield: 'Bouclier', rapid: 'Tir rapide', spread: 'Triple tir', boost: 'Turbo',
  heal: 'Réparation', reverse: 'Commandes inversées', slow: 'Moteur lourd',
  jam: 'Canon enrayé', heavy: 'Gouvernes lourdes', leak: 'Fuite de carburant',
  smoke: 'Cockpit enfumé',
};

const lerp = (a, b, t) => a + (b - a) * t;
// The world wraps, so interpolation must take the short way round.
const lerpWrap = (a, b, t, size) => {
  let d = b - a;
  if (d > size / 2) d -= size;
  if (d < -size / 2) d += size;
  return (a + d * t + size) % size;
};
const wrapDelta = (d, size) => {
  if (d > size / 2) return d - size;
  if (d < -size / 2) return d + size;
  return d;
};
const shortestArc = (from, to) => {
  let d = (to - from) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return d;
};
const snap = (v) => Math.round(v / PX) * PX;

export function mountSkyDuel({ canvas, matchId, you, veil, hud, pads, fullscreen, rotate, touchToggle }) {
  const ctx = canvas.getContext('2d');

  /* --- overlay ---------------------------------------------------------- */
  function showVeil(title, detail) {
    if (!veil) return;
    veil.hidden = false;
    veil.innerHTML = '';
    const strong = document.createElement('strong');
    strong.textContent = title;
    const p = document.createElement('p');
    p.className = 'muted';
    p.style.margin = '0';
    p.textContent = detail;
    veil.append(strong, p);
  }
  const hideVeil = () => {
    if (!veil) return;
    veil.hidden = true;
    veil.classList.remove('is-count');
  };

  /** The standing start. The number comes from the server, once a second, so
   *  both screens say the same thing at the same moment — a countdown each
   *  browser ran for itself would drift apart before it reached one. */
  function showCount(left) {
    showVeil(left > 0 ? String(left) : 'PARTEZ\u00a0!', left > 0 ? 'Prêts\u00a0?' : '');
    veil?.classList.add('is-count');
  }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const stars = Array.from({ length: 120 }, () => ({
    x: Math.random() * W, y: Math.random() * H,
    r: (Math.random() < 0.5 ? 1 : 2) * PX, depth: Math.random() * 0.7 + 0.3,
  }));
  const trails = new Map();
  const particles = [];

  let prev = null;
  let next = null;
  let prevAt = 0;
  let nextAt = 0;
  //  What goes on the wire. The gun is bolted to the nose, so there is no aim:
  //  turning to face someone *is* aiming.
  const input = { turn: 0, thrust: 0, firing: false };
  //  Two sources, combined once per send. Letting the keyboard and the pads both
  //  write `input` directly is how a released stick leaves the plane turning
  //  forever: the stick stops reporting, nothing zeroes what it last wrote, and
  //  the plane circles until you touch it again.
  const key = { turn: 0, thrust: 0, fire: false };
  const pad = { turn: 0, thrust: 0, fire: false };
  const keys = new Set();
  //  Touch steering: a heading to fly toward, plus how hard.
  const fly = { active: false, angle: 0, power: 0 };
  //  Where my plane was drawn last frame, so mouse aim has something to aim from.
  let myView = { x: W / 2, y: H / 2 };

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  /* --- full screen & orientation ---------------------------------------- */
  // The sky is 16:9. On a phone held upright it would be a postage stamp, so
  // the page asks for landscape and offers real full screen.
  //
  // The *document* goes full screen, not the canvas: full-screening one element
  // hides everything else in the page, which would take the floating chat away
  // mid-duel. `body.is-immersive` then does the getting-out-of-the-way in CSS.
  const target = document.documentElement;
  function toggleFullscreen() {
    if (document.fullscreenElement) {
      document.exitFullscreen?.();
      return;
    }
    const request = target.requestFullscreen || target.webkitRequestFullscreen;
    request?.call(target).then(() => {
      // Only Android honours this; iOS Safari ignores it and the rotate
      // prompt below is what covers that case.
      screen.orientation?.lock?.('landscape').catch(() => {});
    }).catch(() => {});
  }
  fullscreen?.addEventListener('click', toggleFullscreen);
  document.addEventListener('fullscreenchange', () => {
    document.body.classList.toggle('is-immersive', Boolean(document.fullscreenElement));
    if (fullscreen) {
      fullscreen.textContent = document.fullscreenElement ? 'Quitter' : 'Plein écran';
    }
    resize();
  });

  function checkOrientation() {
    if (!rotate) return;
    // Portrait *and* a phone: a narrow desktop window is not asked to rotate.
    rotate.hidden = !(touch && window.innerHeight > window.innerWidth);
  }
  window.addEventListener('resize', checkOrientation);
  window.addEventListener('orientationchange', checkOrientation);
  checkOrientation();

  /* --- socket ----------------------------------------------------------- */
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/arena/${matchId}/`);
  ws.addEventListener('open', () => showVeil('Connexion au ciel…', 'Un instant.'));
  ws.addEventListener('close', () =>
    showVeil('Connexion perdue', 'Recharge la page pour revenir dans le ciel.'));

  ws.addEventListener('message', (event) => {
    const frame = JSON.parse(event.data);
    if (frame.type === 'arena.countdown') {
      showCount(frame.payload?.in ?? 0);
      return;
    }
    if (frame.type === 'arena.waiting') {
      showVeil(
        frame.payload?.reason === 'partner_left' ? 'Ton duo a quitté le ciel' : 'En attente de ton duo',
        'Le duel démarre tout seul dès que vous êtes deux.',
      );
      return;
    }
    if (frame.type === 'arena.result') {
      const winner = frame.payload?.winner;
      showVeil(
        winner == null ? 'Égalité !' : (winner === you ? 'Tu gagnes le duel ✦' : 'Ton duo gagne le duel'),
        'Plus de vies : la partie est terminée.',
      );
      return;
    }
    if (frame.type !== 'arena.tick') return;
    hideVeil();
    prev = next || frame.payload;
    next = frame.payload;
    prevAt = nextAt || performance.now();
    nextAt = performance.now();
    frame.payload.events?.forEach(handleEvent);
    renderHud(frame.payload);
  });

  function burst(x, y, count, speed, life, color) {
    for (let i = 0; i < count; i += 1) {
      const angle = Math.random() * Math.PI * 2;
      const s = speed * Math.random();
      particles.push({
        x, y, vx: Math.cos(angle) * s, vy: Math.sin(angle) * s,
        life, max: life, color,
      });
    }
  }

  function handleEvent(event) {
    switch (event.t) {
      case 'down': burst(event.x, event.y, 46, 260, 1.1, SPARK); break;
      case 'hit': burst(event.x, event.y, 10, 90, 0.4, SPARK); break;
      case 'scrape': burst(event.x, event.y, 12, 120, 0.5, ROCK_HI); break;
      case 'spark': burst(event.x, event.y, 4, 70, 0.25, STAR); break;
      case 'shield_break': burst(event.x, event.y, 24, 170, 0.6, MYSTERY_COLOR); break;
      case 'pickup':
        burst(event.x, event.y, 18, 150, 0.6, event.curse ? CURSE_COLOR : BOON_COLOR);
        if (event.pid === you) {
          flashBanner(
            event.mystery ? `Boîte : ${LABEL[event.k] || event.k}` : (LABEL[event.k] || event.k),
            event.curse,
          );
        }
        break;
      default: break;
    }
  }

  let bannerText = '';
  let bannerUntil = 0;
  let bannerCurse = false;
  function flashBanner(text, curse) {
    bannerText = text;
    bannerCurse = Boolean(curse);
    bannerUntil = performance.now() + 1600;
  }

  /* --- keyboard + mouse (laptop) ---------------------------------------- */
  const KEYMAP = {
    ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right',
    ArrowUp: 'thrust', KeyW: 'thrust', Space: 'fire', KeyJ: 'fire',
  };
  const readKeys = () => {
    key.turn = (keys.has('right') ? 1 : 0) - (keys.has('left') ? 1 : 0);
    key.thrust = keys.has('thrust') ? 1 : 0;
    key.fire = keys.has('fire') || mouseDown;
  };
  window.addEventListener('keydown', (event) => {
    const action = KEYMAP[event.code];
    if (!action) return;
    event.preventDefault();
    keys.add(action);
    readKeys();
  });
  window.addEventListener('keyup', (event) => {
    const action = KEYMAP[event.code];
    if (!action) return;
    keys.delete(action);
    readKeys();
  });

  // A held key whose `keyup` never arrives leaves the plane turning forever —
  // every alt-tab, every notification, every swipe to another app.
  const dropKeys = () => { keys.clear(); mouseDown = false; readKeys(); };
  window.addEventListener('blur', dropKeys);
  document.addEventListener('visibilitychange', () => { if (document.hidden) dropKeys(); });

  // Clicking the sky is a trigger, nothing more. The mouse used to steer the
  // guns independently of the plane, which made a laptop pilot a gun turret and
  // a phone pilot a pilot — two different games at the same table.
  let mouseDown = false;
  canvas.addEventListener('pointerdown', () => { mouseDown = true; readKeys(); });
  window.addEventListener('pointerup', () => { mouseDown = false; readKeys(); });

  /* --- touch: one stick, two buttons ------------------------------------ */
  if (pads) {
    const flyPad = pads.querySelector('[data-stick="fly"]');
    mountStick({
      pad: flyPad,
      knob: flyPad.querySelector('[data-knob]'),
      onChange: (s) => { fly.active = s.active; fly.angle = s.angle; fly.power = s.power; },
    });

    // Held buttons rather than a second stick. The right thumb now presses two
    // things instead of steering a gun that no longer exists.
    const hold = (el, field) => {
      if (!el) return;
      const off = () => { pad[field] = field === 'fire' ? false : 0; };
      el.addEventListener('pointerdown', (e) => {
        e.preventDefault();
        el.setPointerCapture(e.pointerId);
        pad[field] = field === 'fire' ? true : 1;
      });
      el.addEventListener('pointerup', off);
      el.addEventListener('pointercancel', off);
      window.addEventListener('blur', off);
    };
    hold(pads.querySelector('[data-button="fire"]'), 'fire');
    hold(pads.querySelector('[data-button="thrust"]'), 'thrust');

    mountTouchToggle({ button: touchToggle, apply: (on) => { pads.hidden = !on; } });
  }

  /** Turn the "fly this way" stick into the turn the server expects.
   *
   *  Zeroes itself when the stick is released — the whole reason `pad` exists
   *  separately from `input`. */
  function applyFly() {
    if (!fly.active || !next) { pad.turn = 0; return; }
    const me = next.planes.find((p) => p.id === you);
    if (!me) { pad.turn = 0; return; }
    const diff = shortestArc(me.a, fly.angle);
    // A dead zone stops the plane wobbling when it is already on heading.
    pad.turn = Math.abs(diff) < 0.12 ? 0 : Math.sign(diff);
  }

  setInterval(() => {
    applyFly();
    // Either source may drive any control, and neither can strand the other.
    input.turn = pad.turn || key.turn;
    input.thrust = Math.max(pad.thrust, key.thrust);
    input.firing = pad.fire || key.fire;
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'arena.input', payload: input }));
    }
  }, 50);

  /* --- HUD -------------------------------------------------------------- */
  function renderHud(state) {
    if (!hud) return;
    hud.innerHTML = '';
    state.planes.forEach((plane, index) => {
      const mine = plane.id === you;
      const side = document.createElement('div');
      side.className = `arena-hud__side${mine ? ' is-me' : ''}`;
      side.style.setProperty('--who', INK[index % INK.length]);

      const lives = document.createElement('span');
      lives.className = 'arena-hud__lives';
      // Pixel hearts: filled for lives left, hollow for the ones spent.
      lives.textContent = '▮'.repeat(plane.lives) + '▯'.repeat(Math.max(0, 3 - plane.lives));
      side.appendChild(lives);

      const bar = document.createElement('span');
      bar.className = 'arena-hud__hp';
      const fill = document.createElement('i');
      fill.style.width = `${Math.max(0, Math.min(100, plane.hp))}%`;
      bar.appendChild(fill);
      side.appendChild(bar);

      // Throttle stamina: a thin second bar under the health, because running
      // out of push is survivable and running out of health is not.
      const stam = document.createElement('span');
      stam.className = 'arena-hud__stamina';
      const stamFill = document.createElement('i');
      stamFill.style.width = `${Math.round((plane.stam ?? 1) * 100)}%`;
      stam.appendChild(stamFill);
      side.appendChild(stam);

      // Rounds left, one pip each — you should be able to count them without
      // reading a number mid-dogfight.
      const ammo = document.createElement('span');
      ammo.className = `arena-hud__ammo${plane.rel > 0 ? ' is-reloading' : ''}`;
      ammo.textContent = plane.rel > 0
        ? 'RECHARGE'
        : '▪'.repeat(plane.ammo) + '▫'.repeat(Math.max(0, (plane.mag || 7) - plane.ammo));
      side.appendChild(ammo);

      const fx = document.createElement('span');
      fx.className = 'arena-hud__fx';
      if (plane.sh) fx.appendChild(badge('shield', false));
      Object.keys(plane.fx || {}).forEach((k) => {
        fx.appendChild(badge(k, CURSE_KEYS.includes(k)));
      });
      side.appendChild(fx);
      hud.appendChild(side);
    });
  }

  function badge(kind, curse) {
    const el = document.createElement('i');
    el.className = `fx-badge${curse ? ' is-curse' : ''}`;
    el.textContent = GLYPH[kind] || '?';
    el.title = LABEL[kind] || kind;
    return el;
  }

  /* --- drawing ---------------------------------------------------------- */
  function drawPlane(plane, ink, shielded) {
    ctx.save();
    ctx.translate(snap(plane.x), snap(plane.y));
    ctx.rotate(plane.a);
    if (shielded) {
      ctx.strokeStyle = MYSTERY_COLOR;
      ctx.lineWidth = PX;
      ctx.beginPath();
      ctx.arc(0, 0, 22, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.fillStyle = ink;
    // Blocky fuselage + wings, drawn from whole pixels only.
    ctx.fillRect(-3 * PX, -PX, 7 * PX, 2 * PX);
    ctx.fillRect(4 * PX, -PX / 2, 2 * PX, PX);
    ctx.fillRect(-PX, -3 * PX, 2 * PX, 6 * PX);
    ctx.fillRect(-3 * PX, -2 * PX, PX, 4 * PX);
    ctx.fillStyle = 'rgba(15,24,19,.85)';
    ctx.fillRect(0, -PX / 2, 2 * PX, PX);
    ctx.restore();
  }

  /** A short barrel on the nose. It used to show a free gun heading; the gun is
   *  bolted to the nose now, so it is simply the muzzle — and it still earns its
   *  place, because "which way am I pointing" is the only question in this game
   *  and a triangle at speed does not always answer it. */
  function drawTurret(x, y, angle, ink) {
    if (angle == null) return;
    ctx.save();
    ctx.translate(snap(x), snap(y));
    ctx.rotate(angle);
    ctx.fillStyle = ink;
    ctx.fillRect(4 * PX, -PX / 2, 4 * PX, PX);
    ctx.restore();
  }

  function drawWalls(walls, blocks) {
    (walls || []).forEach((wall) => {
      ctx.fillStyle = ROCK;
      ctx.beginPath();
      ctx.arc(wall.x, wall.y, wall.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = ROCK_HI;
      ctx.lineWidth = PX;
      ctx.stroke();
    });
    (blocks || []).forEach((block) => {
      const x = snap(block.x - block.w / 2);
      const y = snap(block.y - block.h / 2);
      const w = snap(block.w);
      const h = snap(block.h);
      ctx.fillStyle = SLAB;
      ctx.fillRect(x, y, w, h);
      ctx.strokeStyle = SLAB_HI;
      ctx.lineWidth = PX;
      ctx.strokeRect(x + PX / 2, y + PX / 2, w - PX, h - PX);
      // Rivets, so a slab reads as built rather than as a hole in the canvas.
      ctx.fillStyle = SLAB_HI;
      for (let ry = y + 2 * PX; ry < y + h - PX; ry += 6 * PX) {
        ctx.fillRect(x + 2 * PX, ry, PX, PX);
        ctx.fillRect(x + w - 3 * PX, ry, PX, PX);
      }
    });
  }

  function drawPickups(pickups, now) {
    (pickups || []).forEach((pickup) => {
      const mystery = pickup.mystery;
      const color = mystery ? MYSTERY_COLOR : BOON_COLOR;
      // A slow bob so a pickup reads as an object, not a stain. Driven by the
      // render clock, not a CSS loop.
      const bob = Math.round(Math.sin(now / 300 + pickup.x) * PX);
      const x = snap(pickup.x);
      const y = snap(pickup.y) + bob;
      ctx.fillStyle = 'rgba(15,24,19,.75)';
      ctx.fillRect(x - 5 * PX, y - 5 * PX, 10 * PX, 10 * PX);
      ctx.strokeStyle = color;
      ctx.lineWidth = PX;
      ctx.strokeRect(x - 5 * PX, y - 5 * PX, 10 * PX, 10 * PX);
      if (mystery) {
        // A second ring, so a gamble never looks like a plain crate at speed.
        ctx.strokeRect(x - 7 * PX, y - 7 * PX, 14 * PX, 14 * PX);
      }
      ctx.fillStyle = color;
      ctx.font = `bold ${7 * PX}px "JetBrains Mono", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(mystery ? '?' : (GLYPH[pickup.k] || '?'), x, y + 1);
    });
  }

  /** The `smoke` curse: your own cockpit fogs up. Only ever drawn for the
   *  player who took the box — it is a handicap, not scenery. */
  function drawSmoke(strength) {
    const gradient = ctx.createRadialGradient(W / 2, H / 2, H * 0.18, W / 2, H / 2, H * 0.75);
    gradient.addColorStop(0, 'rgba(20,32,26,0)');
    gradient.addColorStop(1, `rgba(20,32,26,${0.92 * strength})`);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, W, H);
  }

  function draw(now) {
    requestAnimationFrame(draw);
    if (!next) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / W;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, W, H);

    ctx.fillStyle = SKY;
    ctx.fillRect(0, 0, W, H);
    stars.forEach((star) => {
      ctx.globalAlpha = 0.25 + star.depth * 0.5;
      ctx.fillStyle = STAR;
      ctx.fillRect(snap(star.x), snap(star.y), star.r, star.r);
    });
    ctx.globalAlpha = 1;

    drawWalls(next.walls, next.blocks);
    drawPickups(next.pickups, now);

    next.planes.forEach((plane, index) => {
      const before = prev?.planes[index] || plane;
      const view = {
        x: lerpWrap(before.x, plane.x, t, W),
        y: lerpWrap(before.y, plane.y, t, H),
        a: lerp(before.a, plane.a, Math.abs(plane.a - before.a) > Math.PI ? 1 : t),
      };
      const ink = INK[index % INK.length];
      if (plane.id === you) myView = { x: view.x, y: view.y };

      if (plane.alive) {
        const trail = trails.get(plane.id) || [];
        trail.push({ x: view.x, y: view.y });
        if (trail.length > 20) trail.shift();
        trails.set(plane.id, trail);
        ctx.fillStyle = ink;
        trail.forEach((point, i) => {
          if (i === 0) return;
          const p0 = trail[i - 1];
          if (Math.hypot(point.x - p0.x, point.y - p0.y) > 100) return; // wrapped
          ctx.globalAlpha = (i / trail.length) * 0.3;
          ctx.fillRect(snap(point.x), snap(point.y), PX, PX);
        });
        ctx.globalAlpha = 1;
        drawPlane(view, ink, plane.sh);
        if (plane.id === you) drawTurret(view.x, view.y, view.a, ink);
      } else {
        trails.delete(plane.id);
      }
    });

    (next.bullets || []).forEach((bullet) => {
      const index = next.planes.findIndex((p) => p.id === bullet.o);
      ctx.fillStyle = INK[index % INK.length];
      ctx.fillRect(snap(bullet.x) - PX, snap(bullet.y) - PX, 2 * PX, 2 * PX);
    });

    for (let i = particles.length - 1; i >= 0; i -= 1) {
      const particle = particles[i];
      particle.life -= 1 / 60;
      if (particle.life <= 0) { particles.splice(i, 1); continue; }
      particle.x += particle.vx / 60;
      particle.y += particle.vy / 60;
      ctx.globalAlpha = particle.life / particle.max;
      ctx.fillStyle = particle.color || SPARK;
      ctx.fillRect(snap(particle.x), snap(particle.y), PX, PX);
    }
    ctx.globalAlpha = 1;

    const me = next.planes.find((p) => p.id === you);
    const smoke = me?.fx?.smoke;
    if (smoke) drawSmoke(Math.min(1, smoke / 2));

    if (now < bannerUntil) {
      ctx.globalAlpha = Math.min(1, (bannerUntil - now) / 500);
      ctx.fillStyle = bannerCurse ? CURSE_COLOR : BOON_COLOR;
      ctx.font = `bold ${9 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(bannerText.toUpperCase(), W / 2, H * 0.22);
      ctx.globalAlpha = 1;
    }
  }
  requestAnimationFrame(draw);

  return { close: () => ws.close() };
}
