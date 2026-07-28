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
const C = {
  hallTop: '#101d16', hallLow: '#0a1410',
  panel: '#16261d', panelLine: '#1e3227',
  windowGlow: '#e8dfae', windowFrame: '#2a4133',
  // Deliberately muted for a wood floor: the ball is the only orange thing that
  // matters, and a bright parquet was competing with it for the eye.
  wood: '#54402a', woodHi: '#664e33', woodLo: '#3a2c1d',
  woodSheen: 'rgba(242,237,224,.05)',
  chalk: 'rgba(242,237,224,.22)',
  steel: '#8d9c92', steelHi: '#b9c8bd', steelLo: '#4e5a52',
  glass: 'rgba(154,215,255,.10)',
  ball: '#ff9f43', ballHi: '#ffcb8a', ballLo: '#b9601a', seam: '#6d3208',
  net: '#f2ede0',
  rim: '#e8462f', rimHi: '#ff7d5f', rimLo: '#9b2412',
  air: '#9ad7ff',
  gold: '#f2c94c',
  shadow: 'rgba(4,10,7,.5)',
};
const PX = 4;

const snap = (v) => Math.round(v / PX) * PX;

/** A filled circle made of pixel rows — the app is pixel art, so a smooth arc
 *  here would read as a rendering bug rather than as a ball. */
function pixelDisc(ctx, cx, cy, r, fill) {
  ctx.fillStyle = fill;
  for (let y = -r; y <= r; y += PX) {
    const half = Math.sqrt(Math.max(0, r * r - y * y));
    if (half < PX / 2) continue;
    ctx.fillRect(snap(cx - half), snap(cy + y), snap(half * 2) || PX, PX);
  }
}

/** A hollow pixel ellipse — the ring, seen from slightly above. */
function pixelRing(ctx, cx, cy, rx, ry, fill, thickness = PX) {
  ctx.fillStyle = fill;
  for (let a = 0; a < Math.PI * 2; a += 0.06) {
    ctx.fillRect(snap(cx + Math.cos(a) * rx), snap(cy + Math.sin(a) * ry),
                 thickness, thickness);
  }
}

