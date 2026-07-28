/* Course — renderer + input.

   Server-authoritative at 20 snapshots a second, interpolated at display rate,
   drawn on a pixel grid with smoothing off — the same contract as the dogfight.

   Controls:
     · touch  — a stick under the left thumb for the wheel, gas and brake under
                the right. A car needs no aiming, so one stick is enough.
     · keys   — arrows/WASD, space to brake.
*/
import { mountStick, mountTouchToggle } from '../joystick.js';

const W = 1600;
const H = 900;
const INK = ['#f0426b', '#4fbf6a'];
const C = {
  grass: '#14251a', grassHi: '#1c3122', grassLo: '#0e1a12',
  gravel: '#5b5240', gravelHi: '#7a6e55',
  // Asphalt is deliberately a *grey*, not a darker green: on a green infield a
  // green-tinted track had almost no edge, and the edge of the track is the one
  // thing a driver has to be able to see without thinking.
  tarmac: '#414a45', tarmacLo: '#333b37', racingLine: '#4e5852',
  edge: '#f2ede0',
  kerbA: '#f2ede0', kerbB: '#e03131',
  pad: '#f2c94c', padHi: '#ffe9a6',
  steel: '#8d9c92', steelLo: '#4e5a52',
  rubber: '#141c17',
  glass: '#0f1813',
  flame: '#ff9f43',
  shadow: 'rgba(4,10,7,.45)',
};
const PAD = C.pad;
const KERB_A = C.kerbA;
const PX = 4;

const lerp = (a, b, t) => a + (b - a) * t;
const snap = (v) => Math.round(v / PX) * PX;

/** The inward normal at point `i` of a closed polyline. */
function normalAt(line, i) {
  const a = line[(i - 1 + line.length) % line.length];
  const b = line[(i + 1) % line.length];
  const tx = b[0] - a[0];
  const ty = b[1] - a[1];
  const len = Math.hypot(tx, ty) || 1;
  return [-ty / len, tx / len];
}

/** Walk a closed polyline and emit `{x, y, nx, ny}` every `step` units.
 *
 *  The circuit the server sends is a **coarse** ring — two dozen points for the
 *  whole lap. Anything drawn once per point (kerbs, edge lines, gravel) came out
 *  as two dozen scattered dots instead of a continuous edge, so everything with
 *  a rhythm to it is laid out along this instead.
 */
function densify(line, step) {
  const out = [];
  for (let i = 0; i < line.length; i += 1) {
    const a = line[i];
    const b = line[(i + 1) % line.length];
    const [anx, any] = normalAt(line, i);
    const [bnx, bny] = normalAt(line, (i + 1) % line.length);
    const span = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const n = Math.max(1, Math.round(span / step));
    for (let k = 0; k < n; k += 1) {
      const t = k / n;
      // Normals lerped across the segment, then renormalised, so the kerb hugs
      // the corner instead of stepping at each vertex.
      let nx = anx + (bnx - anx) * t;
      let ny = any + (bny - any) * t;
      const len = Math.hypot(nx, ny) || 1;
      nx /= len; ny /= len;
      out.push({ x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, nx, ny });
    }
  }
  return out;
}

