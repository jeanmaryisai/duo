/* Concours de tirs — renderer + input, seen from behind the shooters.

   Every other canvas in this app is flat: a side-on court, a board from above,
   a circuit from above. This one is the only view with depth in it, so the whole
   file hangs off one function — `project(x, y, z)` — which turns a point in the
   gym into a point on screen. Everything else is ordinary pixel art drawn at
   whatever scale that function hands back.

   Server-authoritative at 20 snapshots a second, interpolated at display rate,
   exactly like the race. The browser sends a drag; it never sends a ball.

   Balls are keyed by **id**, not by index: they appear and vanish constantly, so
   interpolating position `n` against position `n` of the previous snapshot would
   make every ball jump sideways the moment another one landed. */
const INK = ['#f0426b', '#4fbf6a'];
const C = {
  floor: '#7a5433', floorHi: '#8f6640', floorLo: '#5e3f26',
  lane: '#2f5f8a', laneHi: '#3f79ad',
  wall: '#1b2b33', wallHi: '#263b45', wallLo: '#121d23',
  glassPane: '#2e4a52', glassHi: '#456a72',
  board: '#efe7d4', boardHi: '#ffffff', boardLo: '#b3a894',
  rim: '#e8622a', rimHi: '#ff9257', rimLo: '#9c3d13',
  net: 'rgba(242,237,224,.78)',
  ball: '#d9772f', ballHi: '#f0a45f', ballLo: '#8f4715',
  seam: '#3a1e0b',
  skin: '#c98b5e', hair: '#3a2a1e', jersey: '#f2ede0',
  paper: '#f2ede0', gold: '#f2c94c',
  shadow: 'rgba(6,10,14,.42)',
};
const PX = 3;

const snap = (v) => Math.round(v / PX) * PX;
const lerp = (a, b, t) => a + (b - a) * t;

/** A filled circle made of pixel rows. */
function pixelDisc(ctx, cx, cy, r, fill) {
  ctx.fillStyle = fill;
  for (let y = -r; y <= r; y += PX) {
    const half = Math.sqrt(Math.max(0, r * r - y * y));
    if (half < PX / 2) continue;
    ctx.fillRect(snap(cx - half), snap(cy + y), snap(half * 2) || PX, PX);
  }
}

