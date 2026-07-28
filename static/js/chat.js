/* Chat view. Owns the DOM under the floating dock and nothing else. */
import { prefersReducedMotion } from './bus.js';
import { BLASTS, BLAST_LABEL } from './blast.js';

// Pixel glyphs instead of emoji for the blast buttons, so the controls match
// the rest of the art. The emote bar keeps real emoji — those are messages the
// two of them send each other, not chrome.
const BLAST_GLYPH = {
  hearts: '♥', confetti: '▚', storm: '☂', stars: '✦', kiss: '❥', shake: '≋',
};

const EMOTES = ['❤️', '😂', '🥺', '🔥', '👏', '😭', '😘', '🤨', '🎉', '💀'];

export function mountChat({ root, socket, bus, you, names }) {
  const log = root.querySelector('.chat__log');
  const input = root.querySelector('[data-chat="input"]');
  const send = root.querySelector('[data-chat="send"]');
  const bar = root.querySelector('.emote-bar');
  const blastBar = root.querySelector('[data-blast-bar]');
  const toggle = root.querySelector('[data-chat="toggle"]');
  const panel = root.querySelector('[data-chat="panel"]');
  const closeBtn = root.querySelector('[data-chat="close"]');
  const unread = root.querySelector('[data-chat="unread"]');
  const seen = new Map();
  let open = false;
  let missed = 0;

  /* --- open / close ---------------------------------------------------- */
  function setOpen(next) {
    open = next;
    if (panel) panel.hidden = !next;
    toggle?.setAttribute('aria-expanded', String(next));
    toggle?.setAttribute('aria-label', next ? 'Fermer le fil' : 'Ouvrir le fil');
    if (next) {
      missed = 0;
      paintUnread();
      log.scrollTop = log.scrollHeight;
      input?.focus();
    }
  }
  function paintUnread() {
    if (!unread) return;
    unread.textContent = String(missed);
    unread.hidden = missed === 0;
  }
  //: When a drag last ended having actually moved. The `click` a browser fires
  //: after `pointerup` has to be swallowed — otherwise every attempt to shift
  //: the bubble also opens the panel.
  //:
  //: A timestamp rather than a flag, and checked here rather than swallowed in
  //: a capture-phase listener. A flag set on drag-end is only cleared by the
  //: click that follows, and a *cancelled* pointer — a touch the browser turns
  //: into a scroll, an incoming call — produces no click at all: the flag stays
  //: armed and eats the next real tap, leaving a bubble that ignores you once.
  let movedAt = 0;
  toggle?.addEventListener('click', () => {
    if (performance.now() - movedAt < 300) return;
    // Tapping the handle while it is put away brings it back rather than
    // opening a panel nobody can see.
    if (root.classList.contains('is-away')) { setAway(false); return; }
    setOpen(!open);
  });
  closeBtn?.addEventListener('click', () => setOpen(false));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && open) setOpen(false); });

  /* --- put away, and move ----------------------------------------------
     The dock is fixed over a corner, and on a phone that corner is often play
     surface. Two answers, both remembered: shrink it to a handle, or drag it
     somewhere else. */
  const away = root.querySelector('[data-chat="away"]');
  const grip = root.querySelector('[data-chat="grip"]');

  function setAway(next) {
    root.classList.toggle('is-away', next);
    if (next) setOpen(false);
    try { localStorage.setItem('duo.chat.away', next ? '1' : '0'); } catch { /* ignore */ }
  }
  away?.addEventListener('click', () => setAway(true));
  try {
    if (localStorage.getItem('duo.chat.away') === '1') setAway(true);
  } catch { /* private mode */ }

  function placeAt(x, y) {
    // Kept whole on screen: a dock dragged half off is a dock you cannot grab
    // again, and the only way back would be clearing site data.
    const box = root.getBoundingClientRect();
    const left = Math.max(8, Math.min(window.innerWidth - box.width - 8, x));
    const top = Math.max(8, Math.min(window.innerHeight - box.height - 8, y));
    Object.assign(root.style, {
      left: `${Math.round(left)}px`, top: `${Math.round(top)}px`,
      right: 'auto', bottom: 'auto',
    });
    try { localStorage.setItem('duo.chat.at', JSON.stringify([left, top])); } catch { /* ignore */ }
  }

  try {
    const saved = JSON.parse(localStorage.getItem('duo.chat.at') || 'null');
    if (Array.isArray(saved)) placeAt(saved[0], saved[1]);
  } catch { /* ignore */ }
  window.addEventListener('resize', () => {
    // Re-clamp rather than re-place: rotating a phone can leave a remembered
    // position outside the new viewport.
    if (root.style.left) placeAt(parseFloat(root.style.left), parseFloat(root.style.top));
  });

  /* --- dragging ---------------------------------------------------------
     Two handles: the panel's header, and the bubble itself. The bubble is also
     a button, so a drag has to be told apart from a tap — anything past a few
     pixels is a move, and the click that follows it is swallowed. Without that,
     every attempt to shift the bubble opens the panel instead. */
  let drag = null;
  const MOVED = 5;

  function startDrag(event) {
    if (event.target.closest('[data-chat="away"], [data-chat="close"]')) return;
    const box = root.getBoundingClientRect();
    drag = {
      dx: event.clientX - box.left,
      dy: event.clientY - box.top,
      from: [event.clientX, event.clientY],
      moved: false,
      on: event.currentTarget,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function moveDrag(event) {
    if (!drag) return;
    if (!drag.moved
        && Math.hypot(event.clientX - drag.from[0], event.clientY - drag.from[1]) < MOVED) return;
    drag.moved = true;
    root.classList.add('is-dragging');
    event.preventDefault();
    placeAt(event.clientX - drag.dx, event.clientY - drag.dy);
  }

  //: `clicks` says whether a `click` is coming: `pointerup` produces one and
  //: `pointercancel` does not, so only the first may arm the suppression. Arming
  //: it on a cancel — a touch the browser decides was a scroll — swallows the
  //: user's *next* tap instead of the drag's own, and the bubble ignores them
  //: once for no reason they can see.
  function endDrag(clicks) {
    const moved = drag?.moved;
    drag = null;
    root.classList.remove('is-dragging');
    if (moved && clicks) movedAt = performance.now();
  }

  [grip, toggle].forEach((handle) => {
    handle?.addEventListener('pointerdown', startDrag);
    handle?.addEventListener('pointermove', moveDrag);
    handle?.addEventListener('pointerup', () => endDrag(true));
    handle?.addEventListener('pointercancel', () => endDrag(false));
  });

  /* --- blasts ---------------------------------------------------------- */
  BLASTS.forEach((name) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'blast-bar__btn';
    button.textContent = BLAST_GLYPH[name] || '*';
    button.title = BLAST_LABEL[name] || name;
    button.setAttribute('aria-label', BLAST_LABEL[name] || name);
    button.addEventListener('click', () => socket.send('room.blast', { name }));
    blastBar?.appendChild(button);
  });

  EMOTES.forEach((emoji) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = emoji;
    button.title = `Envoyer ${emoji}`;
    button.addEventListener('click', () => socket.send('chat.send', { body: emoji, kind: 'emote' }));
    bar.appendChild(button);
  });

  const atBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 60;

  function render(message) {
    const existing = seen.get(message.id);
    const node = existing || document.createElement('div');
    const mine = message.author === you;
    node.className = `bubble ${mine ? 'bubble--mine' : 'bubble--theirs'}${message.kind === 'emote' ? ' bubble--emote' : ''}`;
    node.dataset.id = message.id;

    const time = new Date(message.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    node.innerHTML = message.kind === 'emote'
      ? `<span>${message.body}</span>`
      : `<div class="bubble__meta">${names[message.author] || 'Duo'} · ${time}</div><div class="bubble__body"></div>`;
    if (message.kind !== 'emote') node.querySelector('.bubble__body').textContent = message.body;

    if (message.reactions?.length) {
      const wrap = document.createElement('div');
      wrap.className = 'bubble__reactions';
      const counts = message.reactions.reduce((acc, r) => ({ ...acc, [r.emoji]: (acc[r.emoji] || 0) + 1 }), {});
      Object.entries(counts).forEach(([emoji, count]) => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.textContent = count > 1 ? `${emoji} ${count}` : emoji;
        chip.addEventListener('click', () => socket.send('chat.react', { message: message.id, emoji }));
        wrap.appendChild(chip);
      });
      node.appendChild(wrap);
    }

    if (!existing) {
      node.addEventListener('dblclick', () => socket.send('chat.react', { message: message.id, emoji: '❤️' }));
      log.appendChild(node);
      seen.set(message.id, node);
    }
  }

  function submit() {
    const body = input.value.trim();
    if (!body) return;
    socket.send('chat.send', { body });
    input.value = '';
  }

  send.addEventListener('click', submit);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submit(); }
  });

  bus.on('room.ready', (payload) => {
    log.innerHTML = '';
    seen.clear();
    payload.messages.forEach(render);
    log.scrollTop = log.scrollHeight;
  });

  bus.on('chat.message', (message) => {
    const stick = atBottom();
    render(message);
    if (stick) log.scrollTop = log.scrollHeight;
    if (message.author !== you) {
      bus.emit('room.incoming', message);
      // Collapsed dock: count what they missed so the bubble can say so.
      if (!open) { missed += 1; paintUnread(); }
    }
    if (message.kind === 'emote') bus.emit('room.floater', { emoji: message.body, mine: message.author === you });
  });
}