export function mountRacer({ canvas, matchId, you, veil, hud, pads, fullscreen, rotate, touchToggle }) {
  const ctx = canvas.getContext('2d');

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
  const input = { steer: 0, brake: 0 };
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
    if (frame.type === 'race.countdown') {
      showCount(frame.payload?.in ?? 0);
      return;
    }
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
    } else if (event.t === 'oil') {
      burst(event.x, event.y, 12, 90, 0.55, 'rgba(150,180,255,.85)');
      if (event.pid === you) flash('HUILE');
    } else if (event.t === 'lap' && event.pid === you) {
      flash(`TOUR ${event.lap} · ${event.split}s`);
    }
  }

  function flash(text) {
    banner = text;
    bannerUntil = performance.now() + 1500;
  }

  /* --- keyboard --------------------------------------------------------- */
  //  Two controls, because the car accelerates on its own: point it, and slow
  //  it down. There is nothing to hold to go.
  const KEYMAP = {
    ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right',
    ArrowDown: 'brake', KeyS: 'brake', Space: 'brake',
  };
  const readKeys = () => {
    input.steer = (keys.has('right') ? 1 : 0) - (keys.has('left') ? 1 : 0);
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

  // A held key whose `keyup` never arrives leaves the car turning forever.
  // That is what happens on every alt-tab, every notification, every swipe to
  // another app: the browser stops delivering key events and the last `keydown`
  // is the last thing the car heard.
  const dropKeys = () => { keys.clear(); readKeys(); };
  window.addEventListener('blur', dropKeys);
  document.addEventListener('visibilitychange', () => { if (document.hidden) dropKeys(); });

  /* --- touch: a wheel and one pedal ------------------------------------- */
  if (pads) {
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

    const hold = (el, key) => {
      const off = () => { input[key] = 0; };
      el.addEventListener('pointerdown', (e) => {
        e.preventDefault();
        el.setPointerCapture(e.pointerId);
        input[key] = 1;
      });
      el.addEventListener('pointerup', off);
      el.addEventListener('pointercancel', off);
      // NOT `pointerleave`: the pad captures the pointer, so a thumb that slides
      // off the button is still braking on purpose. Releasing there is how a
      // pedal reads as sticky.
      window.addEventListener('blur', off);
    };
    hold(pads.querySelector('[data-pedal="brake"]'), 'brake');

    // Shown by preference, not by detection alone — see `touchControlsOn`.
    mountTouchToggle({ button: touchToggle, apply: (on) => { pads.hidden = !on; } });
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
      // Oil takes your grip, not your speed, so the speed readout says nothing
      // is wrong. This line is the only warning either of you gets.
      if (car.oil) tags.push('huile');
      if (car.boost > 0) tags.push('turbo');
      meta.textContent = tags.join(' · ');
      side.appendChild(meta);
      hud.appendChild(side);
    });
  }

  /* --- the circuit, painted once ----------------------------------------- */
  //  `line`, `checkpoints` and `pads` ride along on every tick but never change
  //  during a race, and the scenery is thousands of blocks of grass and kerbing.
  //  Painted into an offscreen layer once and blitted each frame.
  let ground = null;
  let groundKey = '';

  function buildGround(state) {
    const key = `${state.track}:${state.half}:${state.line.length}:${(state.slicks || []).length}`;
    if (groundKey === key && ground) return;
    groundKey = key;
    ground = document.createElement('canvas');
    ground.width = W;
    ground.height = H;
    const g = ground.getContext('2d');
    g.imageSmoothingEnabled = false;
    const line = state.line;

    // Infield: mown stripes, then tufts scattered on top. The stripes are what
    // make speed readable in the corners, where the track fills the screen and
    // there is nothing else passing by.
    g.fillStyle = C.grass;
    g.fillRect(0, 0, W, H);
    for (let x = 0; x < W; x += 26 * PX) {
      g.fillStyle = C.grassHi;
      g.globalAlpha = 0.5;
      g.fillRect(x, 0, 13 * PX, H);
    }
    g.globalAlpha = 1;
    for (let i = 0; i < 1400; i += 1) {
      const x = (i * 269) % W;
      const y = (i * 733 + (i % 7) * 91) % H;
      g.fillStyle = i % 3 ? C.grassLo : C.grassHi;
      g.fillRect(snap(x), snap(y), PX, PX);
    }

    // A gravel trap around the whole circuit: the run-off you land in when you
    // miss, drawn a little wider than the track so going off *looks* like going
    // off rather than like driving on green.
    const ribbon = (width, style, alpha = 1) => {
      g.globalAlpha = alpha;
      g.lineJoin = 'round';
      g.lineCap = 'round';
      g.strokeStyle = style;
      g.lineWidth = width;
      g.beginPath();
      g.moveTo(line[0][0], line[0][1]);
      line.slice(1).forEach(([x, y]) => g.lineTo(x, y));
      g.closePath();
      g.stroke();
      g.globalAlpha = 1;
    };
    // One dense sample every 6 units, shared by the gravel, the kerbs, the edge
    // lines and the asphalt patchwork.
    const ring = densify(line, 6);

    ribbon(state.half * 2 + 22 * PX, C.gravel);
    ring.forEach((p, i) => {
      [1, -1].forEach((side) => {
        const d = state.half + (2 + ((i * 37) % 9)) * PX;
        g.fillStyle = i % 3 ? C.gravelHi : C.gravel;
        g.fillRect(snap(p.x + p.nx * d * side), snap(p.y + p.ny * d * side), PX, PX);
      });
    });

    // The tarmac is the centre line drawn as one very thick stroke — the same
    // definition the server uses for "on the track", so what you see is exactly
    // what the simulation checks. Then a worn racing line down the middle.
    ribbon(state.half * 2, C.tarmacLo);
    ribbon(state.half * 2 - 3 * PX, C.tarmac);
    ribbon(state.half * 0.55, C.racingLine, 0.6);
    // Patchwork in the asphalt, so it is not a flat slab of colour.
    g.globalAlpha = 0.45;
    ring.forEach((p, i) => {
      for (let k = 0; k < 3; k += 1) {
        const d = ((((i * 53 + k * 191) % 100) / 100) - 0.5) * 2 * (state.half - 4 * PX);
        g.fillStyle = (i + k) % 2 ? C.tarmacLo : C.racingLine;
        g.fillRect(snap(p.x + p.nx * d), snap(p.y + p.ny * d), PX, PX);
      }
    });
    g.globalAlpha = 1;

    // Kerbs on the **edges**, offset out along each normal, with a white edge
    // line just inside them. Red and white in runs, which is what a kerb
    // actually looks like and what makes the rhythm of a corner readable at
    // speed — the one cue that tells you how fast you are going.
    ring.forEach((p, i) => {
      const band = Math.floor(i / 5) % 2;
      [1, -1].forEach((side) => {
        g.fillStyle = band ? C.kerbA : C.kerbB;
        g.fillRect(snap(p.x + p.nx * state.half * side) - PX,
                   snap(p.y + p.ny * state.half * side) - PX, 3 * PX, 3 * PX);
        g.fillStyle = 'rgba(242,237,224,.45)';
        g.fillRect(snap(p.x + p.nx * (state.half - 4 * PX) * side),
                   snap(p.y + p.ny * (state.half - 4 * PX) * side), PX, PX);
      });
    });

    // Oil. Painted *before* the pads and after the kerbs, so it reads as
    // something spilt on the road rather than as part of it. Dark and glossy: a
    // ragged blot with a rainbow sheen on top, because the one thing it must not
    // look like is a shadow you can drive through without thinking. Every patch
    // sits to one side of the road on purpose — see `track.Track._slicks`.
    (state.slicks || []).forEach(([x, y, r], index) => {
      for (let dy = -r; dy <= r; dy += PX) {
        // A ragged edge from a cheap deterministic wobble: a perfect circle of
        // oil looks like a target painted on the track.
        const wob = 1 + 0.12 * Math.sin((dy / PX) * 1.7 + index * 2.3);
        const halfW = Math.sqrt(Math.max(0, r * r - dy * dy)) * wob;
        if (halfW < PX / 2) continue;
        // Translucent, not near-black. At 82% opacity this was a hole in the
        // road — the asphalt grain vanished and the eye read a pit rather than
        // a stain, which is a completely different instruction to a driver.
        // Letting the tarmac through is the whole difference.
        g.fillStyle = 'rgba(10,12,18,.5)';
        g.fillRect(snap(x - halfW), snap(y + dy), snap(halfW * 2) || PX, PX);
        // A thinner, warmer film at the very edge, so it feathers out instead
        // of ending on a hard black line.
        g.fillStyle = 'rgba(30,26,20,.28)';
        g.fillRect(snap(x - halfW - PX), snap(y + dy), PX, PX);
        g.fillRect(snap(x + halfW), snap(y + dy), PX, PX);
      }
      // The sheen: streaks of oily colour, dense enough to be the dominant read.
      // This is the part that says "liquid" — without it the patch is just dark.
      for (let i = 0; i < 70; i += 1) {
        const a = i * 2.39996;                      // golden-angle scatter
        const d = r * 0.9 * Math.sqrt(i / 70);
        g.fillStyle = ['rgba(140,180,255,.42)', 'rgba(196,140,255,.36)',
                       'rgba(140,255,220,.30)'][i % 3];
        g.fillRect(snap(x + Math.cos(a + index) * d),
                   snap(y + Math.sin(a + index) * d * 0.85), 2 * PX, PX);
      }
    });

    // Boost pads: a plate with chevrons pointing the way you are meant to cross
    // it, rotated to the track. A pad you can take backwards is a pad that
    // looks like a decoration.
    state.pads.forEach(([x, y]) => {
      let best = 0;
      let bestD = Infinity;
      line.forEach((p, i) => {
        const d = (p[0] - x) ** 2 + (p[1] - y) ** 2;
        if (d < bestD) { bestD = d; best = i; }
      });
      const ahead = line[(best + 1) % line.length];
      const angle = Math.atan2(ahead[1] - line[best][1], ahead[0] - line[best][0]);
      g.save();
      g.translate(snap(x), snap(y));
      g.rotate(angle);
      g.fillStyle = C.shadow;
      g.fillRect(-8 * PX, -5 * PX + PX, 16 * PX, 10 * PX);
      g.fillStyle = C.pad;
      g.fillRect(-8 * PX, -5 * PX, 16 * PX, 10 * PX);
      g.fillStyle = C.padHi;
      g.fillRect(-8 * PX, -5 * PX, 16 * PX, PX);
      g.fillStyle = C.rubber;
      for (let c = 0; c < 3; c += 1) {
        const cx = -6 * PX + c * 5 * PX;
        for (let i = 0; i < 4; i += 1) {
          g.fillRect(cx + i * PX, -4 * PX + i * PX, PX, PX);
          g.fillRect(cx + i * PX, 3 * PX - i * PX, PX, PX);
        }
      }
      g.restore();
    });

    // Start line: a checkered bar laid *across* the track, so it has to be
    // rotated to the track's heading — drawn axis-aligned it would run parallel
    // to the racing line anywhere the circuit is not horizontal. Plus a gantry
    // over it, which is what makes the start read as the start.
    const [sx, sy] = state.checkpoints[0];
    const [nx2, ny2] = line[1];
    g.save();
    g.translate(sx, sy);
    g.rotate(Math.atan2(ny2 - sy, nx2 - sx));
    const squares = Math.ceil(state.half / (5 * PX));
    for (let i = -squares; i < squares; i += 1) {
      for (let j = 0; j < 2; j += 1) {
        g.fillStyle = (i + j) % 2 ? C.kerbA : '#111a15';
        g.fillRect(-4 * PX + j * 4 * PX, i * 5 * PX, 4 * PX, 5 * PX);
      }
    }
    // The gantry: two posts and a beam with three lights.
    [-1, 1].forEach((side) => {
      g.fillStyle = C.steelLo;
      g.fillRect(-2 * PX, side * (state.half + 2 * PX), 4 * PX, side * 8 * PX);
      g.fillStyle = C.steel;
      g.fillRect(-2 * PX, side * (state.half + 2 * PX), 2 * PX, side * 8 * PX);
    });
    g.fillStyle = C.steel;
    g.fillRect(-3 * PX, -state.half - 3 * PX, 2 * PX, (state.half + 3 * PX) * 2);
    [-1, 0, 1].forEach((slot, i) => {
      g.fillStyle = [C.kerbB, C.pad, '#4fbf6a'][i];
      g.fillRect(-3 * PX, slot * 8 * PX - 2 * PX, 2 * PX, 4 * PX);
    });
    g.restore();
  }

  /** A car, from above: shadow, four tyres, a body with a nose and a rear wing,
   *  a cockpit, and flames out the back when the turbo is lit. */
  function drawCar(car, ink, boosting, off, oiled) {
    ctx.save();
    ctx.translate(snap(car.x), snap(car.y));
    ctx.rotate(car.a);

    ctx.fillStyle = C.shadow;
    ctx.fillRect(-5 * PX + PX, -3 * PX + PX, 11 * PX, 6 * PX);

    if (boosting) {
      // Two tongues of flame, flickering on the frame clock.
      const flick = (performance.now() / 60) % 2 < 1 ? 0 : PX;
      ctx.fillStyle = C.flame;
      ctx.fillRect(-7 * PX - flick, -2 * PX, 2 * PX + flick, PX);
      ctx.fillRect(-7 * PX - flick, PX, 2 * PX + flick, PX);
      ctx.fillStyle = C.padHi;
      ctx.fillRect(-6 * PX, -2 * PX, PX, PX);
      ctx.fillRect(-6 * PX, PX, PX, PX);
    }

    // Tyres first, so the body sits over them.
    ctx.fillStyle = C.rubber;
    [[-3, -4], [-3, 3], [3, -4], [3, 3]].forEach(([tx, ty]) => {
      ctx.fillRect(tx * PX, ty * PX, 2 * PX, PX * 1.5);
    });

    ctx.fillStyle = ink;
    ctx.fillRect(-5 * PX, -2 * PX, 10 * PX, 4 * PX);      // body
    ctx.fillRect(5 * PX, -PX, 2 * PX, 2 * PX);            // nose
    ctx.fillRect(-6 * PX, -3 * PX, PX * 1.5, 6 * PX);     // rear wing
    ctx.fillStyle = 'rgba(255,255,255,.22)';
    ctx.fillRect(-5 * PX, -2 * PX, 10 * PX, PX);          // top highlight
    ctx.fillStyle = C.glass;
    ctx.fillRect(-PX, -PX * 1.5, 3 * PX, 3 * PX);         // cockpit
    ctx.fillStyle = ink;
    ctx.fillRect(4 * PX, -3 * PX, 2 * PX, PX);            // front wing
    ctx.fillRect(4 * PX, 2 * PX, 2 * PX, PX);
    ctx.restore();

    if (off) {
      // A puff of dust while a car is off the tarmac, so the penalty is visible
      // on the other person's screen too, not only in your own HUD.
      ctx.fillStyle = C.gravelHi;
      ctx.globalAlpha = 0.5;
      for (let i = 0; i < 4; i += 1) {
        const a = Math.random() * Math.PI * 2;
        ctx.fillRect(snap(car.x + Math.cos(a) * 7 * PX),
                     snap(car.y + Math.sin(a) * 7 * PX), PX, PX);
      }
      ctx.globalAlpha = 1;
    }
    if (oiled) {
      // A ring of oily flecks around a sliding car. Oil costs no speed, so
      // without a mark on the car itself there is nothing on screen to explain
      // why the steering stopped answering.
      ctx.globalAlpha = 0.75;
      for (let i = 0; i < 7; i += 1) {
        const a = (i / 7) * Math.PI * 2 + (car.a || 0);
        ctx.fillStyle = i % 2 ? 'rgba(150,180,255,.9)' : 'rgba(12,14,20,.9)';
        ctx.fillRect(snap(car.x + Math.cos(a) * 9 * PX),
                     snap(car.y + Math.sin(a) * 9 * PX), PX, PX);
      }
      ctx.globalAlpha = 1;
    }
  }

  function draw(now) {
    requestAnimationFrame(draw);
    if (!next) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / W;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;
    buildGround(next);
    ctx.drawImage(ground, 0, 0);

    next.cars.forEach((car, index) => {
      const before = prev?.cars[index] || car;
      const view = {
        x: lerp(before.x, car.x, t),
        y: lerp(before.y, car.y, t),
        // A car never wraps, so a plain angle lerp is safe except across ±π.
        a: Math.abs(car.a - before.a) > Math.PI ? car.a : lerp(before.a, car.a, t),
      };
      drawCar(view, INK[index % INK.length], car.boost > 0, car.off, car.oil);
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