export function mountFreeThrow({ root, bus, socket, bootstrap }) {
  const canvas = root.querySelector('[data-ft="court"]');
  const ctx = canvas.getContext('2d');
  const els = {
    turn: root.querySelector('[data-ft="turn"]'),
    conditions: root.querySelector('[data-ft="conditions"]'),
    board: root.querySelector('[data-ft="board"]'),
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
  let swing = 0;                // the net's wobble, and the rim's jolt with it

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
  const live = () => current.status !== 'finished' && !busy();
  const mine = () => current.state.turn === current.you && live();
  //: In the placing modes a turn is two moves — put the hoop down, then shoot —
  //: and they belong to different people. `phase` says which is owed.
  const placing = () => mine() && current.state.phase === 'place';
  const myTurn = () => mine() && current.state.phase !== 'place';

  /* --- aiming: drag from the ball --------------------------------------- */
  function toWorld(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * court.w,
      y: ((event.clientY - rect.top) / rect.height) * court.h,
    };
  }

  //: Where the finger is, as the 0…1 the `place` action wants. The legal span
  //: comes from the server (`court.place_lo/hi`) so the tap and the physics
  //: agree about where a hoop may stand.
  let ghost = null;
  function spotOf(event) {
    const x = toWorld(event).x;
    return Math.max(0, Math.min(1, (x - court.place_lo) / (court.place_hi - court.place_lo)));
  }

  function setAim(event) {
    const p = toWorld(event);
    const dx = p.x - court.shoot_x;
    const dy = court.shoot_y - p.y;          // up is positive here
    // Only forward-and-up drags mean anything; a backwards drag is a slip.
    aim.angle = Math.max(5, Math.min(88, (Math.atan2(Math.max(dy, 0), Math.max(dx, 1)) * 180) / Math.PI));
    aim.power = Math.max(0, Math.min(1, Math.hypot(dx, dy) / (court.w * 0.40)));
  }

  canvas.style.touchAction = 'none';
  canvas.addEventListener('pointerdown', (event) => {
    // Placing is a drag along the floor, not a drag from the ball: the hoop
    // follows the finger between the two posts and plants where it lifts.
    if (placing()) {
      event.preventDefault();
      try { canvas.setPointerCapture(event.pointerId); } catch { /* synthetic */ }
      ghost = spotOf(event);
      return;
    }
    if (!myTurn()) return;
    event.preventDefault();
    try { canvas.setPointerCapture(event.pointerId); } catch { /* synthetic */ }
    aim.dragging = true;
    setAim(event);
  });
  canvas.addEventListener('pointermove', (event) => {
    if (ghost !== null) { ghost = spotOf(event); return; }
    if (aim.dragging) setAim(event);
  });
  const release = () => {
    if (ghost !== null) {
      socket.send('match.action', {
        match: current.id, action: 'place', payload: { spot: ghost },
      });
      ghost = null;
      return;
    }
    if (!aim.dragging) return;
    aim.dragging = false;
    if (aim.power < 0.05) return;            // a tap is not a shot
    socket.send('match.action', {
      match: current.id, action: 'shoot',
      payload: { angle: aim.angle, power: aim.power },
    });
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', () => { aim.dragging = false; ghost = null; });


  /* --- the gym, painted once --------------------------------------------- */
  //  The hall never changes, and it is a few thousand blocks of parquet grain
  //  and brickwork. Painted into an offscreen layer and blitted each frame.
  let hall = null;
  let hallKey = '';

  function buildHall() {
    const key = `${court.w}x${court.h}x${court.floor}`;
    if (hallKey === key && hall) return;
    hallKey = key;
    hall = document.createElement('canvas');
    hall.width = court.w;
    hall.height = court.h;
    const g = hall.getContext('2d');
    g.imageSmoothingEnabled = false;

    const gradient = g.createLinearGradient(0, 0, 0, court.floor);
    gradient.addColorStop(0, C.hallTop);
    gradient.addColorStop(1, C.hallLow);
    g.fillStyle = gradient;
    g.fillRect(0, 0, court.w, court.h);

    // The back wall: breeze-block courses, and a row of high windows with the
    // evening still in them. This is the whole reason the court reads as a place
    // rather than as a dark rectangle.
    const wallBottom = court.floor - 2 * PX;
    for (let y = 0; y < wallBottom; y += 6 * PX) {
      g.fillStyle = (y / (6 * PX)) % 2 ? C.panel : C.panelLine;
      g.fillRect(0, snap(y), court.w, 6 * PX - PX);
      g.fillStyle = 'rgba(4,10,7,.25)';
      g.fillRect(0, snap(y) + 6 * PX - PX, court.w, PX);
    }
    const winY = 14 * PX;
    const winH = 16 * PX;
    for (let x = 12 * PX; x < court.w - 20 * PX; x += 34 * PX) {
      g.fillStyle = C.windowFrame;
      g.fillRect(snap(x) - PX, winY - PX, 22 * PX + 2 * PX, winH + 2 * PX);
      g.fillStyle = C.windowGlow;
      g.globalAlpha = 0.16;
      g.fillRect(snap(x), winY, 22 * PX, winH);
      g.globalAlpha = 1;
      g.fillStyle = C.windowFrame;
      g.fillRect(snap(x + 11 * PX), winY, PX, winH);       // mullion
      g.fillRect(snap(x), winY + 8 * PX, 22 * PX, PX);     // transom
      // A pool of light spilling down the wall under each window.
      for (let i = 0; i < 7; i += 1) {
        g.fillStyle = `rgba(232,223,174,${0.05 - i * 0.006})`;
        g.fillRect(snap(x - i * PX), winY + winH + i * 3 * PX,
                   22 * PX + i * 2 * PX, 3 * PX);
      }
    }

    // Parquet: boards running the length of the court, in three tones, with the
    // butt joints staggered like real flooring.
    const deep = court.h - court.floor;
    for (let row = 0; row * 5 * PX < deep; row += 1) {
      const y = court.floor + row * 5 * PX;
      const shift = (row % 2) * 15 * PX;
      for (let x = -shift; x < court.w; x += 30 * PX) {
        const tone = [C.wood, C.woodHi, C.woodLo][(row + Math.round(x / (30 * PX))) % 3];
        g.fillStyle = tone;
        g.fillRect(snap(x), snap(y), 30 * PX - PX, 5 * PX - PX);
        g.fillStyle = 'rgba(30,18,8,.35)';
        g.fillRect(snap(x) + 30 * PX - PX, snap(y), PX, 5 * PX);
      }
      // A sheen across the varnish, strongest nearest the wall.
      g.fillStyle = C.woodSheen;
      if (row < 3) g.fillRect(0, snap(y), court.w, PX);
    }
    // The line where the wall meets the floor, and its skirting.
    g.fillStyle = C.steelLo;
    g.fillRect(0, snap(court.floor) - 2 * PX, court.w, 2 * PX);
    g.fillStyle = C.chalk;
    g.fillRect(0, snap(court.floor), court.w, PX);

    // Distance marks on the parquet, one every two metres (≈87 units to the
    // metre), so "6,8 m" in the HUD has something to mean on the floor.
    const metre = 87;
    for (let m = 2; m * metre < court.w - court.shoot_x; m += 2) {
      const x = court.shoot_x + m * metre;
      g.fillStyle = C.chalk;
      g.fillRect(snap(x), snap(court.floor) + 3 * PX, PX, 3 * PX);
      g.font = `${2.5 * PX}px "JetBrains Mono", monospace`;
      g.fillStyle = 'rgba(242,237,224,.30)';
      g.textAlign = 'center';
      g.fillText(`${m}`, snap(x), snap(court.floor) + 10 * PX);
    }
    g.textAlign = 'left';

    // The key: a lighter run of floor from the mark to under the basket. Seen
    // from the side a free-throw arc is just a squiggle, so the marking that
    // survives the projection is the painted lane.
    g.fillStyle = 'rgba(242,237,224,.045)';
    g.fillRect(snap(court.shoot_x), snap(court.floor) + PX,
               court.w - snap(court.shoot_x), court.h - court.floor);
    g.fillStyle = C.chalk;
    g.fillRect(snap(court.shoot_x), snap(court.floor) + PX, PX, court.h - court.floor);
    // …and the mark you release from.
    g.fillStyle = C.gold;
    g.fillRect(snap(court.shoot_x) - 5 * PX, snap(court.floor) - PX, 10 * PX, 2 * PX);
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
      const gap = 30 * PX;
      const offset = ((now / 1000) * speed * dir) % gap;
      const rows = Math.max(1, Math.round(tunnel.h / (14 * PX)));
      ctx.fillStyle = C.air;
      for (let row = 0; row < rows; row += 1) {
        const y = snap(top + ((row + 0.5) * tunnel.h) / rows);
        for (let x = -gap; x < court.w + gap; x += gap) {
          const px = snap(x + offset + (index % 2 ? gap / 2 : 0));
          ctx.globalAlpha = 0.3 + tunnel.power * 0.45;
          // An arrow: a shaft with a barbed head, pointing along the flow. Big
          // enough to read at a glance — a three-pixel tick did not.
          ctx.fillRect(px, y - PX / 2, 7 * PX, PX);
          for (let i = 1; i <= 3; i += 1) {
            const hx = px + (dir > 0 ? 7 * PX : 0) - (dir > 0 ? i * PX : -i * PX + PX);
            ctx.fillRect(hx, y - PX / 2 - i * PX, PX, PX);
            ctx.fillRect(hx, y - PX / 2 + i * PX, PX, PX);
          }
        }
      }
      ctx.globalAlpha = 1;
    });
  }

  /** The floor a placed hoop may stand on, marching while you choose.
   *
   *  It is drawn because a placer's first move is otherwise to drag past the
   *  end of the range and watch the basket stop dead somewhere they did not
   *  point at — the limits have to be visible *before* they are hit. */
  function drawPlaceStrip(now) {
    const march = Math.floor(now / 70) % 4;
    const y = court.floor - 3 * PX;
    ctx.globalAlpha = 0.55;
    ctx.fillStyle = C.gold;
    for (let i = 0; court.place_lo + i * PX <= court.place_hi; i += 1) {
      if ((i + march) % 4 === 0) continue;
      ctx.fillRect(snap(court.place_lo + i * PX), snap(y), PX, PX);
    }
    ctx.globalAlpha = 1;
    // The two ends, so "this far and no further" is a mark and not a fade.
    for (const x of [court.place_lo, court.place_hi]) {
      ctx.fillRect(snap(x), snap(y - 3 * PX), PX, 7 * PX);
    }
  }

  /** The hoop. Drawn in three layers — back rim, net, front rim — so the ball
   *  can be painted between them and actually pass *through* the ring instead
   *  of sliding over a red line. `swing` is the net's wobble, `jolt` the rim's. */
  function drawHoop(hoopX, { behind, swing = 0, jolt = 0 }) {
    const boardX = hoopX + court.board_offset;
    const rx = court.rim_half;
    const ry = 3.2 * PX;                       // the ring's apparent squash
    const y = court.rim_y + Math.round(jolt * 2 * PX);

    if (behind) {
      // Backboard: steel frame, tinted glass, the painted square, and the arm
      // bracing it back to the wall.
      const bw = 3 * PX;
      const bh = court.rim_y - court.board_top + 6 * PX;
      ctx.fillStyle = C.shadow;
      ctx.fillRect(snap(boardX) + PX, snap(court.board_top) + PX, bw, bh);
      ctx.fillStyle = C.glass;
      ctx.fillRect(snap(boardX) - 9 * PX, snap(court.board_top), 9 * PX, bh);
      ctx.fillStyle = C.steelHi;
      ctx.fillRect(snap(boardX), snap(court.board_top), bw, bh);
      ctx.fillStyle = C.steelLo;
      ctx.fillRect(snap(boardX) + bw - PX, snap(court.board_top), PX, bh);
      // The square every backboard has, plus the rim's mounting plate.
      ctx.fillStyle = 'rgba(242,237,224,.45)';
      ctx.fillRect(snap(boardX) - 9 * PX, snap(court.rim_y) - 12 * PX, PX, 12 * PX);
      ctx.fillRect(snap(boardX) - 9 * PX, snap(court.rim_y) - 12 * PX, 9 * PX, PX);
      // The stanchion: a post immediately behind the board, running down to a
      // plate on the parquet, with a diagonal brace from the top of the board
      // into it. A support has to land on something and be attached to something.
      const postX = snap(boardX) + bw;
      const postTop = snap(court.rim_y) - 6 * PX;
      ctx.fillStyle = C.steelLo;
      ctx.fillRect(postX, postTop, 3 * PX, snap(court.floor) - postTop);
      ctx.fillStyle = C.steel;
      ctx.fillRect(postX, postTop, PX, snap(court.floor) - postTop);
      ctx.fillStyle = C.steelLo;
      ctx.fillRect(postX - 3 * PX, snap(court.floor) - 2 * PX, 9 * PX, 2 * PX);
      // The brace: board top → post, so both ends touch metal.
      const braceFrom = { x: snap(boardX) + bw, y: snap(court.board_top) + 2 * PX };
      const braceTo = { x: postX + PX, y: postTop + 10 * PX };
      for (let i = 0; i <= 14; i += 1) {
        const p = i / 14;
        ctx.fillStyle = C.steelLo;
        ctx.fillRect(snap(braceFrom.x + (braceTo.x - braceFrom.x) * p),
                     snap(braceFrom.y + (braceTo.y - braceFrom.y) * p), PX, PX);
      }
      // Back half of the ring, and the collar joining it to the board.
      pixelRing(ctx, hoopX, y, rx, ry, C.rimLo);
      ctx.fillStyle = C.rimLo;
      ctx.fillRect(snap(hoopX + rx), snap(y) - PX, snap(boardX - hoopX - rx), 2 * PX);
      return;
    }

    // The net: eight cords in a diamond mesh, tapering to the throat, each row
    // swinging a little more than the one above it.
    const rows = 7;
    const cords = 9;
    for (let row = 0; row < rows; row += 1) {
      const t = row / (rows - 1);
      const wobble = Math.sin(swing * 6 - row * 0.7) * swing * 5 * PX;
      const spread = rx * (1 - t * 0.55);
      const yy = y + PX + t * 13 * PX;
      ctx.fillStyle = `rgba(242,237,224,${0.55 - t * 0.25})`;
      for (let c = 0; c < cords; c += 1) {
        const phase = (c / (cords - 1)) * 2 - 1;
        const x = hoopX + phase * spread + wobble * (1 - Math.abs(phase));
        ctx.fillRect(snap(x), snap(yy), PX, PX);
        // …and the cross-cords, offset every other row, which is what makes it
        // read as a mesh rather than as a comb.
        if (row % 2 === 0 && c < cords - 1) {
          const nx = hoopX + ((c + 0.5) / (cords - 1) * 2 - 1) * spread;
          ctx.fillRect(snap(nx + wobble * 0.5), snap(yy + 1.5 * PX), PX, PX);
        }
      }
    }

    // Front half of the ring, bright, with its highlight.
    pixelRing(ctx, hoopX, y, rx, ry, C.rim);
    ctx.fillStyle = C.rimHi;
    for (let a = Math.PI * 0.15; a < Math.PI * 0.85; a += 0.08) {
      ctx.fillRect(snap(hoopX + Math.cos(a) * rx), snap(y + Math.sin(a) * ry), PX, PX);
    }
  }

  function drawBall(x, y, spin) {
    const r = court.ball;
    // A shadow on the parquet, tightening as the ball comes down — the cheapest
    // and strongest depth cue there is.
    const drop = Math.max(0, Math.min(1, (court.floor - y) / (court.floor - court.rim_y)));
    ctx.globalAlpha = 0.4 * (1 - drop * 0.65);
    pixelDisc(ctx, x, court.floor + 1.5 * PX, r * (1.35 - drop * 0.5), C.shadow);
    ctx.globalAlpha = 1;

    pixelDisc(ctx, x, y, r, C.ballLo);
    pixelDisc(ctx, x, y, r - PX * 0.5, C.ball);
    pixelDisc(ctx, x - r * 0.34, y - r * 0.38, r * 0.34, C.ballHi);

    // Seams that rotate with the flight: one across the middle and two curved
    // ones either side, so the spin is legible.
    ctx.fillStyle = C.seam;
    const s = Math.sin(spin);
    for (let i = -r; i <= r; i += PX) {
      const half = Math.sqrt(Math.max(0, r * r - i * i));
      ctx.fillRect(snap(x + i), snap(y + s * half * 0.75), PX, PX);
      const bow = Math.cos(spin) * r * 0.55;
      if (Math.abs(i) < r * 0.92) {
        ctx.fillRect(snap(x + bow + Math.sin(i / r) * PX * 1.5), snap(y + i * 0.95), PX, PX);
      }
    }
  }

  /** Whoever is holding the ball. A silhouette, in the ink of the player whose
   *  turn it is — the release point is 2 m up, and a ball hanging there with
   *  nothing under it reads as a bug rather than as a shooter. */
  function drawShooter() {
    const x = snap(court.shoot_x);
    const feet = snap(court.floor);
    const mine = current.state.turn === current.you;
    const ink = mine ? INK[0] : INK[1];
    const dark = 'rgba(10,18,13,.9)';
    const skin = '#d9a877';

    // Proportioned against the court's own scale, not against PX. The release
    // point is 2 m up (≈176 units at 87 units to the metre), so a figure built
    // out of fixed pixel blocks came out about a metre tall and the arms had to
    // stretch absurdly to reach the ball. One body unit is a 22nd of the reach,
    // which puts the top of the head at ~1.85 m and the hands at the ball.
    const u = (feet - snap(court.shoot_y)) / 22;
    const at = (units) => snap(feet - units * u);

    pixelDisc(ctx, x, feet, 4 * u, C.shadow);

    // Legs and shoes.
    ctx.fillStyle = dark;
    ctx.fillRect(snap(x - 2.6 * u), at(9), snap(1.8 * u), snap(9 * u));
    ctx.fillRect(snap(x + 0.8 * u), at(9), snap(1.8 * u), snap(9 * u));
    ctx.fillRect(snap(x - 3.4 * u), at(1), snap(2.6 * u), snap(u));
    ctx.fillRect(snap(x + 0.8 * u), at(1), snap(2.6 * u), snap(u));

    // Shirt, shoulders a shade wider than the waist.
    ctx.fillStyle = ink;
    ctx.fillRect(snap(x - 2.6 * u), at(16), snap(5.2 * u), snap(7 * u));
    ctx.fillRect(snap(x - 3.2 * u), at(15.4), snap(6.4 * u), snap(3 * u));
    ctx.fillStyle = 'rgba(255,255,255,.18)';
    ctx.fillRect(snap(x - 2.6 * u), at(16), snap(5.2 * u), snap(0.7 * u));

    // Head, turned toward the basket.
    ctx.fillStyle = skin;
    ctx.fillRect(snap(x - 1.4 * u), at(20), snap(3 * u), snap(4 * u));
    ctx.fillStyle = dark;
    ctx.fillRect(snap(x - 1.4 * u), at(20), snap(3 * u), snap(0.9 * u));   // hair
    ctx.fillRect(snap(x + 0.9 * u), at(18.4), snap(0.7 * u), snap(0.7 * u)); // eye

    // Both arms, drawn *to the ball* rather than at a guessed angle — the whole
    // point of the figure is that it is holding the thing above it.
    const shoulder = { x: snap(x + 1.6 * u), y: at(15) };
    const target = { x: snap(court.shoot_x), y: snap(court.shoot_y) + court.ball };
    const steps = 8;
    const thick = Math.max(PX, Math.round(u * 0.9));
    for (let i = 0; i <= steps; i += 1) {
      const p = i / steps;
      const ax = shoulder.x + (target.x - shoulder.x) * p;
      const ay = shoulder.y + (target.y - shoulder.y) * p;
      ctx.fillStyle = p > 0.8 ? skin : ink;
      ctx.fillRect(snap(ax), snap(ay), thick, thick);                 // near arm
      ctx.fillRect(snap(ax - 1.6 * u), snap(ay + 0.6 * u), thick, thick);  // far arm
    }
  }

  function drawAim() {
    const length = 26 * PX + aim.power * 46 * PX;
    const rad = (aim.angle * Math.PI) / 180;
    for (let d = 8 * PX; d < length; d += 3 * PX) {
      const t = d / length;
      ctx.globalAlpha = 1 - t * 0.65;
      ctx.fillStyle = C.gold;
      ctx.fillRect(
        snap(court.shoot_x + Math.cos(rad) * d),
        snap(court.shoot_y - Math.sin(rad) * d),
        PX, PX,
      );
    }
    // An arrowhead, so the ray has a direction rather than just a slope.
    ctx.globalAlpha = 0.9;
    const hx = court.shoot_x + Math.cos(rad) * length;
    const hy = court.shoot_y - Math.sin(rad) * length;
    [[-0.6, 1], [-0.6, -1]].forEach(([back, side]) => {
      for (let i = 1; i <= 3; i += 1) {
        ctx.fillRect(snap(hx + Math.cos(rad + side * 2.4) * i * 2 * PX + back),
                     snap(hy - Math.sin(rad + side * 2.4) * i * 2 * PX), PX, PX);
      }
    });
    ctx.globalAlpha = 1;

    // A dialled gauge under the mark: power as a filling bar, angle written on
    // it. The bar turns raspberry past the point where the shot flies long.
    const w = 34 * PX;
    const x0 = snap(court.shoot_x - w / 2);
    const y0 = snap(court.floor) + 6 * PX;
    ctx.fillStyle = 'rgba(4,10,7,.55)';
    ctx.fillRect(x0 - PX, y0 - PX, w + 2 * PX, 4 * PX);
    ctx.fillStyle = 'rgba(242,237,224,.16)';
    ctx.fillRect(x0, y0, w, 2 * PX);
    ctx.fillStyle = aim.power > 0.88 ? INK[0] : C.gold;
    ctx.fillRect(x0, y0, snap(w * aim.power), 2 * PX);
    // Tick marks every 25 %.
    ctx.fillStyle = 'rgba(4,10,7,.5)';
    for (let i = 1; i < 4; i += 1) ctx.fillRect(x0 + snap((w * i) / 4), y0, PX, 2 * PX);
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
    let hoopX = court.shoot_x + (conditions.distance ?? current.state.next.distance);
    // While you are placing, the hoop stands wherever your finger is: choosing
    // that number *is* the move, so drawing the basket anywhere else during it
    // shows the one number the placer is in the middle of replacing.
    if (placing() && ghost !== null) {
      hoopX = court.place_lo + (court.place_hi - court.place_lo) * ghost;
    }

    buildHall();
    ctx.drawImage(hall, 0, 0);
    if (placing()) drawPlaceStrip(now);
    drawTunnels(conditions.tunnels, now);
    // Behind the ball: the board and the back of the ring.
    drawHoop(hoopX, { behind: true, jolt: swing });

    if (replay) {
      const last = replay.frames.length - 1;
      const was = replayAt;
      replayAt = Math.floor((now - replayStart) / FRAME_MS);
      const index = Math.min(replayAt, last);
      const point = replay.frames[index];
      const next = replay.frames[Math.min(index + 1, last)];
      trail.push({ x: point[0], y: point[1] });
      if (trail.length > 30) trail.shift();

      // A comet, not a dotted line: the tail thins and fades toward the back.
      trail.forEach((p, i) => {
        const t = i / trail.length;
        ctx.globalAlpha = t * 0.42;
        pixelDisc(ctx, p.x, p.y, Math.max(PX, court.ball * t * 0.7), C.ball);
      });
      ctx.globalAlpha = 1;
      drawBall(point[0], point[1], replayAt * 0.32);

      // `was < n <= replayAt` rather than equality: the clock can skip frames.
      if (was < last - 4 && replayAt >= last - 4) {
        if (replay.made) {
          burst(next[0], next[1], 26, 140, 0.75, C.gold);
          swing = 1;
          shake = replay.swish ? 0.5 : 1;
        } else {
          burst(next[0], next[1], 10, 90, 0.5, C.rimHi);
        }
      }
      if (replayAt > last + 12) {
        // Only now is the shot over — and only now does it get a verdict.
        settle(replay);
        replay = null;
        trail.length = 0;
      }
    } else {
      drawShooter();
      drawBall(court.shoot_x, court.shoot_y, 0);
      if (myTurn()) drawAim();
    }

    // …and in front of it: the net and the near side of the ring, so a ball
    // going in visibly disappears behind the cords.
    drawHoop(hoopX, { behind: false, swing, jolt: swing });
    swing = Math.max(0, swing - 0.022);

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
      ctx.fillStyle = verdict.made ? INK[1] : C.ball;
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
    const placingNow = state.state.phase === 'place';
    if (placingNow) {
      els.turn.textContent = state.status === 'finished' ? 'Partie terminée'
        : (state.state.turn === state.you ? 'Pose le panier' : 'Ton duo pose le panier');
    }
    els.turn.className = `turn ${state.state.turn === state.you ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(state.state.turn === state.you);

    const metres = Math.round((next.distance / 87) * 10) / 10;
    // The round is the unit, not the shot: the conditions belong to it, and
    // saying so is what makes "you both get the same ball" visible rather than
    // something the player has to take on faith.
    els.conditions.textContent = state.status === 'finished'
      ? ''
      : `Manche ${state.state.round}/${state.state.rounds} · ${metres} m` + (next.tunnels.length
        ? ` · ${next.tunnels.length} couloir${next.tunnels.length > 1 ? 's' : ''} d'air`
        : ' · air calme');

    els.board.innerHTML = scoreboard(state);
    if (!busy()) {
      const opens = state.state.opens_round;
      const yours = state.state.turn === state.you;
      els.hint.textContent = state.status === 'finished' ? ''
        : placingNow
          ? (yours ? 'Glisse le panier le long du terrain, puis lâche : ton duo tirera de là.'
                   : 'Ton duo place le panier pour ton tir.')
          : yours
            ? 'Glisse depuis le ballon vers le haut et vers l\'avant, puis lâche.'
              + (state.state.placed ? ' Ton duo a choisi cette distance.'
                : (opens ? ' Ton duo aura exactement le même tir.' : ' Même air que son tir.'))
            : (state.state.placed ? 'Regarde le tir que tu lui as donné.'
              : (opens ? 'Regarde son tir — tu auras exactement le même.'
                       : 'Ton duo tire dans le même air que toi.'));
    }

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
