/* Disques — a sling, a wall with a gap, and a table that never stops.

   The board is **live**. It runs on the server at 40 Hz and arrives here as 20
   snapshots a second, interpolated at display rate — the same contract as the
   race and the dogfight. Either of you flicks whenever you like; a disc your duo
   let go two seconds ago is still rolling while you line yours up.

   Pick a disc **on your half of the table** that has come to a stop — yours, or
   one of theirs that has landed there — drag *backwards* from it like a
   slingshot, and let go.

   The board is always drawn with **your** camp at the bottom. Both of you are
   holding a phone the same way up, so the alternative would be one of you
   playing upside down.

   Everything is drawn on a 3-unit grid and every curve is a run of blocks, not
   an arc: the app is pixel art, and a smooth circle here would read as a bug.
   The furniture never moves, so it is painted **once** into an offscreen layer
   and blitted each frame — the felt has a few thousand blocks of grain in it,
   which is fine once and far too much sixty times a second. */
const INK = { bottom: '#f0426b', top: '#4fbf6a' };
const C = {
  felt: '#12261c', feltHi: '#17301f', feltLo: '#0d1c14',
  rail: '#4a3524', railHi: '#6d4e35', railLo: '#281c12',
  wall: '#2c4636', wallHi: '#3f6249', wallLo: '#1a2b21',
  brass: '#f2c94c', brassHi: '#ffe9a6', brassLo: '#9c7412',
  steel: '#7d8f84', steelHi: '#a9bcae', steelLo: '#47544c',
  sand: '#b09566', sandHi: '#cdb184', sandLo: '#79643f',
  chalk: 'rgba(242,237,224,.13)',
  paper: '#f2ede0',
  shadow: 'rgba(6,12,9,.45)',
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

/** …and the two-tone bevel that makes it look like an object: light catches the
 *  top-left, the bottom-right falls into shade. */
function bevelDisc(ctx, cx, cy, r, fill, hi, lo) {
  pixelDisc(ctx, cx, cy, r, lo);
  pixelDisc(ctx, cx - PX / 2, cy - PX / 2, r - PX, fill);
  pixelDisc(ctx, cx - r * 0.34, cy - r * 0.34, r * 0.42, hi);
}

function bevelRect(ctx, x, y, w, h, fill, hi, lo) {
  ctx.fillStyle = lo;
  ctx.fillRect(snap(x), snap(y), snap(w), snap(h));
  ctx.fillStyle = fill;
  ctx.fillRect(snap(x), snap(y), snap(w) - PX, snap(h) - PX);
  ctx.fillStyle = hi;
  ctx.fillRect(snap(x), snap(y), snap(w) - PX, PX);
  ctx.fillRect(snap(x), snap(y), PX, snap(h) - PX);
}


export function mountDiscs({ canvas, matchId, you, veil, hud }) {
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
   *  both screens say the same thing at the same moment. */
  function showCount(left) {
    showVeil(left > 0 ? String(left) : 'PARTEZ\u00a0!', left > 0 ? 'Pr\u00eats\u00a0?' : '');
    veil?.classList.add('is-count');
  }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  let prev = null;
  let next = null;
  let prevAt = 0;
  let nextAt = 0;
  let geom = null;
  let selected = null;                   // disc id being aimed
  const sling = { dragging: false, dx: 0, dy: 0 };
  let banner = '';
  let sparks = [];

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  /* --- socket ------------------------------------------------------------ */
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${scheme}://${location.host}/ws/table/${matchId}/`);
  ws.addEventListener('open', () => showVeil('On installe la table\u2026', 'Un instant.'));
  ws.addEventListener('close', () =>
    showVeil('Connexion perdue', 'Recharge la page pour revenir \u00e0 la table.'));

  ws.addEventListener('message', (event) => {
    const frame = JSON.parse(event.data);
    if (frame.type === 'table.countdown') { showCount(frame.payload?.in ?? 0); return; }
    if (frame.type === 'table.waiting') {
      showVeil(
        frame.payload?.reason === 'partner_left' ? 'Ton duo a quitt\u00e9 la table' : 'En attente de ton duo',
        'La partie d\u00e9marre toute seule d\u00e8s que vous \u00eates deux.',
      );
      return;
    }
    if (frame.type === 'table.result') {
      const winner = frame.payload?.winner;
      showVeil(
        winner == null ? '\u00c9galit\u00e9\u00a0!' : (winner === you ? 'Tu gagnes \u2726' : 'Ton duo gagne'),
        'Table vid\u00e9e.',
      );
      return;
    }
    if (frame.type !== 'table.tick') return;
    hideVeil();
    prev = next || frame.payload;
    next = frame.payload;
    prevAt = nextAt || performance.now();
    nextAt = performance.now();
    geom = frame.payload.board;
    frame.payload.events?.forEach(handleEvent);
    renderHud(frame.payload);
  });

  function handleEvent(event) {
    if (event.t === 'end') {
      banner = event.pid === you ? 'GAGN\u00c9' : (event.pid == null ? '\u00c9GALIT\u00c9' : 'PERDU');
      return;
    }
    if (event.t === 'flick') return;
    if (event.x == null) return;
    sparks.push({ x: event.x, y: event.y, kind: event.t, life: 1 });
  }

  /* --- who am I, and what may I touch ----------------------------------- */
  const mine = () => next?.camps?.[String(you)] || 'bottom';
  // If you are the top player the board is flipped for you, so a drag "down"
  // on your screen is a drag "up" in world coordinates.
  const flipped = () => mine() === 'top';
  const running = () => Boolean(next) && !next.over;

  /** Which discs are yours to flick: on your half of the table, and stopped.
   *
   *  Derived here from positions both of you can already see, so it reveals
   *  nothing — it saves offering a sling on a disc the server will refuse. The
   *  server checks it again on arrival; this is a courtesy, not a gate. */
  function reachable() {
    if (!next || !geom) return [];
    const camp = mine();
    return next.discs.filter((d) => {
      const side = d.y >= geom.wall_y ? 'bottom' : 'top';
      return side === camp && !d.go;
    });
  }

  const cooling = () => (next?.cool?.[String(you)] ?? 0) > 0;
  const canAim = () => running() && !cooling() && reachable().length > 0;

  /* --- coordinates ------------------------------------------------------ */
  function toWorld(event) {
    const rect = canvas.getBoundingClientRect();
    let x = ((event.clientX - rect.left) / rect.width) * geom.w;
    let y = ((event.clientY - rect.top) / rect.height) * geom.h;
    if (flipped()) { x = geom.w - x; y = geom.h - y; }
    return { x, y };
  }

  const view = (x, y) => (flipped() ? { x: geom.w - x, y: geom.h - y } : { x, y });

  const discById = (id) => next?.discs.find((d) => d.id === id);

  /** The nearest *reachable* disc within a thumb's reach, not the one exactly
   *  under the pointer: the table can render small, and a 19-unit disc is then a
   *  target a few pixels across. */
  function discAt(point) {
    const grab = geom.disc_r * 2.4;
    let best = null;
    let bestDist = Infinity;
    reachable().forEach((d) => {
      const dist = Math.hypot(d.x - point.x, d.y - point.y);
      if (dist < bestDist && dist <= grab) { best = d; bestDist = dist; }
    });
    return best;
  }

  /* --- the sling -------------------------------------------------------- */
  canvas.style.touchAction = 'none';
  canvas.addEventListener('pointerdown', (event) => {
    if (!canAim()) return;
    const point = toWorld(event);
    const disc = discAt(point);
    // Press on a disc to pick it up; press anywhere else to keep pulling the one
    // you already chose. Requiring every drag to *start* on the disc made the
    // game unplayable at small sizes.
    if (disc) selected = disc.id;
    else if (selected == null || !discById(selected)) return;
    event.preventDefault();
    canvas.setPointerCapture(event.pointerId);
    sling.dragging = true;
    const from = discById(selected);
    sling.dx = point.x - from.x;
    sling.dy = point.y - from.y;
  });

  canvas.addEventListener('pointermove', (event) => {
    if (!sling.dragging) return;
    const point = toWorld(event);
    const disc = discById(selected);
    if (!disc) return;
    sling.dx = point.x - disc.x;
    sling.dy = point.y - disc.y;
  });

  const power = () => Math.min(1, Math.hypot(sling.dx, sling.dy) / (geom.h * 0.30));

  const fire = () => {
    if (!sling.dragging) return;
    sling.dragging = false;
    const pull = Math.hypot(sling.dx, sling.dy);
    // A tap is not a shot: it selects the disc and leaves it selected, so the
    // next drag can start anywhere.
    if (pull < 14 || selected == null) { sling.dx = sling.dy = 0; return; }
    // A sling fires *away* from the pull, like every slingshot ever.
    const angle = Math.atan2(-sling.dy, -sling.dx);
    ws.send(JSON.stringify({
      type: 'table.input',
      payload: { flick: { disc: selected, angle, power: power() } },
    }));
    selected = null;
    sling.dx = sling.dy = 0;
  };
  canvas.addEventListener('pointerup', fire);
  canvas.addEventListener('pointercancel', () => { sling.dragging = false; selected = null; });

  /* --- HUD -------------------------------------------------------------- */
  function renderHud(state) {
    if (!hud) return;
    hud.innerHTML = '';

    // Yours on the left, always \u2014 the same end of the bar as the end of the
    // table you are playing from, on both phones.
    const order = Object.entries(state.camps)
      .sort((a, b) => (a[0] === String(you) ? -1 : b[0] === String(you) ? 1 : 0));

    const side = (uid, camp) => {
      const box = document.createElement('div');
      box.className = `table-hud__side${uid === String(you) ? ' is-me' : ''}`;
      box.style.setProperty('--who', INK[camp]);
      const across = document.createElement('strong');
      across.textContent = `${state.scored[uid]} / ${state.per_player}`;
      const meta = document.createElement('span');
      meta.className = 'muted mono';
      const tags = [`${state.shots[uid]} tir${state.shots[uid] > 1 ? 's' : ''}`];
      // The cooldown is the one thing that decides whether a drag does anything,
      // so it says so rather than the drag silently doing nothing.
      if ((state.cool[uid] ?? 0) > 0) tags.push('recharge');
      meta.textContent = tags.join(' \u00b7 ');
      box.append(across, meta);
      return box;
    };

    const clock = document.createElement('div');
    clock.className = 'table-hud__clock';
    const left = Math.max(0, Math.ceil(state.left));
    clock.textContent = `${String(Math.floor(left / 60)).padStart(2, '0')}:${String(left % 60).padStart(2, '0')}`;
    clock.classList.toggle('is-urgent', left <= 20);

    hud.append(side(...order[0]), clock, side(...order[1]));
  }
  /* --- the static board, painted once ----------------------------------- */
  let layer = null;
  let layerKey = '';

  function buildLayer() {
    const table = next.table || { pegs: [], bars: [], slants: [], sand: [] };
    const key = JSON.stringify([geom, table, mine()]);
    if (layerKey === key && layer) return;
    layerKey = key;
    layer = document.createElement('canvas');
    layer.width = geom.w;
    layer.height = geom.h;
    const g = layer.getContext('2d');
    g.imageSmoothingEnabled = false;

    // Felt, with a woven grain: a two-block checker at very low contrast, so it
    // reads as cloth up close and as flat green from across the room.
    g.fillStyle = C.felt;
    g.fillRect(0, 0, geom.w, geom.h);
    for (let y = 0; y < geom.h; y += PX * 2) {
      for (let x = 0; x < geom.w; x += PX * 2) {
        const odd = ((x / PX) + (y / PX)) % 4 === 0;
        g.fillStyle = odd ? C.feltHi : C.feltLo;
        g.fillRect(x, y, PX, PX);
      }
    }
    // …and darker toward the rails, so the middle of the table lifts.
    const inset = geom.edge + PX;
    for (let ring = 0; ring < 9; ring += 1) {
      g.fillStyle = `rgba(6,14,9,${0.05 - ring * 0.005})`;
      const p = inset + ring * PX * 2;
      g.fillRect(p, p, geom.w - p * 2, geom.h - p * 2);
    }

    // Your camp, marked. Which half is yours matters more than it used to —
    // it is now exactly the set of discs you are allowed to touch — so it gets
    // a frame in your ink rather than only a wash.
    //
    // The wash itself is deliberately faint: at 6% raspberry the felt on your
    // half came out visibly *brown* against the green on theirs (measured
    // rgb(34,42,31) against rgb(20,40,26)), which read as two different tables
    // rather than two ends of one. The frame carries the meaning; the wash only
    // has to whisper it. Starts *below* the wall, not at the exact midpoint: a
    // tint edge under the wall reads as a second seam.
    const camp = mine();
    const ink = INK[camp] || INK.bottom;
    const wallBottom = geom.wall_y + geom.wall_h / 2;
    g.fillStyle = `${ink}07`;
    g.fillRect(0, snap(wallBottom), geom.w, geom.h - wallBottom);
    // A dashed rule just inside the rails, round the three sides of your half.
    g.fillStyle = `${ink}66`;
    const pad = geom.edge + PX * 3;
    for (let x = pad; x < geom.w - pad; x += PX * 4) {
      g.fillRect(snap(x), snap(geom.h - pad), PX * 2, PX);
    }
    for (let y = wallBottom + PX * 4; y < geom.h - pad; y += PX * 4) {
      g.fillRect(snap(pad), snap(y), PX, PX * 2);
      g.fillRect(snap(geom.w - pad), snap(y), PX, PX * 2);
    }

    // Chalk: a baulk line across each camp and a ring around the opening, the
    // way a real table is marked.
    g.fillStyle = C.chalk;
    [geom.h * 0.20, geom.h * 0.80].forEach((y) => {
      for (let x = geom.edge; x < geom.w - geom.edge; x += PX * 3) {
        g.fillRect(snap(x), snap(y), PX * 2, PX);
      }
    });
    for (let a = 0; a < Math.PI * 2; a += 0.16) {
      g.fillRect(snap(geom.w / 2 + Math.cos(a) * geom.gap_half * 1.5),
                 snap(geom.wall_y + Math.sin(a) * geom.gap_half * 1.5), PX, PX);
    }

    // Sand patches: stippled, so you can see it is loose rather than solid.
    (table.sand || []).forEach((s) => {
      const p = view(s.x, s.y);
      pixelDisc(g, p.x, p.y, s.r, C.sandLo);
      pixelDisc(g, p.x, p.y, s.r - PX, C.sand);
      for (let i = 0; i < 90; i += 1) {
        const a = (i * 2.39996);                     // golden-angle scatter
        const rr = s.r * Math.sqrt(i / 90) * 0.92;
        g.fillStyle = i % 3 ? C.sandHi : C.sandLo;
        g.fillRect(snap(p.x + Math.cos(a) * rr), snap(p.y + Math.sin(a) * rr), PX, PX);
      }
    });

    // Slanted deflectors: a thick bevelled bar rotated to the segment.
    (table.slants || []).forEach((s) => {
      const a = view(s.x1, s.y1);
      const b = view(s.x2, s.y2);
      const angle = Math.atan2(b.y - a.y, b.x - a.x);
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      g.save();
      g.translate((a.x + b.x) / 2, (a.y + b.y) / 2);
      g.rotate(angle);
      g.fillStyle = C.shadow;
      g.fillRect(snap(-len / 2), snap(-s.t / 2 + PX), snap(len), snap(s.t));
      bevelRect(g, -len / 2, -s.t / 2, len, s.t, C.steel, C.steelHi, C.steelLo);
      g.restore();
    });

    // Bars: slabs you go around.
    (table.bars || []).forEach((b) => {
      const p = view(b.x, b.y);
      g.fillStyle = C.shadow;
      g.fillRect(snap(p.x - b.w / 2), snap(p.y - b.h / 2 + PX), snap(b.w), snap(b.h));
      bevelRect(g, p.x - b.w / 2, p.y - b.h / 2, b.w, b.h, C.rail, C.railHi, C.railLo);
    });

    // The middle wall, in two slabs with the gap between them. Built out of the
    // same walnut as the rails rather than a darker green: it is the one thing on
    // the board you cannot pass, and at 18 units tall a low-contrast slab simply
    // vanished into the felt.
    const top = geom.wall_y - geom.wall_h / 2;
    const leftW = geom.w / 2 - geom.gap_half;
    const rightX = geom.w / 2 + geom.gap_half;
    // A shadow the wall casts into both camps, which is what gives it height.
    g.fillStyle = 'rgba(4,10,7,.30)';
    g.fillRect(0, snap(top + geom.wall_h), snap(leftW), PX * 2);
    g.fillRect(snap(rightX), snap(top + geom.wall_h), snap(leftW), PX * 2);
    [0, rightX].forEach((x) => {
      bevelRect(g, x, top, leftW, geom.wall_h, C.rail, C.railHi, C.railLo);
      // Plank lines along it, so it reads as built rather than extruded.
      g.fillStyle = C.railLo;
      for (let i = snap(x) + 12 * PX; i < x + leftW - PX; i += 12 * PX) {
        g.fillRect(snap(i), snap(top) + PX, PX, snap(geom.wall_h) - 2 * PX);
      }
    });
    // The mouth: darker felt between the posts, so the one way through is the
    // most obvious thing on the board.
    g.fillStyle = 'rgba(4,10,7,.35)';
    g.fillRect(snap(leftW), snap(top) - PX * 2, snap(geom.gap_half * 2), snap(geom.wall_h) + PX * 4);
    // Brass posts at each lip, standing a little proud of the wall.
    [leftW - PX * 2, rightX].forEach((px) => {
      bevelRect(g, px, top - PX * 2, PX * 2, geom.wall_h + PX * 4,
                C.brass, C.brassHi, C.brassLo);
    });

    // Pegs. A live bumper wears a brass ring and a bright core; a dead one is
    // plain steel — you should be able to tell at a glance which ones pay.
    (table.pegs || []).forEach((peg) => {
      const p = view(peg.x, peg.y);
      g.fillStyle = C.shadow;
      pixelDisc(g, p.x, p.y + PX, peg.r, C.shadow);
      if (peg.live) {
        bevelDisc(g, p.x, p.y, peg.r, C.brass, C.brassHi, C.brassLo);
        pixelDisc(g, p.x, p.y, peg.r * 0.42, C.paper);
      } else {
        bevelDisc(g, p.x, p.y, peg.r, C.steel, C.steelHi, C.steelLo);
        pixelDisc(g, p.x, p.y, peg.r * 0.3, C.steelLo);
      }
    });

    // The rails last, so nothing overlaps them.
    const e = geom.edge;
    bevelRect(g, 0, 0, geom.w, e, C.rail, C.railHi, C.railLo);
    bevelRect(g, 0, geom.h - e, geom.w, e, C.rail, C.railHi, C.railLo);
    bevelRect(g, 0, 0, e, geom.h, C.rail, C.railHi, C.railLo);
    bevelRect(g, geom.w - e, 0, e, geom.h, C.rail, C.railHi, C.railLo);
  }

  /* --- moving parts ----------------------------------------------------- */
  /** `chosen` rings the disc; `out` recesses one you cannot reach.
   *
   *  Out-of-reach discs are dimmed rather than hidden: where your duo's discs
   *  sit is the whole read on the game. 0.62 is deliberate — enough that the
   *  wall feels like a wall, not enough to make their half guesswork. */
  function drawDisc(x, y, owner, { chosen = false, out = false } = {}) {
    const p = view(x, y);
    const r = geom.disc_r;
    const ink = INK[owner] || INK.bottom;
    if (out) ctx.globalAlpha = 0.62;
    pixelDisc(ctx, p.x + PX, p.y + PX * 1.4, r, C.shadow);
    bevelDisc(ctx, p.x, p.y, r, ink, '#ffffff55', 'rgba(8,14,10,.55)');
    // A ring pressed into the face, so a spinning disc still reads as a disc.
    pixelDisc(ctx, p.x, p.y, r * 0.34, 'rgba(10,18,13,.35)');
    pixelDisc(ctx, p.x, p.y, r * 0.2, ink);
    ctx.globalAlpha = 1;
    if (chosen) {
      ctx.strokeStyle = C.paper;
      ctx.lineWidth = PX;
      ctx.setLineDash([PX * 2, PX * 2]);
      ctx.strokeRect(snap(p.x - r) - PX, snap(p.y - r) - PX,
                     snap(r * 2) + 2 * PX, snap(r * 2) + 2 * PX);
      ctx.setLineDash([]);
    }
  }

  function drawSling() {
    const disc = discById(selected);
    if (!disc) return;
    const from = view(disc.x, disc.y);
    const pullEnd = view(disc.x + sling.dx, disc.y + sling.dy);
    const shotEnd = view(disc.x - sling.dx * 1.55, disc.y - sling.dy * 1.55);
    const p = power();

    // Two elastic arms anchored either side of the disc, like a real sling.
    const perp = Math.atan2(pullEnd.y - from.y, pullEnd.x - from.x) + Math.PI / 2;
    const arm = geom.disc_r * 1.5;
    ctx.strokeStyle = 'rgba(242,237,224,.55)';
    ctx.lineWidth = PX;
    ctx.beginPath();
    [1, -1].forEach((side) => {
      ctx.moveTo(from.x + Math.cos(perp) * arm * side, from.y + Math.sin(perp) * arm * side);
      ctx.lineTo(pullEnd.x, pullEnd.y);
    });
    ctx.stroke();

    // Where it will go, as a dotted line that fades out — the sling should never
    // be a mystery, but it must not promise a rebound it cannot predict either.
    const steps = 18;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      ctx.fillStyle = `rgba(242,201,76,${0.85 - t * 0.6})`;
      ctx.fillRect(snap(from.x + (shotEnd.x - from.x) * t),
                   snap(from.y + (shotEnd.y - from.y) * t), PX, PX);
    }

    // Power, as a ring filling around the disc.
    const arc = Math.PI * 2 * p;
    ctx.strokeStyle = p > 0.85 ? INK.bottom : C.brass;
    ctx.lineWidth = PX;
    ctx.beginPath();
    ctx.arc(from.x, from.y, geom.disc_r + PX * 2.5, -Math.PI / 2, -Math.PI / 2 + arc);
    ctx.stroke();
  }


  function drawBanner() {
    if (!banner) return;
    const won = banner === 'GAGNÉ';
    ctx.font = `${9 * PX}px "Press Start 2P", monospace`;
    ctx.textAlign = 'center';
    const w = ctx.measureText(banner).width + PX * 10;
    const y = geom.h * 0.5 - 22 * PX;
    bevelRect(ctx, geom.w / 2 - w / 2, y - PX * 9, w, PX * 14,
              won ? C.brass : C.wall, won ? C.brassHi : C.wallHi,
              won ? C.brassLo : C.wallLo);
    ctx.fillStyle = won ? '#2b2100' : C.paper;
    ctx.fillText(banner, geom.w / 2, y + PX * 1.5);
    ctx.textAlign = 'left';
  }


  /* --- the frame --------------------------------------------------------- */
  function drawSparks() {
    sparks = sparks.filter((s) => s.life > 0);
    sparks.forEach((s) => {
      const p = view(s.x, s.y);
      const spread = (1 - s.life) * 16 + 4;
      const tone = s.kind === 'bumper' ? C.brassHi
        : (s.kind === 'slant' || s.kind === 'bar' ? C.steelHi : C.paper);
      ctx.fillStyle = tone;
      for (let i = 0; i < 6; i += 1) {
        const a = i * 1.047 + s.life * 3;
        ctx.globalAlpha = s.life;
        ctx.fillRect(snap(p.x + Math.cos(a) * spread), snap(p.y + Math.sin(a) * spread), PX, PX);
      }
      ctx.globalAlpha = 1;
      s.life -= 0.06;
    });
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (!next || !geom) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / geom.w;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;
    buildLayer();
    ctx.drawImage(layer, 0, 0);

    // Matched by id, not by index: a snapshot is a list and nothing promises the
    // order will hold.
    const before = new Map((prev?.discs || []).map((d) => [d.id, d]));
    const grabbable = new Set(reachable().map((d) => d.id));
    next.discs.forEach((disc) => {
      const was = before.get(disc.id) || disc;
      drawDisc(lerp(was.x, disc.x, t), lerp(was.y, disc.y, t), disc.owner, {
        chosen: disc.id === selected,
        out: !grabbable.has(disc.id),
      });
    });
    if (sling.dragging) drawSling();

    drawSparks();
    drawBanner();
  }
  requestAnimationFrame(frame);

  return { close: () => ws.close() };
}
