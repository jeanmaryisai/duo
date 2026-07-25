/* Duel aérien — renderer + input.

   The server owns the truth at 20 snapshots a second; the canvas runs at
   display rate and interpolates between the last two, so nothing teleports or
   strobes. Everything is drawn on a pixel grid with smoothing off: chunky
   sprites, hard edges, no anti-aliased gradients.

   Controls are deliberately different per device, because the two of you are
   usually on phones:
     · touch  — a thumb stick you *point where you want to fly* (the client
                works out the turn direction from your plane's heading) plus a
                fire button under the other thumb.
     · keys   — arrows/WASD to turn, up to thrust, space to fire.
*/
const W = 1600;
const H = 900;
// Verger inks, in step with duo.css: raspberry then leaf.
const INK = ['#f0426b', '#4fbf6a'];
const SKY = '#0f1813';
const STAR = '#8fae97';
const SPARK = '#f2c94c';
const ROCK = '#2c4636';
const ROCK_HI = '#3d6049';
const PX = 4; // world units per drawn "pixel" — keeps art on a coarse grid

const BOON_COLOR = '#f2c94c';
const CURSE_COLOR = '#b06cf0';
const GLYPH = {
  shield: 'S', rapid: 'R', spread: 'W', boost: '>', heal: '+',
  reverse: '~', slow: 'Z', jam: 'X',
};
const LABEL = {
  shield: 'Bouclier', rapid: 'Tir rapide', spread: 'Triple tir', boost: 'Turbo',
  heal: 'Réparation', reverse: 'Commandes inversées', slow: 'Moteur lourd', jam: 'Canon enrayé',
};

const lerp = (a, b, t) => a + (b - a) * t;
// The world wraps, so interpolation must take the short way round.
const lerpWrap = (a, b, t, size) => {
  let d = b - a;
  if (d > size / 2) d -= size;
  if (d < -size / 2) d += size;
  return (a + d * t + size) % size;
};
const shortestArc = (from, to) => {
  let d = (to - from) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return d;
};
const snap = (v) => Math.round(v / PX) * PX;