export function mountShootout({ canvas, matchId, you, veil, hud, aimPad, fullscreen }) {
  const ctx = canvas.getContext('2d');

  /* --- the camera -------------------------------------------------------- */
  //  Behind and slightly above the shooters, looking down the court. A pinhole
  //  projection: everything scales by 1/(distance from the eye), which is the
  //  only thing that makes the hoop read as *far away* rather than as small.
  //  **Portrait.** This is the one view in the app that is naturally tall: you
  //  are standing on a floor looking up at a ring. A 16:9 frame spent its width
  //  on empty side wall and squeezed the only two things that matter — the ring
  //  above and the shooters below — into a band in the middle. Held upright, the
  //  same scene fills the phone.
  const W = 900;
  const H = 1500;
  const CAM_Y = 2.05;          // eye height, metres
  //  Well back, with a long lens to match. A camera close behind the shooters
  //  is the "natural" choice and it is wrong: at 3 m back the two of them are
  //  nearly twice the scale of the ring, so they eat the middle of the screen
  //  and the thing you are aiming at is a smudge. Standing off and zooming in
  //  compresses that ratio — the ring gets bigger, the shooters get smaller,
  //  and the court stays readable.
  const CAM_Z = -14.0;
  const FOCAL = 3640;          // pixels per metre at one metre from the eye
  //  Higher up the frame than the middle: everything above it is wall and ring,
  //  everything below is floor and shooters, and there is more floor than wall.
  const HORIZON = H * 0.40;
  const SHOOTER_Z = 0.15;

  function project(x, y, z) {
    const depth = Math.max(0.35, z - CAM_Z);
    const scale = FOCAL / depth;
    return { x: W / 2 + x * scale, y: HORIZON - (y - CAM_Y) * scale, s: scale };
  }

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
  let prev = null;
  let next = null;
  let prevAt = 0;
  let nextAt = 0;
  let banner = '';
  let bannerUntil = 0;
  const puffs = [];
  //: How long each ring has been swishing, so the net can bulge for a moment
  //: after a ball goes through. Keyed by nothing — there is one ring.
  let netUntil = 0;

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  /* --- full screen ------------------------------------------------------- */
  function toggleFullscreen() {
    if (document.fullscreenElement) { document.exitFullscreen?.(); return; }
    const target = document.documentElement;
    const request = target.requestFullscreen || target.webkitRequestFullscreen;
    request?.call(target).catch(() => {});
  }
  fullscreen?.addEventListener('click', toggleFullscreen);
  document.addEventListener('fullscreenchange', () => {
    document.body.classList.toggle('is-immersive', Boolean(document.fullscreenElement));
    if (fullscreen) fullscreen.textContent = document.fullscreenElement ? 'Quitter' : 'Plein écran';
  });

  /* --- socket ------------------------------------------------------------ */
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${scheme}://${location.host}/ws/shootout/${matchId}/`);
  ws.addEventListener('open', () => showVeil('Échauffement…', 'Un instant.'));
  ws.addEventListener('close', () =>
    showVeil('Connexion perdue', 'Recharge la page pour revenir sur le terrain.'));

  ws.addEventListener('message', (event) => {
    const frame = JSON.parse(event.data);
    if (frame.type === 'shootout.countdown') {
      showCount(frame.payload?.in ?? 0);
      return;
    }
    if (frame.type === 'shootout.waiting') {
      showVeil(
        frame.payload?.reason === 'partner_left' ? 'Ton duo a quitté le terrain' : 'En attente de ton duo',
        'Le concours démarre tout seul dès que vous êtes deux.',
      );
      return;
    }
    if (frame.type === 'shootout.result') {
      const winner = frame.payload?.winner;
      showVeil(
        winner == null ? 'Égalité !' : (winner === you ? 'Tu gagnes le concours ✦' : 'Ton duo gagne le concours'),
        'Sirène finale.',
      );
      return;
    }
    if (frame.type !== 'shootout.tick') return;
    hideVeil();
    prev = next || frame.payload;
    next = frame.payload;
    prevAt = nextAt || performance.now();
    nextAt = performance.now();
    frame.payload.events?.forEach(handleEvent);
    renderHud(frame.payload);
  });

  function handleEvent(event) {
    if (event.t === 'made') {
      netUntil = performance.now() + 420;
      if (event.pid === you) flash(event.swish ? 'RIEN QUE LE FILET' : 'DEDANS');
    } else if (event.t === 'rim' || event.t === 'board') {
      puff(event.x, event.y, next?.hoop?.z ?? 4.6, 5, C.rimHi);
    } else if (event.t === 'clack') {
      // The one moment the two of you actually touch each other in this game.
      puff(event.x, event.y, event.z, 9, C.gold);
      flash('CHOC');
    }
  }

  function puff(x, y, z, count, color) {
    for (let i = 0; i < count; i += 1) {
      const a = Math.random() * Math.PI * 2;
      puffs.push({
        x, y, z, color, life: 0.45, max: 0.45,
        vx: Math.cos(a) * 1.2, vy: Math.sin(a) * 1.2,
      });
    }
  }

  function flash(text) {
    banner = text;
    bannerUntil = performance.now() + 1100;
  }

  /* --- aiming ------------------------------------------------------------ */
  //  One drag, two numbers, which is exactly the two degrees of freedom the
  //  shot has: how hard (drag length) and how far to lean (drag sideways).
  const aim = { dragging: false, dx: 0, dy: 0, from: null };
  const surface = aimPad || canvas;
  surface.style.touchAction = 'none';

  const me = () => (next?.players || []).find((p) => p.id === you);

  function reset() {
    aim.dragging = false;
    aim.dx = aim.dy = 0;
    aim.from = null;
  }

  surface.addEventListener('pointerdown', (event) => {
    if (!next || next.over) return;
    event.preventDefault();
    surface.setPointerCapture(event.pointerId);
    aim.dragging = true;
    aim.from = { x: event.clientX, y: event.clientY };
    aim.dx = aim.dy = 0;
  });

  surface.addEventListener('pointermove', (event) => {
    if (!aim.dragging) return;
    aim.dx = event.clientX - aim.from.x;
    aim.dy = event.clientY - aim.from.y;
  });

  //: The drag distance that means "full power". A fraction of the canvas, not a
  //: fixed pixel count, so a phone and a laptop ask for the same *gesture*.
  const reach = () => Math.max(90, surface.getBoundingClientRect().height * 0.42);
  const power = () => Math.min(1, Math.max(0, -aim.dy) / reach());
  //  Sideways is deliberately *less* sensitive than up. Zero lean already points
  //  at the ring, so the whole stick is the fine adjustment either side of it —
  //  and the band that scores is about a fifth of it. A finger needs room to
  //  find a fifth of something.
  const lean = () => Math.max(-1, Math.min(1, aim.dx / (reach() * 1.5)));

  function release() {
    if (!aim.dragging) return;
    const p = power();
    const a = lean();
    reset();
    // A tap is not a shot. Pulling *down* is not a shot either — you shoot by
    // dragging up and away, like flicking a ball out of your hands.
    if (p < 0.06) return;
    ws.send(JSON.stringify({ type: 'shootout.input', payload: { shoot: { aim: a, power: p } } }));
  }
  surface.addEventListener('pointerup', release);
  surface.addEventListener('pointercancel', reset);

  // Keyboard, for a laptop. The arrows *hold* an aim rather than nudging one
  // per press: this is a game about repeating a shot, so the aim you found last
  // time has to still be there when you press space again.
  const keys = new Set();
  let keyPower = 0.5;
  let keyLean = 0.4;
  const KEYS = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Space'];

  window.addEventListener('keydown', (event) => {
    if (KEYS.includes(event.code)) event.preventDefault();
    keys.add(event.code);
    if (event.code === 'Space' && !event.repeat && next && !next.over) {
      ws.send(JSON.stringify({
        type: 'shootout.input',
        payload: { shoot: { aim: keyLean, power: keyPower } },
      }));
    }
  });
  window.addEventListener('keyup', (event) => keys.delete(event.code));
  setInterval(() => {
    if (keys.has('ArrowUp')) keyPower = Math.min(1, keyPower + 0.02);
    if (keys.has('ArrowDown')) keyPower = Math.max(0, keyPower - 0.02);
    if (keys.has('ArrowLeft')) keyLean = Math.max(-1, keyLean - 0.02);
    if (keys.has('ArrowRight')) keyLean = Math.min(1, keyLean + 0.02);
  }, 40);

  /* --- HUD --------------------------------------------------------------- */
  function renderHud(state) {
    if (!hud) return;
    hud.innerHTML = '';

    // Yours on the left, always — the same end of the bar as the end of the
    // court you are shooting from, on both phones.
    const order = [...state.players].sort((a, b) => (a.id === you ? -1 : b.id === you ? 1 : 0));

    const side = (player, index) => {
      const box = document.createElement('div');
      box.className = `table-hud__side${player.id === you ? ' is-me' : ''}`;
      box.style.setProperty('--who', INK[state.players.indexOf(player) % INK.length]);
      const made = document.createElement('strong');
      made.textContent = `${player.made}`;
      const meta = document.createElement('span');
      meta.className = 'muted mono';
      // Compact glyphs rather than words: on a 375-wide phone the spelt-out
      // version wrapped to two lines, and this line has to fit beside a clock.
      const tags = [`${player.shots} tirs`];
      if (player.swishes) tags.push(`✦${player.swishes}`);
      if (player.cool > 0) tags.push('◉');
      meta.textContent = tags.join(' · ');
      box.append(made, meta);
      return box;
    };

    const clock = document.createElement('div');
    clock.className = 'table-hud__clock';
    const left = Math.max(0, Math.ceil(state.left));
    clock.textContent = `${String(Math.floor(left / 60)).padStart(2, '0')}:${String(left % 60).padStart(2, '0')}`;
    clock.classList.toggle('is-urgent', left <= 15);

    hud.append(side(order[0]), clock, side(order[1]));
  }

  /* --- the gym, painted once --------------------------------------------- */
  //  The back wall, the floor and the lane never move, and they are a few
  //  thousand blocks of parquet and brick. Painted into an offscreen layer once
  //  and blitted every frame. Only the hoop, the balls and the shooters move.
  let hall = null;

  function buildHall() {
    if (hall) return;
    hall = document.createElement('canvas');
    hall.width = W;
    hall.height = H;
    const g = hall.getContext('2d');
    g.imageSmoothingEnabled = false;

    // Back wall, above the horizon.
    g.fillStyle = C.wall;
    g.fillRect(0, 0, W, HORIZON + 4 * PX);
    for (let y = 0; y < HORIZON; y += 6 * PX) {
      g.fillStyle = (y / (6 * PX)) % 2 ? C.wallHi : C.wallLo;
      g.globalAlpha = 0.35;
      g.fillRect(0, y, W, PX);
    }
    g.globalAlpha = 1;
    // High windows, because a gym is a room with light in the top of it.
    for (let i = 0; i < 4; i += 1) {
      const x = 70 + i * 210;
      g.fillStyle = C.glassPane;
      g.fillRect(snap(x), snap(H * 0.05), 42 * PX, 20 * PX);
      g.fillStyle = C.glassHi;
      g.fillRect(snap(x), snap(H * 0.05), 42 * PX, PX);
      g.fillRect(snap(x + 20 * PX), snap(H * 0.05), PX, 20 * PX);
    }

    // The floor: parquet boards drawn in perspective. Each board is a strip
    // between two depths, so they get shorter and wider as they come at you —
    // which is the whole reason the room reads as deep.
    //
    // It runs all the way out to 60 m, not to the end of the court. The floor
    // meets the wall *at the horizon*, and a loop that stops at the far baseline
    // leaves a black band there — which reads as a hole in the room rather than
    // as distance. The far rows cost nothing: they are one pixel tall.
    g.fillStyle = C.floorLo;
    g.fillRect(0, snap(HORIZON), W, H - HORIZON);
    for (let z = 60; z > -9.0; z -= 0.28) {
      const near = project(0, 0, z);
      const far = project(0, 0, z + 0.28);
      if (near.y < HORIZON) continue;
      const tone = [C.floor, C.floorHi, C.floorLo][Math.abs(Math.round(z * 4)) % 3];
      g.fillStyle = tone;
      g.fillRect(0, snap(far.y), W, Math.max(PX, snap(near.y - far.y) + PX));
    }
    // Board seams running away from the eye.
    for (let x = -9; x <= 9; x += 0.55) {
      g.fillStyle = 'rgba(60,38,20,.5)';
      for (let z = 24; z > -8.8; z -= 0.18) {
        const p = project(x, 0, z);
        if (p.y < HORIZON + PX) continue;
        g.fillRect(snap(p.x), snap(p.y), PX, PX);
      }
    }

    // The lane, painted on the floor: two rails running to the hoop plus the
    // free-throw line the shooters stand on. It is the only cue that tells you
    // how far away the ring is before you have thrown anything.
    const paint = (x, z0, z1, color) => {
      g.fillStyle = color;
      for (let z = z0; z <= z1; z += 0.08) {
        const p = project(x, 0.002, z);
        if (p.y < HORIZON) continue;
        g.fillRect(snap(p.x), snap(p.y), Math.max(PX, snap(p.s * 0.09)), PX);
      }
    };
    paint(-0.9, -0.4, 5.4, C.lane);
    paint(0.9, -0.4, 5.4, C.lane);
    for (let x = -0.9; x <= 0.9; x += 0.06) paint(x, -0.02, 0.02, C.laneHi);

    // The pole and its base, off to the side of the backboard and standing on
    // the floor: a hoop hanging in mid-air is the fastest way to make a room
    // look like a screensaver.
    const baseZ = 6.4;
    const top = project(0, 3.5, baseZ);
    const foot = project(0, 0, baseZ);
    g.fillStyle = C.wallLo;
    g.fillRect(snap(top.x - top.s * 0.06), snap(top.y),
               Math.max(PX, snap(top.s * 0.12)), snap(foot.y - top.y));
    g.fillStyle = C.wallHi;
    g.fillRect(snap(top.x - top.s * 0.06), snap(top.y), PX, snap(foot.y - top.y));
    const pad = project(0, 0.5, baseZ);
    g.fillStyle = C.wallLo;
    g.fillRect(snap(pad.x - pad.s * 0.5), snap(pad.y),
               Math.max(PX, snap(pad.s)), snap(foot.y - pad.y));
  }

  /* --- moving parts ------------------------------------------------------ */
  function drawBackboard(hoop, court) {
    const z = hoop.z + court.board_dz;
    const left = project(hoop.x - court.board_half, court.board_top, z);
    const right = project(hoop.x + court.board_half, court.board_bottom, z);
    const w = right.x - left.x;
    const h = right.y - left.y;

    ctx.fillStyle = 'rgba(20,28,34,.55)';
    ctx.fillRect(snap(left.x + PX), snap(left.y + PX), snap(w), snap(h));
    ctx.fillStyle = C.board;
    ctx.fillRect(snap(left.x), snap(left.y), snap(w), snap(h));
    ctx.fillStyle = C.boardHi;
    ctx.fillRect(snap(left.x), snap(left.y), snap(w), PX);
    // The inner square, in **world** measurements rather than as a fraction of
    // the board: it is a real 59 × 45 cm rectangle sitting 10 cm above the ring,
    // and placing it by eye put it halfway up the glass where nobody banks off.
    const sqTop = project(hoop.x - 0.295, court.rim_y + 0.55, z);
    const sqBottom = project(hoop.x + 0.295, court.rim_y + 0.10, z);
    ctx.strokeStyle = C.rim;
    ctx.lineWidth = PX;
    ctx.strokeRect(snap(sqTop.x), snap(sqTop.y),
                   snap(sqBottom.x - sqTop.x), snap(sqBottom.y - sqTop.y));
    ctx.strokeStyle = 'rgba(40,48,54,.5)';
    ctx.strokeRect(snap(left.x), snap(left.y), snap(w), snap(h));
  }

  /** The ring as an ellipse of pixel blocks, and the net hanging under it.
   *  Seen head-on and slightly from below, a circle in the horizontal plane
   *  projects to a very flat ellipse — which is exactly why the ring reads as
   *  a *ring* here and as a bar in a side-on view. */
  function drawHoop(hoop, court, now) {
    const bulge = Math.max(0, (netUntil - now) / 420);

    // Net first, so the ring sits on top of it.
    const rows = 9;
    for (let row = 0; row <= rows; row += 1) {
      const t = row / rows;
      const radius = court.rim_r * (1 - t * 0.55) * (1 + bulge * t * 0.5);
      const y = court.rim_y - t * 0.42 - bulge * t * 0.12;
      ctx.fillStyle = C.net;
      ctx.globalAlpha = 0.35 + 0.5 * (1 - t);
      for (let k = 0; k < 14; k += 1) {
        const a = (k / 14) * Math.PI * 2;
        const p = project(hoop.x + Math.cos(a) * radius, y, hoop.z + Math.sin(a) * radius);
        ctx.fillRect(snap(p.x), snap(p.y), PX, PX);
      }
    }
    ctx.globalAlpha = 1;

    // The ring itself: a closed run of blocks round the circle, drawn back half
    // first so the front lip overlaps it and the hole reads as a hole.
    const ringBlocks = (from, to, color) => {
      ctx.fillStyle = color;
      for (let k = from; k <= to; k += 1) {
        const a = (k / 44) * Math.PI * 2;
        const p = project(hoop.x + Math.cos(a) * court.rim_r, court.rim_y,
                          hoop.z + Math.sin(a) * court.rim_r);
        const thick = Math.max(PX * 2, snap(p.s * 0.05));
        ctx.fillRect(snap(p.x), snap(p.y), thick, Math.max(PX, thick * 0.7));
      }
    };
    ringBlocks(0, 44, C.rimLo);
    ringBlocks(22, 44, C.rim);          // the front lip, nearest the eye
    ringBlocks(28, 38, C.rimHi);
  }

  function drawBall(ball, ink, court) {
    const p = project(ball.x, ball.y, ball.z);
    const r = Math.max(PX, court.ball_r * p.s);

    // A shadow on the floor directly under it: without one there is no way to
    // read how far down the court a ball is, and every shot looks the same.
    const floor = project(ball.x, 0.01, ball.z);
    ctx.globalAlpha = Math.max(0.12, 0.4 - ball.y * 0.06);
    pixelDisc(ctx, floor.x, floor.y, Math.max(PX, r * 0.8), C.shadow);
    ctx.globalAlpha = 1;

    pixelDisc(ctx, p.x, p.y, r, C.ballLo);
    pixelDisc(ctx, p.x - PX / 2, p.y - PX / 2, r - PX, C.ball);
    pixelDisc(ctx, p.x - r * 0.34, p.y - r * 0.34, r * 0.4, C.ballHi);
    // Seams, and a ring of the owner's ink so you can always tell whose ball is
    // whose in a crowded sky — this is a two-player game with shared airspace.
    // Seams: one straight down the middle and two curved either side, which is
    // what a basketball actually has. A straight cross — the obvious thing to
    // draw — turns every ball into a crosshair, and on a screen where you are
    // aiming at something that is exactly the wrong read.
    if (r > PX * 2) {
      ctx.fillStyle = C.seam;
      for (let dy = -r; dy <= r; dy += PX) {
        const half = Math.sqrt(Math.max(0, r * r - dy * dy));
        ctx.fillRect(snap(p.x), snap(p.y + dy), PX, PX);
        // The side seams bow outward with height, like the panel lines do.
        const bow = half * 0.55;
        if (bow > PX) {
          ctx.fillRect(snap(p.x - bow), snap(p.y + dy), PX, PX);
          ctx.fillRect(snap(p.x + bow), snap(p.y + dy), PX, PX);
        }
      }
    }
    ctx.strokeStyle = ink;
    ctx.lineWidth = PX;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r + PX, 0, Math.PI * 2);
    ctx.stroke();
  }

  /** A shooter from behind: shoulders, head, and two arms that come up while
   *  their owner is charging a shot. Drawn in the foreground at z ≈ 0, so the
   *  projection makes them large and the hoop small, which is the whole point
   *  of standing here. */
  function drawShooter(player, ink, charging, cool, cooldown) {
    const base = project(player.x, 0, SHOOTER_Z);
    const s = base.s;
    // Everything below is in metres off the floor, converted once. A figure
    // built out of fixed pixel blocks instead came out a different height every
    // time the camera moved, which is the same mistake the free-throw shooter
    // was rebuilt to fix.
    const at = (metres) => snap(base.y - metres * s);
    const w = (metres) => Math.max(PX, snap(metres * s));
    const mid = snap(base.x);
    const box = (halfWidth, top, bottom, fill) => {
      ctx.fillStyle = fill;
      ctx.fillRect(mid - w(halfWidth), at(top), w(halfWidth) * 2, at(bottom) - at(top));
    };

    ctx.globalAlpha = 0.45;
    pixelDisc(ctx, base.x, base.y, w(0.26), C.shadow);
    ctx.globalAlpha = 1;

    // Legs, then shorts, then a jersey that narrows to the waist, then
    // shoulders. Four bands is all it takes for a rectangle to become a back.
    box(0.075, 0.74, 0.02, C.skin);            // left leg
    ctx.fillStyle = C.skin;
    ctx.fillRect(mid + w(0.03), at(0.74), w(0.075) * 2 - w(0.03), at(0.02) - at(0.74));
    ctx.fillStyle = 'rgba(10,16,20,.55)';
    ctx.fillRect(mid - w(0.02), at(0.74), w(0.04), at(0.02) - at(0.74));  // the gap
    box(0.185, 1.04, 0.72, C.jersey);          // shorts
    box(0.185, 1.04, 1.0, 'rgba(10,16,20,.25)');
    box(0.20, 1.42, 1.06, ink);                // jersey, waist
    box(0.245, 1.52, 1.40, ink);               // …and shoulders
    ctx.fillStyle = 'rgba(255,255,255,.18)';
    ctx.fillRect(mid - w(0.245), at(1.52), w(0.49), PX * 2);
    // A number on the back, so it reads as a jersey and not as a bib.
    ctx.fillStyle = 'rgba(12,18,14,.45)';
    ctx.fillRect(mid - w(0.05), at(1.34), w(0.1), at(1.16) - at(1.34));

    // Arms: down at the sides, up over the head while charging.
    const lift = charging ? 1 : 0;
    [-1, 1].forEach((side) => {
      const shoulderX = mid + side * w(0.245);
      const handY = lift ? 1.86 : 1.02;
      const handX = shoulderX + side * (lift ? -w(0.06) : w(0.05));
      ctx.strokeStyle = C.skin;
      ctx.lineWidth = Math.max(PX, w(0.055));
      ctx.beginPath();
      ctx.moveTo(shoulderX, at(1.46));
      ctx.lineTo(handX, at(handY));
      ctx.stroke();
    });

    pixelDisc(ctx, base.x, at(1.66), w(0.115), C.skin);
    pixelDisc(ctx, base.x, at(1.70), w(0.11), C.hair);

    // The cooldown, as a bar under the shooter's own feet. It is the one piece
    // of state that decides whether a tap does anything, so it belongs on the
    // thing you are looking at, not in a corner of the screen.
    if (cool > 0) {
      const width = w(0.62);
      ctx.fillStyle = 'rgba(10,16,20,.6)';
      ctx.fillRect(snap(base.x - width / 2), snap(base.y + PX * 3), snap(width), PX * 2);
      ctx.fillStyle = C.gold;
      ctx.fillRect(snap(base.x - width / 2), snap(base.y + PX * 3),
                   snap(width * (1 - Math.min(1, cool / cooldown))), PX * 2);
    }
  }

  /** The aim, while you are dragging: a lean marker on the hoop's own plane and
   *  a power bar. Deliberately *not* a predicted arc — the ring moves and the
   *  balls collide, so an arc would be a promise the game cannot keep. */
  function drawAim(state, p, a) {
    const mine = me();
    if (!mine) return;

    const from = project(mine.x, state.court.release_y, SHOOTER_Z);
    // Where the lean points, read at the ring's depth. Not a prediction — it is
    // the same arithmetic the server runs, drawn where you can see it: zero lean
    // aims at the ring, and the stick swings `side_span` either side of that.
    // Which is also why the marker sits *on* the ring when you have not moved
    // sideways: the ball still has to be led, because the ring will have moved
    // by the time it arrives.
    const aimAt = Math.atan2(state.hoop.x - mine.x, state.hoop.z);
    const span = Math.tan(aimAt + state.court.side_span * a) * state.hoop.z;
    const at = project(mine.x + span, state.court.rim_y, state.hoop.z);

    ctx.strokeStyle = 'rgba(242,201,76,.45)';
    ctx.lineWidth = PX;
    ctx.setLineDash([PX * 2, PX * 3]);
    ctx.beginPath();
    ctx.moveTo(snap(from.x), snap(from.y));
    ctx.lineTo(snap(at.x), snap(at.y));
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = C.gold;
    [-1, 1].forEach((side) => {
      ctx.fillRect(snap(at.x + side * 5 * PX), snap(at.y - PX), 3 * PX, PX * 2);
    });

    // Power bar, standing beside the shooter.
    const barX = from.x + (mine.x < 0 ? -1 : 1) * from.s * 0.5;
    const barH = from.s * 0.9;
    ctx.fillStyle = 'rgba(10,16,20,.62)';
    ctx.fillRect(snap(barX), snap(from.y - barH), 5 * PX, snap(barH));
    ctx.fillStyle = p > 0.92 ? INK[0] : C.gold;
    ctx.fillRect(snap(barX), snap(from.y - barH * p), 5 * PX, snap(barH * p));
    ctx.fillStyle = C.paper;
    ctx.font = `${5 * PX}px "Press Start 2P", monospace`;
    ctx.textAlign = 'center';
    ctx.fillText(`${Math.round(p * 100)}%`, snap(barX + 2 * PX), snap(from.y - barH - 3 * PX));
    ctx.textAlign = 'left';
  }

  /* --- the frame --------------------------------------------------------- */
  function draw(now) {
    requestAnimationFrame(draw);
    if (!next) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / W;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;

    buildHall();
    ctx.drawImage(hall, 0, 0);

    const court = next.court;
    const before = prev?.hoop || next.hoop;
    const hoop = {
      x: lerp(before.x, next.hoop.x, t),
      z: lerp(before.z, next.hoop.z, t),
    };

    drawBackboard(hoop, court);
    drawHoop(hoop, court, now);

    // Balls matched by id across snapshots, and drawn far-to-near so a ball in
    // front covers one behind it.
    const previousBalls = new Map((prev?.balls || []).map((b) => [b.id, b]));
    const order = [...next.balls].sort((a, b) => b.z - a.z);
    order.forEach((ball) => {
      const was = previousBalls.get(ball.id) || ball;
      const index = next.players.findIndex((p) => p.id === ball.by);
      drawBall({
        x: lerp(was.x, ball.x, t),
        y: lerp(was.y, ball.y, t),
        z: lerp(was.z, ball.z, t),
      }, INK[Math.max(0, index) % INK.length], court);
    });

    for (let i = puffs.length - 1; i >= 0; i -= 1) {
      const p = puffs[i];
      p.life -= 1 / 60;
      if (p.life <= 0) { puffs.splice(i, 1); continue; }
      p.x += p.vx / 60;
      p.y += p.vy / 60;
      const at = project(p.x, p.y, p.z);
      ctx.globalAlpha = p.life / p.max;
      ctx.fillStyle = p.color;
      ctx.fillRect(snap(at.x), snap(at.y), PX, PX);
    }
    ctx.globalAlpha = 1;

    // Whether you are aiming at all, and with what — the drag and the keyboard
    // are two ways of holding the same two numbers, and the overlay has to show
    // either of them or the keyboard player is aiming blind.
    const keyAiming = KEYS.slice(0, 4).some((code) => keys.has(code));
    const aiming = aim.dragging || keyAiming;

    // The shooters last: they are the nearest thing in the room, so everything
    // else has to be able to pass behind them.
    next.players.forEach((player, index) => {
      drawShooter(player, INK[index % INK.length],
                  player.id === you && aiming, player.cool, court.cooldown);
    });

    if (aiming) {
      drawAim(next, aim.dragging ? power() : keyPower, aim.dragging ? lean() : keyLean);
    }

    if (now < bannerUntil) {
      ctx.globalAlpha = Math.min(1, (bannerUntil - now) / 350);
      ctx.fillStyle = C.gold;
      ctx.font = `bold ${9 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(banner, W / 2, H * 0.18);
      ctx.globalAlpha = 1;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'alphabetic';
    }
  }
  requestAnimationFrame(draw);

  return { close: () => ws.close() };
}
