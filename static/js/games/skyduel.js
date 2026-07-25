/* Duel aérien — renderer + input.
   The server owns the truth at 20 snapshots a second; the canvas runs at
   display rate and interpolates between the last two snapshots, so nothing
   ever teleports or strobes. Planes are drawn as shapes with a heading, a
   contrail and a banking roll — no dots. */
const W = 1600;
const H = 900;
// Verger inks, in step with duo.css: raspberry then leaf.
const INK = ['#f0426b', '#4fbf6a'];
const SKY = '#0f1813';
const STAR = '#8fae97';
const SPARK = '#f2c94c';

const lerp = (a, b, t) => a + (b - a) * t;
// The world wraps, so interpolation must take the short way round.
const lerpWrap = (a, b, t, size) => {
  let d = b - a;
  if (d > size / 2) d -= size;
  if (d < -size / 2) d += size;
  return (a + d * t + size) % size;
};

export function mountSkyDuel({ canvas, matchId, you, veil }) {
  const ctx = canvas.getContext('2d');

  /* The sky only runs with two pilots in it. Without this the canvas just sat
     empty and the game read as broken; now the server's arena.waiting drives
     a plain "waiting for your partner" panel. */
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
  const stars = Array.from({ length: 140 }, () => ({
    x: Math.random() * W, y: Math.random() * H,
    r: Math.random() * 1.4 + 0.3, depth: Math.random() * 0.7 + 0.3,
  }));
  const trails = new Map();
  const particles = [];

  let prev = null;
  let next = null;
  let prevAt = 0;
  let nextAt = 0;
  const input = { turn: 0, thrust: 0, firing: false };
  const keys = new Set();

  function resize() {
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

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
        winner == null ? 'Égalité !' : (winner === you ? 'Tu gagnes ce duel ✦' : 'Ton duo gagne ce duel'),
        'Le score part au tableau.',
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
  });

  function handleEvent(event) {
    if (event.t === 'hit' || event.t === 'down') {
      const count = event.t === 'down' ? 46 : 10;
      for (let i = 0; i < count; i += 1) {
        const angle = Math.random() * Math.PI * 2;
        const speed = (event.t === 'down' ? 260 : 90) * Math.random();
        particles.push({
          x: event.x, y: event.y,
          vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed,
          life: event.t === 'down' ? 1.1 : 0.4, max: event.t === 'down' ? 1.1 : 0.4,
        });
      }
    }
  }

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
  // Touch: left half steers, right half is thrust + fire.
  canvas.addEventListener('pointerdown', (event) => {
    const rect = canvas.getBoundingClientRect();
    if (event.clientX - rect.left < rect.width / 2) keys.add(event.clientY - rect.top < rect.height / 2 ? 'left' : 'right');
    else { keys.add('thrust'); keys.add('fire'); }
    readKeys();
  });
  window.addEventListener('pointerup', () => { keys.clear(); readKeys(); });

  setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'arena.input', payload: input }));
  }, 50);

  function drawPlane(plane, ink, alpha) {
    ctx.save();
    ctx.translate(plane.x, plane.y);
    ctx.rotate(plane.a);
    ctx.globalAlpha = alpha;
    ctx.fillStyle = ink;
    ctx.beginPath();
    ctx.moveTo(20, 0);
    ctx.lineTo(-6, -7);
    ctx.lineTo(-14, -4);
    ctx.lineTo(-10, 0);
    ctx.lineTo(-14, 4);
    ctx.lineTo(-6, 7);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = 'rgba(15,24,19,.8)';
    ctx.fillRect(-2, -2.4, 8, 4.8);
    ctx.restore();
  }

  function draw(now) {
    requestAnimationFrame(draw);
    if (!next) return;
    const span = Math.max(nextAt - prevAt, 1);
    const t = Math.min((now - nextAt) / span + 1, 1.4);
    const scale = canvas.width / W;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, W, H);

    ctx.fillStyle = SKY;
    ctx.fillRect(0, 0, W, H);
    stars.forEach((star) => {
      ctx.globalAlpha = 0.25 + star.depth * 0.5;
      ctx.fillStyle = STAR;
      ctx.fillRect(star.x, star.y, star.r, star.r);
    });
    ctx.globalAlpha = 1;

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
        if (trail.length > 26) trail.shift();
        trails.set(plane.id, trail);
        ctx.strokeStyle = ink;
        ctx.lineWidth = 2;
        trail.forEach((point, i) => {
          if (i === 0) return;
          const p0 = trail[i - 1];
          if (Math.hypot(point.x - p0.x, point.y - p0.y) > 100) return; // wrapped
          ctx.globalAlpha = (i / trail.length) * 0.35;
          ctx.beginPath();
          ctx.moveTo(p0.x, p0.y);
          ctx.lineTo(point.x, point.y);
          ctx.stroke();
        });
        ctx.globalAlpha = 1;
        drawPlane(view, ink, 1);
      } else {
        trails.delete(plane.id);
      }

      ctx.fillStyle = ink;
      ctx.globalAlpha = 0.85;
      const barX = index === 0 ? 40 : W - 240;
      ctx.fillRect(barX, 40, 200 * (plane.hp / 100), 8);
      ctx.globalAlpha = 0.2;
      ctx.fillRect(barX, 40, 200, 8);
      ctx.globalAlpha = 1;
    });

    next.bullets.forEach((bullet) => {
      const index = next.planes.findIndex((p) => p.id === bullet.o);
      ctx.fillStyle = INK[index % INK.length];
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, 2.6, 0, Math.PI * 2);
      ctx.fill();
    });

    for (let i = particles.length - 1; i >= 0; i -= 1) {
      const particle = particles[i];
      particle.life -= 1 / 60;
      if (particle.life <= 0) { particles.splice(i, 1); continue; }
      particle.x += particle.vx / 60;
      particle.y += particle.vy / 60;
      ctx.globalAlpha = particle.life / particle.max;
      ctx.fillStyle = SPARK;
      ctx.fillRect(particle.x, particle.y, 3, 3);
    }
    ctx.globalAlpha = 1;
  }
  requestAnimationFrame(draw);

  return { close: () => ws.close() };
}