export function mountSkyDuel({ canvas, matchId, you, veil, hud, stick }) {
  const ctx = canvas.getContext('2d');
  const touch = matchMedia('(hover: none), (pointer: coarse)').matches;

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
  const hideVeil = () => { if (veil) veil.hidden = true; };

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
  const input = { turn: 0, thrust: 0, firing: false };
  const keys = new Set();
  //  Touch steering: a heading to fly toward, plus how hard.
  const aim = { active: false, angle: 0, power: 0 };

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  /* --- socket ----------------------------------------------------------- */
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/arena/${matchId}/`);
  ws.addEventListener('open', () => showVeil('Connexion au ciel…', 'Un instant.'));
  ws.addEventListener('close', () =>
    showVeil('Connexion perdue', 'Recharge la page pour revenir dans le ciel.'));

  ws.addEventListener('message', (event) => {
    const frame = JSON.parse(event.data);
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
      case 'shield_break': burst(event.x, event.y, 24, 170, 0.6, '#9ad7ff'); break;
      case 'pickup':
        burst(event.x, event.y, 18, 150, 0.6, event.curse ? CURSE_COLOR : BOON_COLOR);
        if (event.pid === you) flashBanner(LABEL[event.k] || event.k, event.curse);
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
    bannerUntil = performance.now() + 1400;
  }

  /* --- keyboard --------------------------------------------------------- */
  const KEYMAP = {
    ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right',
    ArrowUp: 'thrust', KeyW: 'thrust', Space: 'fire', KeyJ: 'fire',
  };
  const readKeys = () => {
    input.turn = (keys.has('right') ? 1 : 0) - (keys.has('left') ? 1 : 0);
    input.thrust = keys.has('thrust') ? 1 : 0;
    input.firing = keys.has('fire');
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

  /* --- touch: thumb stick + fire --------------------------------------- */
  if (stick && touch) {
    stick.hidden = false;
    const pad = stick.querySelector('[data-stick-pad]');
    const knob = stick.querySelector('[data-stick-knob]');
    const fire = stick.querySelector('[data-stick-fire]');

    const place = (event) => {
      const rect = pad.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const t = event.touches ? event.touches[0] : event;
      let dx = t.clientX - cx;
      let dy = t.clientY - cy;
      const max = rect.width / 2;
      const dist = Math.hypot(dx, dy);
      if (dist > max) { dx *= max / dist; dy *= max / dist; }
      aim.active = true;
      aim.angle = Math.atan2(dy, dx);
      aim.power = Math.min(1, dist / max);
      if (knob) knob.style.transform = `translate(${dx.toFixed(0)}px, ${dy.toFixed(0)}px)`;
    };
    const release = () => {
      aim.active = false;
      aim.power = 0;
      if (knob) knob.style.transform = 'translate(0px, 0px)';
    };
    pad.addEventListener('pointerdown', (e) => { pad.setPointerCapture(e.pointerId); place(e); });
    pad.addEventListener('pointermove', (e) => { if (aim.active) place(e); });
    pad.addEventListener('pointerup', release);
    pad.addEventListener('pointercancel', release);

    const setFire = (on) => { input.firing = on; };
    fire.addEventListener('pointerdown', () => setFire(true));
    fire.addEventListener('pointerup', () => setFire(false));
    fire.addEventListener('pointercancel', () => setFire(false));
    fire.addEventListener('pointerleave', () => setFire(false));
  }

  /** Turn the "fly this way" stick into the turn/thrust the server expects. */
  function applyAim() {
    if (!aim.active || !next) return;
    const me = next.planes.find((p) => p.id === you);
    if (!me) return;
    const diff = shortestArc(me.a, aim.angle);
    // A dead zone stops the plane wobbling when it is already on heading.
    input.turn = Math.abs(diff) < 0.12 ? 0 : Math.sign(diff);
    input.thrust = aim.power;
  }

  setInterval(() => {
    applyAim();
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

      const fx = document.createElement('span');
      fx.className = 'arena-hud__fx';
      if (plane.sh) fx.appendChild(badge('shield', false));
      Object.keys(plane.fx || {}).forEach((k) => {
        fx.appendChild(badge(k, ['reverse', 'slow', 'jam'].includes(k)));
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
      ctx.strokeStyle = '#9ad7ff';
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

  function drawWalls(walls) {
    (walls || []).forEach((wall) => {
      ctx.fillStyle = ROCK;
      ctx.beginPath();
      ctx.arc(wall.x, wall.y, wall.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = ROCK_HI;
      ctx.lineWidth = PX;
      ctx.stroke();
    });
  }

  function drawPickups(pickups, now) {
    (pickups || []).forEach((pickup) => {
      const curse = pickup.curse;
      const color = curse ? CURSE_COLOR : BOON_COLOR;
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
      ctx.fillStyle = color;
      ctx.font = `bold ${7 * PX}px "JetBrains Mono", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(GLYPH[pickup.k] || '?', x, y + 1);
    });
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

    drawWalls(next.walls);
    drawPickups(next.pickups, now);

    next.planes.forEach((plane, index) => {
      const before = prev?.planes[index] || plane;
      const view = {
        x: lerpWrap(before.x, plane.x, t, W),
        y: lerpWrap(before.y, plane.y, t, H),
        a: lerp(before.a, plane.a, Math.abs(plane.a - before.a) > Math.PI ? 1 : t),
      };
      const ink = INK[index % INK.length];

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

    if (now < bannerUntil) {
      ctx.globalAlpha = Math.min(1, (bannerUntil - now) / 500);
      ctx.fillStyle = bannerCurse ? CURSE_COLOR : BOON_COLOR;
      ctx.font = `bold ${11 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(bannerText.toUpperCase(), W / 2, H * 0.22);
      ctx.globalAlpha = 1;
    }
  }
  requestAnimationFrame(draw);

  return { close: () => ws.close() };
}
