/* Room shell: wires the socket, the line, both mascots and the chat together.
   One animation frame loop drives every moving thing on the page. */
import { createBus } from './bus.js';
import { RoomSocket } from './socket.js';
import { Mascot } from './mascot.js';
import { Line } from './line.js';
import { mountChat, mountFloaters } from './chat.js';
import { mountBlasts } from './blast.js';
import { mountWaiting } from './waiting.js';

// Resolved hexes, not var(--…): the mascot sprite engine writes pixels into a
// canvas and cannot resolve a CSS custom property. Kept in step with duo.css.
const INK_ONE = '#f0426b';
const INK_TWO = '#4fbf6a';

export function bootRoom({ stageEl, chatEl, you }) {
  const bus = createBus();
  const socket = new RoomSocket('/ws/room/', bus);
  const mascots = new Map();
  const names = {};
  let line = null;
  let ready = false;

  /* --- duo completeness ------------------------------------------------ */
  function applyCompleteness(complete, inviteCode) {
    const banner = document.querySelector('[data-invite]');
    if (banner) {
      banner.hidden = Boolean(complete);
      const slot = banner.querySelector('[data-invite-code]');
      if (slot && inviteCode) slot.textContent = inviteCode;
    }
    // The server refuses create_match for a duo of one; mirror that in the UI
    // rather than letting someone click into an error.
    document.querySelectorAll('[data-start-game]').forEach((button) => {
      button.disabled = !complete;
    });
  }

  /* --- setup dials follow the mode -------------------------------------
     A mode *is* a preset of the dials, so the two must never disagree. The
     inputs are rendered empty (blank = "the mode decides", which is also the
     no-JS answer); this fills them in with the chosen mode's values so you can
     see what you are about to get, and change one if you want to. */
  function mountSetupDials() {
    const blob = document.getElementById('mode-configs');
    if (!blob) return;
    const configs = JSON.parse(blob.textContent);
    document.querySelectorAll('form[data-game]').forEach((form) => {
      const byMode = configs[form.dataset.game] || {};
      const select = form.querySelector('select[name="mode"]');
      const inputs = [...form.querySelectorAll('.knob input[name]')];
      if (!select || !inputs.length) return;
      const sync = () => {
        const config = byMode[select.value] || {};
        inputs.forEach((input) => {
          if (input.name in config) input.value = config[input.name];
        });
      };
      select.addEventListener('change', sync);
      sync();
    });
  }

  /* --- live "game in progress" cards ----------------------------------- */
  function addOpenMatchCard(match) {
    const list = document.querySelector('[data-open-matches]');
    if (!list || list.querySelector(`[data-match-id="${match.id}"]`)) return;
    const section = document.querySelector('[data-open-section]');
    if (section) section.hidden = false;
    const card = document.createElement('a');
    card.className = 'card card--shared game-card';
    card.href = match.url;
    card.dataset.matchId = match.id;
    const title = document.createElement('h3');
    title.textContent = match.name || match.game;
    const meta = document.createElement('p');
    meta.textContent = `Mode ${match.mode} · lancée par ${names[match.created_by] || 'ton duo'}`;
    card.append(title, meta);
    list.prepend(card);
  }

  // A page may have no mascot stage at all — the arena is one — so every
  // stage-dependent bit below is optional. Chat, presence and match state
  // still work without it.
  const layer = stageEl ? stageEl.querySelector('.mascot-layer') : null;
  if (stageEl) line = new Line(stageEl.querySelector('svg'));

  bus.on('room.ready', (payload) => {
    if (layer) layer.innerHTML = '';
    mascots.clear();
    payload.members.forEach((member) => {
      if (!layer) { names[member.id] = member.name; return; }
      names[member.id] = member.name;
      const mascot = new Mascot({
        root: layer,
        skin: member.mascot,
        style: member.style,
        // The sprite engine paints real pixels, so it needs a resolved colour,
        // not a CSS custom-property reference.
        ink: member.ink === 'ink-two' ? INK_TWO : INK_ONE,
        mirrored: member.id !== you,
      });
      mascots.set(member.id, mascot);
    });
    ready = true;
    // A duo of one is a normal state: chat works, games don't. Let the page
    // show the invite code and keep "Lancer" disabled until the partner joins.
    applyCompleteness(payload.complete, payload.invite_code);
    bus.emit('room.members', payload.members);
  });

  // A game started by either partner shows up live, instead of only after a
  // manual refresh — this is what made it look like nothing was syncing.
  bus.on('match.open', (match) => {
    addOpenMatchCard(match);
    if (match.created_by !== you) {
      bus.emit('room.toast', {
        message: `${names[match.created_by] || 'Ton duo'} a lancé une partie.`,
        href: match.url,
      });
    }
  });

  // Your mascot walks to where you tap on the stage; the partner sees it move.
  stageEl?.addEventListener('pointerdown', (event) => {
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
  const DUET_LABELS = { hug: 'un câlin', dance: 'une danse', highfive: 'un tape m\'en cinq' };
  bus.on('mascot.invite', ({ from, name }) => {
    bus.emit('room.toast', {
      message: `${names[from] || 'Ton duo'} propose ${DUET_LABELS[name] || 'quelque chose'}.`,
      action: () => socket.send('mascot.accept', { name }),
    });
  });

  // Your duo quit: the match is gone, so nobody should be left on a page that
  // no longer has anything behind it.
  bus.on('match.closed', ({ id, by }) => {
    document.querySelector(`[data-match-id="${id}"]`)?.remove();
    if (by === you) return;
    const here = window.location.pathname.includes(`/m/${id}/`);
    bus.emit('room.toast', {
      message: `${names[by] || 'Ton duo'} a quitté la partie.`,
      href: here ? '/room/' : undefined,
    });
    if (here) setTimeout(() => { window.location.href = '/room/'; }, 2500);
  });

  bus.on('room.incoming', (message) => line?.pulse(message.author !== you));
  bus.on('match.state', (state) => bus.emit(`match.state.${state.game}`, state));

  /* --- the end of a game ------------------------------------------------
     A match finishes over the socket, so the page that is open when it happens
     never reloads. Swap "quitter" for "rejouer" from the state itself, which is
     also what makes the bar correct for the player who did not land the last
     move. */
  const endgame = document.querySelector('[data-endgame]');
  if (endgame) {
    const quit = document.querySelector('[data-quit]');
    const note = endgame.querySelector('[data-endgame-note]');
    bus.on('match.state', (state) => {
      if (String(state.id) !== endgame.dataset.matchId) return;
      const over = state.status === 'finished';
      endgame.hidden = !over;
      if (quit) quit.hidden = over;
      if (over && note) {
        note.textContent = state.winner === you ? 'Tu as gagné'
          : (state.winner ? `${names[state.winner] || 'Ton duo'} a gagné` : 'Partie terminée');
      }
    });
  }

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

  /* --- the mascot dock -------------------------------------------------
     Fixed over the bottom-left of a game page, which on some games is play
     surface — Miroir's grid runs into that corner. Foldable, and the choice is
     remembered, so anyone who wants it gone gets it gone for good. */
  const dock = document.querySelector('[data-dock]');
  if (dock) {
    const fold = dock.querySelector('[data-dock-fold]');
    const apply = (folded) => {
      dock.classList.toggle('is-folded', folded);
      fold.setAttribute('aria-expanded', String(!folded));
      fold.setAttribute('aria-label', folded ? 'Montrer les mascottes' : 'Réduire les mascottes');
    };
    let folded = false;
    try { folded = localStorage.getItem('duo.dock') === 'folded'; } catch { /* private mode */ }
    apply(folded);
    fold.addEventListener('click', () => {
      folded = !folded;
      apply(folded);
      try { localStorage.setItem('duo.dock', folded ? 'folded' : 'open'); } catch { /* ignore */ }
    });
  }

  // Blasts are page-wide, so they mount even on a page with no chat dock.
  bus.you = you;
  mountBlasts(bus);
  mountSetupDials();
  const waiting = mountWaiting({ bus, socket, you });
  if (chatEl) {
    mountChat({ root: chatEl, socket, bus, you, names });
    mountFloaters(bus);
  }

  // Only run the loop on pages that actually have a stage to draw into.
  if (stageEl) {
    let last = performance.now();
    const frame = (now) => {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      if (ready) {
        const bounds = stageEl.getBoundingClientRect();
        mascots.forEach((mascot) => mascot.update(dt, bounds));
        const [a, b] = [...mascots.values()];
        if (a && b) line.update(dt, a, b, bounds);
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  bus.on('room.toast', ({ message, action, href }) => {
    const node = document.createElement('div');
    node.className = 'toast';
    const label = document.createElement('span');
    label.textContent = message;
    node.appendChild(label);
    if (action) {
      const accept = document.createElement('button');
      accept.textContent = 'Oui';
      accept.addEventListener('click', () => { action(); node.remove(); });
      node.appendChild(accept);
    }
    if (href) {
      const go = document.createElement('a');
      go.className = 'btn btn-blend';
      go.href = href;
      go.textContent = 'Rejoindre';
      node.appendChild(go);
    }
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 8000);
  });

  bus.on('match.error', ({ message }) => bus.emit('room.toast', { message }));

  socket.connect();
  window.duo = {
    bus, socket, you,
    setTension: (t) => line?.setTension(t),
    // Every game reaches for this the same way: pass the sentence while you are
    // owed an answer, pass nothing when you are not. See static/js/waiting.js.
    waiting: (text) => waiting.set(text),
  };
  return { bus, socket };
}