/* Reactions that cross the screen. Each floater is a single element with one
   transition; it removes itself on finish, so nothing accumulates. */
export function mountFloaters(bus) {
  const field = document.createElement('div');
  field.className = 'reaction-field';
  document.body.appendChild(field);

  bus.on('room.floater', ({ emoji, mine }) => {
    // Purely decorative flourish — the emote itself already landed as a chat
    // bubble, so reduced motion just skips the flight across the screen.
    if (prefersReducedMotion()) return;
    const node = document.createElement('div');
    node.className = 'floater';
    node.textContent = emoji;
    const startX = mine ? window.innerWidth * 0.78 : window.innerWidth * 0.22;
    node.style.left = `${startX}px`;
    node.style.top = `${window.innerHeight - 120}px`;
    field.appendChild(node);
    const drift = (Math.random() - 0.5) * 180;
    node.animate(
      [
        { transform: 'translate(0,0) scale(0.6)', opacity: 0 },
        { transform: `translate(${drift * 0.4}px, -120px) scale(1.25)`, opacity: 1, offset: 0.25 },
        { transform: `translate(${drift}px, -${window.innerHeight * 0.55}px) scale(0.9)`, opacity: 0 },
      ],
      { duration: 2400, easing: 'cubic-bezier(.22,.61,.36,1)' },
    ).finished.then(() => node.remove()).catch(() => node.remove());
  });
}
