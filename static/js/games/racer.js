/* Course — renderer + input.

   Server-authoritative at 20 snapshots a second, interpolated at display rate,
   drawn on a pixel grid with smoothing off — the same contract as the dogfight.

   Controls:
     · touch  — a stick under the left thumb for the wheel, gas and brake under
                the right. A car needs no aiming, so one stick is enough.
     · keys   — arrows/WASD, space to brake.
*/
import { isTouchDevice, mountStick } from '../joystick.js';

const W = 1600;
const H = 900;
const INK = ['#f0426b', '#4fbf6a'];
const GRASS = '#152219';
const TARMAC = '#2a3b31';
const KERB_A = '#f2ede0';
const KERB_B = '#e03131';
const PAD = '#f2c94c';
const PX = 4;

const lerp = (a, b, t) => a + (b - a) * t;
const snap = (v) => Math.round(v / PX) * PX;

export function mountRacer({ canvas, matchId, you, veil, hud, pads, fullscreen, rotate }) {
  const ctx = canvas.getContext('2d');
  const touch = isTouchDevice();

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
  const input = { steer: 0, throttle: 0, brake: 0 };
  const keys = new Set();
  const particles = [];
  let prev = null;
  let next = null;
  let prevAt = 0;
  let nextAt = 0;
  let banner = '';
  let bannerUntil = 0;

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  /* --- full screen & orientation ---------------------------------------- */
  // Same reasoning as the dogfight: the *document* goes full screen, so the
  // floating chat stays reachable mid-race.
  function toggleFullscreen() {
    if (document.fullscreenElement) { document.exitFullscreen?.(); return; }
    const target = document.documentElement;
    const request = target.requestFullscreen || target.webkitRequestFullscreen;
    request?.call(target).then(() => {
      screen.orientation?.lock?.('landscape').catch(() => {});
    }).catch(() => {});
  }
  fullscreen?.addEventListener('click', toggleFullscreen);
  document.addEventListener('fullscreenchange', () => {
    document.body.classList.toggle('is-immersive', Boolean(document.fullscreenElement));
    if (fullscreen) fullscreen.textContent = document.fullscreenElement ? 'Quitter' : 'Plein écran';
    resize();
  });

  function checkOrientation() {
    if (!rotate) return;
    rotate.hidden = !(touch && window.innerHeight > window.innerWidth);
  }
  window.addEventListener('resize', checkOrientation);
  window.addEventListener('orientationchange', checkOrientation);
  checkOrientation();

  /* --- socket ----------------------------------------------------------- */
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/race/${matchId}/`);
  ws.addEventListener('open', () => showVeil('Sur la grille…', 'Un instant.'));
  ws.addEventListener('close', () =>
    showVeil('Connexion perdue', 'Recharge la page pour revenir sur le circuit.'));

  ws.addEventListener('message', (event) => {
    const frame = JSON.parse(event.data);
    if (frame.type === 'race.waiting') {
      showVeil(
        frame.payload?.reason === 'partner_left' ? 'Ton duo a quitté le circuit' : 'En attente de ton duo',
        'La course démarre toute seule dès que vous êtes deux.',
      );
      return;
    }
    if (frame.type === 'race.result') {
      const winner = frame.payload?.winner;
      showVeil(
        winner == null ? 'Égalité !' : (winner === you ? 'Tu gagnes la course ✦' : 'Ton duo gagne la course'),
        'Drapeau à damier.',
      );
      return;
    }
    if (frame.type !== 'race.tick') return;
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
      particles.push({ x, y, vx: Math.cos(angle) * s, vy: Math.sin(angle) * s, life, max: life, color });
    }
  }

  function handleEvent(event) {
    if (event.t === 'boost') {
      burst(event.x, event.y, 16, 150, 0.5, PAD);
      if (event.pid === you) flash('TURBO');
    } else if (event.t === 'bump') {
      burst(event.x, event.y, 10, 110, 0.4, KERB_A);
    } else if (event.t === 'lap' && event.pid === you) {
      flash(`TOUR ${event.lap} · ${event.split}s`);
    }
  }

  function flash(text) {
    banner = text;
    bannerUntil = performance.now() + 1500;
  }

  /* --- keyboard --------------------------------------------------------- */
  const KEYMAP = {
    ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right',
    ArrowUp: 'gas', KeyW: 'gas', ArrowDown: 'brake', KeyS: 'brake', Space: 'brake',
  };
  const readKeys = () => {
    input.steer = (keys.has('right') ? 1 : 0) - (keys.has('left') ? 1 : 0);
    input.throttle = keys.has('gas') ? 1 : 0;
    input.brake = keys.has('brake') ? 1 : 0;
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

  /* --- touch: a wheel and two pedals ------------------------------------ */
  if (pads && touch) {
    pads.hidden = false;
    const wheel = pads.querySelector('[data-stick="wheel"]');
    mountStick({
      pad: wheel,
      knob: wheel.querySelector('[data-knob]'),
      // Only the horizontal axis matters: this is a steering wheel, not a
      // direction pad. Pushing up and down does nothing, deliberately.
      onChange: (s) => {
        const rect = wheel.getBoundingClientRect();
        input.steer = s.active ? Math.max(-1, Math.min(1, s.dx / (rect.width / 2))) : 0;
      },
    });

    const hold = (el, key, value) => {
      const on = () => { input[key] = value; };
      const off = () => { input[key] = 0; };
      el.addEventListener('pointerdown', (e) => { e.preventDefault(); el.setPointerCapture(e.pointerId); on(); });
      el.addEventListener('pointerup', off);
      el.addEventListener('pointercancel', off);
      el.addEventListener('pointerleave', off);
    };
    hold(pads.querySelector('[data-pedal="gas"]'), 'throttle', 1);
    hold(pads.querySelector('[data-pedal="brake"]'), 'brake', 1);
  }

  setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'race.input', payload: input }));
    }
  }, 50);

  /* --- HUD -------------------------------------------------------------- */
  function renderHud(state) {
    if (!hud) return;
    const leader = [...state.cars].sort((a, b) => b.pos - a.pos)[0];
    hud.innerHTML = '';
    state.cars.forEach((car, index) => {
      const side = document.createElement('div');
      side.className = `arena-hud__side${car.id === you ? ' is-me' : ''}`;
      side.style.setProperty('--who', INK[index % INK.length]);

      const laps = document.createElement('span');
      laps.className = 'arena-hud__lives';
      laps.textContent = `TOUR ${Math.min(car.lap + 1, state.laps)}/${state.laps}`;
      side.appendChild(laps);

      const meta = document.createElement('span');
      meta.className = 'muted mono';
      meta.style.fontSize = '.7rem';
      const tags = [`${car.sp} km/h`];
      if (car.best) tags.push(`meilleur ${car.best}s`);
      if (car.id === leader.id) tags.push('en tête');
      if (car.off) tags.push('hors piste');
      if (car.boost > 0) tags.push('turbo');
      meta.textContent = tags.join(' · ');
      side.appendChild(meta);
      hud.appendChild(side);
    });
  }

  /* --- drawing ---------------------------------------------------------- */
  function drawTrack(state) {
    ctx.fillStyle = GRASS;
    ctx.fillRect(0, 0, W, H);

    // The tarmac is the centre line drawn as one very thick stroke — the same
    // definition the server uses for "on the track", so what you see is
    // exactly what the simulation checks.
    const line = state.line;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.strokeStyle = TARMAC;
    ctx.lineWidth = state.half * 2;
    ctx.beginPath();
    ctx.moveTo(line[0][0], line[0][1]);
    line.slice(1).forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.closePath();
    ctx.stroke();

    // Kerb dashes along the edge, alternating, so speed is readable.
    line.forEach(([x, y], index) => {
      ctx.fillStyle = index % 2 ? KERB_A : KERB_B;
      ctx.fillRect(snap(x) - PX, snap(y) - PX, 2 * PX, 2 * PX);
    });

    // Start line: a checkered bar laid *across* the track, so it has to be
    // rotated to the track's heading — drawn axis-aligned it would run parallel
    // to the racing line anywhere the circuit is not horizontal.
    const [sx, sy] = state.checkpoints[0];
    const [nx, ny] = line[1];
    ctx.save();
    ctx.translate(sx, sy);
    ctx.rotate(Math.atan2(ny - sy, nx - sx));
    const squares = Math.ceil(state.half / (5 * PX));
    for (let i = -squares; i < squares; i += 1) {
      ctx.fillStyle = i % 2 ? KERB_A : '#111a15';
      ctx.fillRect(-4 * PX, i * 5 * PX, 8 * PX, 5 * PX);
    }
    ctx.restore();

    state.pads.forEach(([x, y]) => {
      ctx.fillStyle = PAD;
      ctx.fillRect(snap(x - 6 * PX), snap(y - 3 * PX), 12 * PX, 6 * PX);
      ctx.fillStyle = GRASS;
      ctx.fillRect(snap(x - 2 * PX), snap(y - PX), 4 * PX, 2 * PX);
    });
  }

  function drawCar(car, ink, boosting) {
    ctx.save();
    ctx.translate(snap(car.x), snap(car.y));
    ctx.rotate(car.a);
    if (boosting) {
      ctx.fillStyle = PAD;
      ctx.fillRect(-6 * PX, -PX, 2 * PX, 2 * PX);
    }
    ctx.fillStyle = ink;
    ctx.fillRect(-4 * PX, -2 * PX, 8 * PX, 4 * PX);   // body
    ctx.fillStyle = '#0f1813';
    ctx.fillRect(-PX, -2 * PX, 3 * PX, 4 * PX);        // cockpit
    ctx.fillStyle = ink;
    ctx.fillRect(3 * PX, -3 * PX, 2 * PX, PX);         // front wing
    ctx.fillRect(3 * PX, 2 * PX, 2 * PX, PX);
    ctx.restore();
  }

  function draw(now) {
    requestAnimationFrame(draw);
    if (!next) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / W;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;
    drawTrack(next);

    next.cars.forEach((car, index) => {
      const before = prev?.cars[index] || car;
      const view = {
        x: lerp(before.x, car.x, t),
        y: lerp(before.y, car.y, t),
        // A car never wraps, so a plain angle lerp is safe except across ±π.
        a: Math.abs(car.a - before.a) > Math.PI ? car.a : lerp(before.a, car.a, t),
      };
      drawCar(view, INK[index % INK.length], car.boost > 0);
    });

    for (let i = particles.length - 1; i >= 0; i -= 1) {
      const particle = particles[i];
      particle.life -= 1 / 60;
      if (particle.life <= 0) { particles.splice(i, 1); continue; }
      particle.x += particle.vx / 60;
      particle.y += particle.vy / 60;
      ctx.globalAlpha = particle.life / particle.max;
      ctx.fillStyle = particle.color;
      ctx.fillRect(snap(particle.x), snap(particle.y), PX, PX);
    }
    ctx.globalAlpha = 1;

    if (now < bannerUntil) {
      ctx.globalAlpha = Math.min(1, (bannerUntil - now) / 400);
      ctx.fillStyle = PAD;
      ctx.font = `bold ${9 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(banner, W / 2, H * 0.2);
      ctx.globalAlpha = 1;
    }
  }
  requestAnimationFrame(draw);

  return { close: () => ws.close() };
}
