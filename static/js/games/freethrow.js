/* Lancer franc — a court, a drag-to-shoot control, and a replay.

   The browser simulates nothing. You drag to choose an angle and a power, the
   server flies the ball, and this file replays the frames it sends back. Both
   of you watch the same ball land.

   Three deliberate choices:

   · The basket is on the **right**, at the end of a full-width court, so the
     shot reads as a distance rather than as a lob at a post in the middle.
   · Wind is **visible**. Each tunnel is a band of drifting arrows drawn across
     the court; the ball is only pushed while it is inside one. Nothing about
     the air is hidden, so a miss is always your miss.
   · The verdict waits for the **ball to stop**. Announcing "dedans" at launch
     gave the result away before the shot was worth watching.

   The aiming guide is a short ray, not a predicted arc: drawing the real
   trajectory would turn a game of feel into a game of reading a line.
*/
const INK = ['#f0426b', '#4fbf6a'];
const SKY_TOP = '#16241c';
const SKY_LOW = '#0e1712';
const LINE = '#33513f';
const BALL = '#ff9f43';
const BALL_DARK = '#c9701d';
const NET = '#f2ede0';
const RIM = '#e03131';
const AIR = '#9ad7ff';
const GOLD = '#f2c94c';
const PX = 4;

const snap = (v) => Math.round(v / PX) * PX;
const lerp = (a, b, t) => a + (b - a) * t;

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
  const sparks = [];
  const trail = [];
  //  The replay. Driven by the clock, not by a frame counter: a browser pauses
  //  requestAnimationFrame in a hidden tab, and a counted replay would then sit
  //  frozen mid-flight forever — leaving the shot un-settled and the player
  //  unable to take another. With a clock, coming back just skips to the end.
  const FRAME_MS = 1000 / 60;   // frames were sampled at 60 per second
  let replay = null;
  let replayStart = 0;
  let replayAt = 0;
  //  The verdict, held back until the ball has finished moving.
  let verdict = null;
  let verdictAt = 0;
  let shake = 0;

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.imageSmoothingEnabled = false;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  // While a shot is in the air nobody may aim: the ball on screen is the truth
  // being replayed, and a second shot would land on top of it.
  const busy = () => replay !== null;
  const myTurn = () => current.state.turn === current.you
    && current.status !== 'finished' && !busy();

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
    aim.power = Math.max(0, Math.min(1, Math.hypot(dx, dy) / (court.w * 0.40)));
    paintReadout();
  }

  canvas.style.touchAction = 'none';
  canvas.addEventListener('pointerdown', (event) => {
    if (!myTurn()) return;
    event.preventDefault();
    try { canvas.setPointerCapture(event.pointerId); } catch { /* synthetic */ }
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
  function drawBackdrop() {
    const gradient = ctx.createLinearGradient(0, 0, 0, court.floor);
    gradient.addColorStop(0, SKY_TOP);
    gradient.addColorStop(1, SKY_LOW);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, court.w, court.h);
  }

  /** Wind tunnels: bands of drifting arrows. Drawn *behind* everything so the
   *  ball is never lost in them, and animated by the render clock. */
  function drawTunnels(tunnels, now) {
    (tunnels || []).forEach((tunnel, index) => {
      const top = tunnel.y - tunnel.h / 2;
      ctx.fillStyle = 'rgba(154,215,255,.07)';
      ctx.fillRect(0, snap(top), court.w, snap(tunnel.h));
      ctx.fillStyle = 'rgba(154,215,255,.16)';
      ctx.fillRect(0, snap(top), court.w, PX);
      ctx.fillRect(0, snap(top + tunnel.h) - PX, court.w, PX);

      // Chevrons sliding the way the air pushes. Speed shows strength.
      const dir = Math.sign(tunnel.dx) || 1;
      const speed = 40 + tunnel.power * 150;
      const gap = 26 * PX;
      const offset = ((now / 1000) * speed * dir) % gap;
      const rows = Math.max(1, Math.round(tunnel.h / (10 * PX)));
      ctx.fillStyle = AIR;
      for (let row = 0; row < rows; row += 1) {
        const y = snap(top + ((row + 0.5) * tunnel.h) / rows);
        for (let x = -gap; x < court.w + gap; x += gap) {
          const px = snap(x + offset + (index % 2 ? gap / 2 : 0));
          ctx.globalAlpha = 0.22 + tunnel.power * 0.35;
          // A three-pixel chevron pointing along the flow.
          ctx.fillRect(px, y - PX, 2 * PX, PX);
          ctx.fillRect(px + dir * 2 * PX, y - 2 * PX, PX, PX);
          ctx.fillRect(px + dir * 2 * PX, y, PX, PX);
        }
      }
      ctx.globalAlpha = 1;
    });
  }

  function drawCourt(hoopX) {
    const boardX = hoopX + court.board_offset;

    // Floor, with boards.
    ctx.fillStyle = LINE;
    ctx.fillRect(0, snap(court.floor), court.w, PX);
    ctx.globalAlpha = 0.35;
    for (let x = 0; x < court.w; x += 18 * PX) {
      ctx.fillRect(snap(x), snap(court.floor) + PX, PX, 3 * PX);
    }
    ctx.globalAlpha = 1;

    // The shooting mark you release from.
    ctx.fillStyle = GOLD;
    ctx.fillRect(snap(court.shoot_x) - 4 * PX, snap(court.floor) - PX, 8 * PX, PX);

    // Post and backboard, on the right.
    ctx.fillStyle = LINE;
    ctx.fillRect(snap(boardX), snap(court.rim_y), 2 * PX, court.floor - court.rim_y);
    ctx.fillStyle = NET;
    ctx.fillRect(snap(boardX), snap(court.board_top), 2 * PX, court.rim_y - court.board_top);
    // The square on the backboard, because every backboard has one.
    ctx.fillStyle = 'rgba(242,237,224,.35)';
    ctx.fillRect(snap(boardX) - 7 * PX, snap(court.rim_y) - 11 * PX, PX, 11 * PX);
    ctx.fillRect(snap(boardX) - 7 * PX, snap(court.rim_y) - 11 * PX, 7 * PX, PX);

    // Ring, seen from the side, plus a pixel net.
    ctx.fillStyle = RIM;
    ctx.fillRect(snap(hoopX - court.rim_half), snap(court.rim_y), snap(court.rim_half * 2), PX);
    ctx.fillStyle = 'rgba(242,237,224,.5)';
    for (let i = 0; i <= 5; i += 1) {
      const t = i / 5;
      const x = hoopX - court.rim_half + t * court.rim_half * 2;
      const inset = Math.sin(t * Math.PI) * 3 * PX;
      ctx.fillRect(snap(x), snap(court.rim_y + PX), PX, snap(10 * PX - inset));
    }
  }

  function drawBall(x, y, spin) {
    const r = court.ball;
    ctx.save();
    ctx.translate(snap(x), snap(y));
    ctx.fillStyle = BALL;
    ctx.fillRect(-snap(r), -snap(r), snap(r * 2), snap(r * 2));
    ctx.fillStyle = BALL_DARK;
    // Two seams that rotate with the flight — a ball that spins reads as a ball.
    const s = Math.round(Math.sin(spin) * r * 0.6);
    ctx.fillRect(-snap(r), snap(s) - PX / 2, snap(r * 2), PX);
    ctx.fillRect(snap(s) - PX / 2, -snap(r), PX, snap(r * 2));
    ctx.restore();
  }

  function drawAim() {
    const length = 26 * PX + aim.power * 46 * PX;
    const rad = (aim.angle * Math.PI) / 180;
    for (let d = 8 * PX; d < length; d += 3 * PX) {
      const t = d / length;
      ctx.globalAlpha = 1 - t * 0.65;
      ctx.fillStyle = GOLD;
      ctx.fillRect(
        snap(court.shoot_x + Math.cos(rad) * d),
        snap(court.shoot_y - Math.sin(rad) * d),
        PX, PX,
      );
    }
    ctx.globalAlpha = 1;
    // A power bar under the shooting mark, so the number is not the only cue.
    const w = 30 * PX;
    ctx.fillStyle = 'rgba(242,237,224,.18)';
    ctx.fillRect(snap(court.shoot_x - w / 2), snap(court.floor) + 5 * PX, w, PX * 1.5);
    ctx.fillStyle = GOLD;
    ctx.fillRect(snap(court.shoot_x - w / 2), snap(court.floor) + 5 * PX, snap(w * aim.power), PX * 1.5);
  }

  function burst(x, y, count, speed, life, color) {
    for (let i = 0; i < count; i += 1) {
      const a = Math.random() * Math.PI * 2;
      const s = speed * Math.random();
      sparks.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life, max: life, color });
    }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    const scale = canvas.width / court.w;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingEnabled = false;

    // A short shake when the ball drops in — the only screen motion in the game.
    if (shake > 0) {
      shake = Math.max(0, shake - 0.02);
      const k = shake * 5 * PX;
      ctx.translate(Math.round((Math.random() - 0.5) * k), Math.round((Math.random() - 0.5) * k));
    }

    const conditions = replay || current.state.next;
    const hoopX = court.shoot_x + (conditions.distance ?? current.state.next.distance);

    drawBackdrop();
    drawTunnels(conditions.tunnels, now);
    drawCourt(hoopX);

    if (replay) {
      const last = replay.frames.length - 1;
      const was = replayAt;
      replayAt = Math.floor((now - replayStart) / FRAME_MS);
      const index = Math.min(replayAt, last);
      const point = replay.frames[index];
      const next = replay.frames[Math.min(index + 1, last)];
      trail.push({ x: point[0], y: point[1] });
      if (trail.length > 26) trail.shift();

      ctx.fillStyle = BALL;
      trail.forEach((p, i) => {
        ctx.globalAlpha = (i / trail.length) * 0.35;
        ctx.fillRect(snap(p.x), snap(p.y), PX, PX);
      });
      ctx.globalAlpha = 1;
      drawBall(point[0], point[1], replayAt * 0.35);

      // `was < n <= replayAt` rather than equality: the clock can skip frames.
      if (was < last - 4 && replayAt >= last - 4 && replay.made) {
        burst(next[0], next[1], 22, 120, 0.7, GOLD);
        shake = 1;
      }
      if (replayAt > last + 12) {
        // Only now is the shot over — and only now does it get a verdict.
        settle(replay);
        replay = null;
        trail.length = 0;
      }
    } else {
      drawBall(court.shoot_x, court.shoot_y, 0);
      if (myTurn()) drawAim();
    }

    for (let i = sparks.length - 1; i >= 0; i -= 1) {
      const s = sparks[i];
      s.life -= 1 / 60;
      if (s.life <= 0) { sparks.splice(i, 1); continue; }
      s.x += s.vx / 60;
      s.y += s.vy / 60;
      ctx.globalAlpha = s.life / s.max;
      ctx.fillStyle = s.color;
      ctx.fillRect(snap(s.x), snap(s.y), PX, PX);
    }
    ctx.globalAlpha = 1;

    if (verdict && now < verdictAt) {
      ctx.globalAlpha = Math.min(1, (verdictAt - now) / 400);
      ctx.fillStyle = verdict.made ? INK[1] : BALL;
      ctx.font = `${8 * PX}px "Press Start 2P", monospace`;
      ctx.textAlign = 'center';
      ctx.fillText(verdict.text, court.w / 2, court.h * 0.2);
      ctx.globalAlpha = 1;
    }
  }
  requestAnimationFrame(frame);

  /** Called when the ball has stopped, never when it is launched. */
  function settle(shot) {
    verdict = {
      made: shot.made,
      text: shot.made ? (shot.swish ? 'SWISH !' : 'DEDANS !') : (shot.blown ? 'SOUFFLÉ' : 'RATÉ'),
    };
    verdictAt = performance.now() + 1800;
    els.hint.textContent = shot.made
      ? (shot.swish ? 'Rien que le filet.' : 'Dedans.')
      : (shot.blown ? "L'air l'a poussé." : 'À côté.');
  }

  /* --- state ------------------------------------------------------------ */
  function scoreboard(state) {
    return Object.keys(state.state.tally).map((id, index) => {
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

    const next = state.state.next;
    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (state.state.turn === state.you ? 'À toi de tirer' : 'À ton duo');
    els.turn.className = `turn ${state.state.turn === state.you ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(state.state.turn === state.you);

    const metres = Math.round((next.distance / 87) * 10) / 10;
    els.conditions.textContent = state.status === 'finished'
      ? ''
      : `${metres} m` + (next.tunnels.length
        ? ` · ${next.tunnels.length} couloir${next.tunnels.length > 1 ? 's' : ''} d'air`
        : ' · air calme');

    els.board.innerHTML = scoreboard(state);
    if (!busy()) {
      els.hint.textContent = state.state.turn === state.you && state.status !== 'finished'
        ? 'Glisse depuis le ballon vers le haut et vers l\'avant, puis lâche.'
        : 'Regarde son tir.';
    }
    paintReadout();

    // A new shot arrived: replay it. Includes your own, so both screens show
    // the same ball at the same time. The verdict comes when it lands.
    const last = state.state.last;
    if (last && state.state.index !== previous) {
      replay = last;
      replayStart = performance.now();
      replayAt = 0;
      trail.length = 0;
      verdict = null;
      els.hint.textContent = 'Le ballon est en l\'air…';
    }
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
