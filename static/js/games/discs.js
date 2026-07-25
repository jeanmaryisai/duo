/* Disques — a sling, a wall with a gap, and a replay.

   Pick a disc (yours or theirs), drag *backwards* from it like a slingshot and
   let go. The server plays the whole rebound out and sends the frames back;
   this file replays them.

   The board is always drawn with **your** camp at the bottom. Both of you are
   holding a phone the same way up, so the alternative would be one of you
   playing upside down. */
const INK = { bottom: '#f0426b', top: '#4fbf6a' };
const FELT = '#122019';
const CUSHION = '#33513f';
const WALL = '#2c4636';
const PEG = '#f2c94c';
const PX = 3;

const snap = (v) => Math.round(v / PX) * PX;

export function mountDiscs({ root, bus, socket, bootstrap }) {
  const canvas = root.querySelector('[data-dc="board"]');
  const ctx = canvas.getContext('2d');
  const els = {
    turn: root.querySelector('[data-dc="turn"]'),
    score: root.querySelector('[data-dc="score"]'),
    hint: root.querySelector('[data-dc="hint"]'),
    readout: root.querySelector('[data-dc="readout"]'),
  };
  let current = bootstrap;
  let geom = bootstrap.state.board;

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  let selected = null;                   // disc id being aimed
  const sling = { dragging: false, dx: 0, dy: 0 };
  // Clock-driven, not frame-counted: a browser pauses requestAnimationFrame in
  // a hidden tab, and a counted replay would sit frozen forever — leaving the
  // board showing a half-finished shot with no way to take the next one.
  const FRAME_MS = 1000 / 30;   // the board is sampled at 30 frames a second
  let replay = null;
  let replayStart = 0;
  let replayAt = 0;
  let banner = '';

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  const myTurn = () => current.state.turn === current.you
    && current.status !== 'finished' && !replay;
  // If you are the top player the board is flipped for you, so a drag "down"
  // on your screen is a drag "up" in world coordinates.
  const flipped = () => current.state.you_are === 'top';

  /* --- coordinates ------------------------------------------------------ */
  function toWorld(event) {
    const rect = canvas.getBoundingClientRect();
    let x = ((event.clientX - rect.left) / rect.width) * geom.w;
    let y = ((event.clientY - rect.top) / rect.height) * geom.h;
    if (flipped()) { x = geom.w - x; y = geom.h - y; }
    return { x, y };
  }

  const view = (x, y) => (flipped() ? { x: geom.w - x, y: geom.h - y } : { x, y });

  const discById = (id) => current.state.discs.find((d) => d.id === id);

  /** The nearest disc within a thumb's reach, not the one exactly under the
   *  pointer: the table can render small, and a 19-unit disc is then a target
   *  a few pixels across. */
  function discAt(point) {
    const reach = geom.disc_r * 2.4;
    let best = null;
    let bestDist = Infinity;
    current.state.discs.forEach((d) => {
      const dist = Math.hypot(d.x - point.x, d.y - point.y);
      if (dist < bestDist && dist <= reach) { best = d; bestDist = dist; }
    });
    return best;
  }

  /* --- the sling -------------------------------------------------------- */
  canvas.style.touchAction = 'none';
  canvas.addEventListener('pointerdown', (event) => {
    if (!myTurn()) return;
    const point = toWorld(event);
    const disc = discAt(point);
    // Press on a disc to pick it up; press anywhere else to keep pulling the
    // one you already chose. Requiring every drag to *start* on the disc made
    // the game unplayable at small sizes.
    if (disc) selected = disc.id;
    else if (selected == null) return;
    event.preventDefault();
    canvas.setPointerCapture(event.pointerId);
    sling.dragging = true;
    sling.dx = point.x - discById(selected).x;
    sling.dy = point.y - discById(selected).y;
    paintReadout();
  });

  canvas.addEventListener('pointermove', (event) => {
    if (!sling.dragging) return;
    const point = toWorld(event);
    const disc = discById(selected);
    if (!disc) return;
    sling.dx = point.x - disc.x;
    sling.dy = point.y - disc.y;
    paintReadout();
  });

  const fire = () => {
    if (!sling.dragging) return;
    sling.dragging = false;
    const pull = Math.hypot(sling.dx, sling.dy);
    // A tap is not a shot: it selects the disc and leaves it selected, so the
    // next drag can start anywhere.
    if (pull < 14 || selected == null) { sling.dx = sling.dy = 0; paintReadout(); return; }
    // A sling fires *away* from the pull, like every slingshot ever.
    const angle = Math.atan2(-sling.dy, -sling.dx);
    const power = Math.min(1, pull / (geom.h * 0.30));
    socket.send('match.action', {
      match: current.id, action: 'flick',
      payload: { disc: selected, angle, power },
    });
    selected = null;
    sling.dx = sling.dy = 0;
  };
  canvas.addEventListener('pointerup', fire);
  canvas.addEventListener('pointercancel', () => { sling.dragging = false; selected = null; });

  function paintReadout() {
    const pull = Math.hypot(sling.dx, sling.dy);
    if (sling.dragging && pull >= 14) {
      els.readout.textContent = `${Math.round(Math.min(1, pull / (geom.h * 0.30)) * 100)} %`;
    } else {
      els.readout.textContent = selected == null ? '' : 'disque choisi';
    }
  }

  /* --- drawing ---------------------------------------------------------- */
  function drawBoard() {
    ctx.fillStyle = FELT;
    ctx.fillRect(0, 0, geom.w, geom.h);

    ctx.fillStyle = CUSHION;
    ctx.fillRect(0, 0, geom.w, geom.edge);
    ctx.fillRect(0, geom.h - geom.edge, geom.w, geom.edge);
    ctx.fillRect(0, 0, geom.edge, geom.h);
    ctx.fillRect(geom.w - geom.edge, 0, geom.edge, geom.h);

    // Your camp is tinted, so "which half am I trying to reach" is never a
    // question you have to think about.
    const mine = current.state.you_are;
    ctx.fillStyle = `${INK[mine] || INK.bottom}12`;
    ctx.fillRect(0, geom.h / 2, geom.w, geom.h / 2);

    // The middle wall, in two slabs with the gap between them.
    const top = geom.wall_y - geom.wall_h / 2;
    ctx.fillStyle = WALL;
    ctx.fillRect(0, snap(top), snap(geom.w / 2 - geom.gap_half), snap(geom.wall_h));
    ctx.fillRect(snap(geom.w / 2 + geom.gap_half), snap(top),
                 snap(geom.w / 2 - geom.gap_half), snap(geom.wall_h));
    // Two pips marking the opening.
    ctx.fillStyle = PEG;
    ctx.fillRect(snap(geom.w / 2 - geom.gap_half) - PX, snap(top), PX, snap(geom.wall_h));
    ctx.fillRect(snap(geom.w / 2 + geom.gap_half), snap(top), PX, snap(geom.wall_h));

    current.state.pegs.forEach((peg) => {
      const p = view(peg.x, peg.y);
      ctx.fillStyle = PEG;
      ctx.fillRect(snap(p.x - peg.r), snap(p.y - peg.r), snap(peg.r * 2), snap(peg.r * 2));
      ctx.fillStyle = FELT;
      ctx.fillRect(snap(p.x - peg.r / 2), snap(p.y - peg.r / 2), snap(peg.r), snap(peg.r));
    });
  }

  function drawDisc(x, y, owner, highlighted) {
    const p = view(x, y);
    const r = geom.disc_r;
    ctx.fillStyle = INK[owner] || INK.bottom;
    ctx.fillRect(snap(p.x - r), snap(p.y - r), snap(r * 2), snap(r * 2));
    ctx.fillStyle = 'rgba(15,24,19,.4)';
    ctx.fillRect(snap(p.x - r / 2), snap(p.y - r / 2), snap(r), snap(r));
    if (highlighted) {
      ctx.strokeStyle = '#f2ede0';
      ctx.lineWidth = PX;
      ctx.strokeRect(snap(p.x - r) - PX, snap(p.y - r) - PX, snap(r * 2) + 2 * PX, snap(r * 2) + 2 * PX);
    }
  }

  function drawSling() {
    const disc = current.state.discs.find((d) => d.id === selected);
    if (!disc) return;
    const from = view(disc.x, disc.y);
    const pullEnd = view(disc.x + sling.dx, disc.y + sling.dy);
    const shotEnd = view(disc.x - sling.dx * 1.4, disc.y - sling.dy * 1.4);

    // The elastic you are pulling…
    ctx.strokeStyle = 'rgba(242,237,224,.5)';
    ctx.lineWidth = PX;
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(pullEnd.x, pullEnd.y);
    ctx.stroke();
    // …and the way it will go, dotted, so the sling is not a mystery.
    ctx.fillStyle = PEG;
    const steps = 14;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      ctx.fillRect(snap(from.x + (shotEnd.x - from.x) * t),
                   snap(from.y + (shotEnd.y - from.y) * t), PX, PX);
    }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    const scale = canvas.width / geom.w;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;
    drawBoard();

    if (replay) {
      replayAt = Math.floor((now - replayStart) / FRAME_MS);
      const row = replay.frames[Math.min(replayAt, replay.frames.length - 1)];
      replay.order.forEach((id, index) => {
        const owner = replay.owners[id];
        drawDisc(row[index * 2], row[index * 2 + 1], owner, id === replay.disc);
      });
      if (replayAt >= replay.frames.length + 6) replay = null;
    } else {
      current.state.discs.forEach((disc) => {
        drawDisc(disc.x, disc.y, disc.owner, disc.id === selected);
      });
      if (sling.dragging) drawSling();
    }

    if (banner) {
      ctx.fillStyle = '#f2ede0';
      ctx.font = `${9 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.fillText(banner, geom.w / 2, geom.h * 0.5 - 12 * PX);
    }
  }
  requestAnimationFrame(frame);

  /* --- state ------------------------------------------------------------ */
  function render(state) {
    const previousShots = current.state.shots;
    current = state;
    geom = state.state.board;

    const finished = state.status === 'finished';
    els.turn.textContent = finished
      ? (state.state.winner === state.you ? 'Tu gagnes ✦' : 'Ton duo gagne')
      : (myTurn() ? 'À toi de tirer' : 'À ton duo');
    els.turn.className = `turn ${myTurn() ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(myTurn());

    const per = state.state.per_player;
    els.score.innerHTML = Object.entries(state.state.scored).map(([uid, across]) => {
      const camp = state.state.camps[uid];
      const mine = uid === String(state.you);
      return `<div class="score-side" style="--who:${INK[camp]}">
        <span class="eyebrow" style="margin:0">${mine ? 'Toi' : 'Ton duo'}</span>
        <strong>${across} / ${per}</strong>
        <span class="muted mono">disques passés</span>
      </div>`;
    }).join('');

    els.hint.textContent = myTurn()
      ? 'Choisis un disque — le tien ou le sien — tire vers l\'arrière, puis lâche.'
      : (finished ? '' : 'Regarde son coup.');

    // A new shot: replay it. Owners are needed by id because the frame rows are
    // just coordinates.
    const last = state.state.last;
    if (last && state.state.shots !== previousShots) {
      const owners = {};
      state.state.discs.forEach((d) => { owners[d.id] = d.owner; });
      replay = { ...last, owners };
      replayStart = performance.now();
      replayAt = 0;
    }
    banner = finished ? (state.state.winner === state.you ? 'GAGNÉ' : 'PERDU') : '';
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
