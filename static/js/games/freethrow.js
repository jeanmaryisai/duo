/* Lancer franc — a court, a drag-to-shoot control, and a replay.

   The browser does not simulate anything. You drag to choose an angle and a
   power, the server flies the ball, and this file replays the frames it sends
   back. Both of you watch the same ball land.

   The aiming guide is deliberately a short ray, not a predicted arc: drawing the
   real trajectory would turn a game of feel into a game of reading a line. */
const INK = ['#f0426b', '#4fbf6a'];
const COURT_BG = '#0f1813';
const LINE = '#33513f';
const BALL = '#ff9f43';
const NET = '#f2ede0';
const RIM = '#e03131';
const PX = 4;

const snap = (v) => Math.round(v / PX) * PX;

export function mountFreeThrow({ root, bus, socket, bootstrap }) {
  const canvas = root.querySelector('[data-ft="court"]');
  const ctx = canvas.getContext('2d');
  const els = {
    turn: root.querySelector('[data-ft="turn"]'),
    conditions: root.querySelector('[data-ft="conditions"]'),
    board: root.querySelector('[data-ft="board"]'),
    readout: root.querySelector('[data-ft="readout"]'),
    hint: root.querySelector('[data-ft="hint"]'),
  };
  let current = bootstrap;
  let court = bootstrap.state.court;

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const aim = { dragging: false, angle: 48, power: 0.7 };
  //  The replay: a list of frames plus which one we are on.
  let replay = null;
  let replayAt = 0;
  let restText = '';
  let restMade = false;

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  const myTurn = () => current.state.turn === current.you && current.status !== 'finished';

  /* --- aiming: drag from the ball --------------------------------------- */
  function toWorld(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * court.w,
      y: ((event.clientY - rect.top) / rect.height) * court.h,
    };
  }

  function setAim(event) {
    const p = toWorld(event);
    const dx = p.x - court.shoot_x;
    const dy = court.shoot_y - p.y;          // up is positive here
    // Only forward-and-up drags mean anything; a backwards drag is a slip.
    aim.angle = Math.max(5, Math.min(88, (Math.atan2(Math.max(dy, 0), Math.max(dx, 1)) * 180) / Math.PI));
    aim.power = Math.max(0, Math.min(1, Math.hypot(dx, dy) / (court.w * 0.42)));
    paintReadout();
  }

  canvas.style.touchAction = 'none';
  canvas.addEventListener('pointerdown', (event) => {
    if (!myTurn()) return;
    event.preventDefault();
    canvas.setPointerCapture(event.pointerId);
    aim.dragging = true;
    setAim(event);
  });
  canvas.addEventListener('pointermove', (event) => { if (aim.dragging) setAim(event); });
  const release = () => {
    if (!aim.dragging) return;
    aim.dragging = false;
    if (aim.power < 0.05) return;            // a tap is not a shot
    socket.send('match.action', {
      match: current.id, action: 'shoot',
      payload: { angle: aim.angle, power: aim.power },
    });
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', () => { aim.dragging = false; });

  function paintReadout() {
    els.readout.textContent = myTurn()
      ? `${Math.round(aim.angle)}° · ${Math.round(aim.power * 100)} %`
      : '';
  }

  /* --- drawing ---------------------------------------------------------- */
  function drawCourt(hoopX) {
    const boardX = hoopX + court.board_offset;
    ctx.fillStyle = COURT_BG;
    ctx.fillRect(0, 0, court.w, court.h);

    // Floor and the line you shoot from.
    ctx.fillStyle = LINE;
    ctx.fillRect(0, court.floor, court.w, PX);
    ctx.fillRect(snap(court.shoot_x), court.floor - 3 * PX, PX, 3 * PX);

    // Post and backboard.
    ctx.fillRect(snap(boardX), snap(court.rim_y), PX, court.floor - court.rim_y);
    ctx.fillStyle = NET;
    ctx.fillRect(snap(boardX), snap(court.board_top), PX * 1.5, court.rim_y - court.board_top);

    // Ring, drawn as a flat bar seen from the side, plus a pixel net.
    ctx.fillStyle = RIM;
    ctx.fillRect(snap(hoopX - court.rim_half), snap(court.rim_y), snap(court.rim_half * 2), PX);
    ctx.fillStyle = 'rgba(242,237,224,.45)';
    for (let i = 0; i <= 4; i += 1) {
      const t = i / 4;
      const x = hoopX - court.rim_half + t * court.rim_half * 2;
      const inset = Math.sin(t * Math.PI) * 4 * PX;
      ctx.fillRect(snap(x), snap(court.rim_y + PX), PX, snap(9 * PX - inset));
    }
  }

  function drawBall(x, y) {
    ctx.fillStyle = BALL;
    const r = court.ball;
    ctx.fillRect(snap(x - r), snap(y - r), snap(r * 2), snap(r * 2));
    ctx.fillStyle = 'rgba(15,24,19,.55)';
    ctx.fillRect(snap(x - r), snap(y - PX / 2), snap(r * 2), PX);
  }

  function drawAim() {
    const length = 30 * PX + aim.power * 40 * PX;
    const rad = (aim.angle * Math.PI) / 180;
    ctx.fillStyle = 'rgba(242,201,76,.85)';
    for (let d = 8 * PX; d < length; d += 3 * PX) {
      ctx.fillRect(
        snap(court.shoot_x + Math.cos(rad) * d),
        snap(court.shoot_y - Math.sin(rad) * d),
        PX, PX,
      );
    }
  }

  function frame() {
    requestAnimationFrame(frame);
    const scale = canvas.width / court.w;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;

    const distance = replay?.distance ?? current.state.next.distance;
    drawCourt(court.shoot_x + distance);

    if (replay) {
      const point = replay.frames[Math.min(replayAt, replay.frames.length - 1)];
      // Faint trail of where it has been, so a shot reads as an arc.
      ctx.fillStyle = 'rgba(255,159,67,.28)';
      for (let i = 0; i < replayAt && i < replay.frames.length; i += 2) {
        ctx.fillRect(snap(replay.frames[i][0]), snap(replay.frames[i][1]), PX, PX);
      }
      drawBall(point[0], point[1]);
      replayAt += 1;
      if (replayAt > replay.frames.length + 25) replay = null;
    } else {
      drawBall(court.shoot_x, court.shoot_y);
      if (myTurn()) drawAim();
    }

    if (restText) {
      ctx.fillStyle = restMade ? INK[1] : BALL;
      ctx.font = `${7 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.fillText(restText, court.w / 2, court.h * 0.16);
    }
  }
  requestAnimationFrame(frame);

  /* --- state ------------------------------------------------------------ */
  function scoreboard(state) {
    const ids = Object.keys(state.state.tally);
    return ids.map((id, index) => {
      const tally = state.state.tally[id];
      const mine = id === String(state.you);
      return `<div class="score-side" style="--who:${INK[index % 2]}">
        <span class="eyebrow" style="margin:0">${mine ? 'Toi' : 'Ton duo'}</span>
        <strong>${tally.made} / ${state.state.per_player}</strong>
        <span class="muted mono">${tally.points} pts${tally.swishes ? ` · ${tally.swishes} swish` : ''}</span>
      </div>`;
    }).join('');
  }

  function render(state) {
    const previous = current.state.index;
    current = state;
    court = state.state.court;

    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (myTurn() ? 'À toi de tirer' : 'À ton duo');
    els.turn.className = `turn ${myTurn() ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(myTurn());

    const next = state.state.next;
    const wind = next.wind;
    els.conditions.textContent = state.status === 'finished'
      ? ''
      : `Distance ${Math.round(next.distance / 87 * 10) / 10} m` + (
        wind ? ` · vent ${wind > 0 ? '→' : '←'} ${Math.abs(wind)}` : ' · pas de vent');

    els.board.innerHTML = scoreboard(state);
    els.hint.textContent = myTurn()
      ? 'Glisse depuis le ballon vers le haut et vers l\'avant, puis lâche.'
      : 'Regarde son tir.';
    paintReadout();

    // A new shot arrived: replay it. Includes your own, so both screens show
    // the same ball at the same time.
    const last = state.state.last;
    if (last && state.state.index !== previous) {
      replay = last;
      replayAt = 0;
      restMade = Boolean(last.made);
      restText = last.made ? (last.swish ? 'SWISH !' : 'DEDANS !') : 'RATÉ';
      setTimeout(() => { restText = ''; }, 2200);
    }
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
