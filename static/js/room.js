/* Room shell: wires the socket, the line, both mascots and the chat together.
   One animation frame loop drives every moving thing on the page. */
import { createBus } from './bus.js';
import { RoomSocket } from './socket.js';
import { Mascot } from './mascot.js';
import { Line } from './line.js';
import { mountChat, mountFloaters } from './chat.js';

export function bootRoom({ stageEl, chatEl, you }) {
  const bus = createBus();
  const socket = new RoomSocket('/ws/room/', bus);
  const mascots = new Map();
  const names = {};
  let line = null;
  let ready = false;

  const layer = stageEl.querySelector('.mascot-layer');
  line = new Line(stageEl.querySelector('svg'));

  bus.on('room.ready', (payload) => {
    layer.innerHTML = '';
    mascots.clear();
    payload.members.forEach((member, index) => {
      names[member.id] = member.name;
      const mascot = new Mascot({
        root: layer,
        skin: member.mascot,
        ink: member.ink === 'ink-two' ? 'var(--ink-two)' : 'var(--ink-one)',
        mirrored: member.id !== you,
      });
      mascots.set(member.id, mascot);
    });
    ready = true;
    bus.emit('room.members', payload.members);
  });

  // Your mascot walks to where you tap on the stage; the partner sees it move.
  stageEl.addEventListener('pointerdown', (event) => {
    const mine = mascots.get(you);
    if (!mine) return;
    const rect = stageEl.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width;
    const y = (event.clientY - rect.top) / rect.height;
    mine.moveTo(x, y);
    socket.send('mascot.move', { x, y, facing: mine.facing });
  });

  bus.on('mascot.move', ({ user, x, y, facing }) => mascots.get(user)?.setRemote(x, y, facing));
  bus.on('mascot.gesture', ({ user, name }) => mascots.get(user)?.play(name));
  bus.on('mascot.duet', ({ name }) => {
    // Both mascots meet in the middle, then play the paired gesture.
    const [a, b] = [...mascots.values()];
    if (!a || !b) return;
    a.moveTo(0.44, 0.6); b.moveTo(0.56, 0.6);
    setTimeout(() => { a.play(name); b.play(name); }, 520);
  });
  bus.on('mascot.invite', ({ from, name }) => {
    bus.emit('room.toast', { message: `${names[from] || 'Ton duo'} propose un câlin.`, action: () => socket.send('mascot.accept', { name }) });
  });

  bus.on('room.incoming', (message) => line.pulse(message.author !== you));
  bus.on('match.state', (state) => bus.emit(`match.state.${state.game}`, state));

  document.querySelectorAll('[data-gesture]').forEach((button) => {
    button.addEventListener('click', () => {
      const name = button.dataset.gesture;
      mascots.get(you)?.play(name);
      socket.send('mascot.gesture', { name });
    });
  });
  document.querySelectorAll('[data-duet]').forEach((button) => {
    button.addEventListener('click', () => socket.send('mascot.invite', { name: button.dataset.duet }));
  });

  if (chatEl) {
    mountChat({ root: chatEl, socket, bus, you, names });
    mountFloaters(bus);
  }

  let last = performance.now();
  function frame(now) {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (ready) {
      const bounds = stageEl.getBoundingClientRect();
      mascots.forEach((mascot) => mascot.update(dt, bounds));
      const [a, b] = [...mascots.values()];
      if (a && b) line.update(dt, a, b, bounds);
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  bus.on('room.toast', ({ message, action }) => {
    const node = document.createElement('div');
    node.className = 'toast';
    node.innerHTML = `<span></span> `;
    node.querySelector('span').textContent = message;
    if (action) {
      const accept = document.createElement('button');
      accept.textContent = 'Oui';
      accept.addEventListener('click', () => { action(); node.remove(); });
      node.appendChild(accept);
    }
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 6000);
  });

  bus.on('match.error', ({ message }) => bus.emit('room.toast', { message }));

  socket.connect();
  window.duo = { bus, socket, you, setTension: (t) => line.setTension(t) };
  return { bus, socket };
}
