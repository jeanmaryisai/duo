/* Miroir — two pixel pads and a lot of talking.

   Left pad: your drawing, editable until you lock it.
   Right pad: your copy of your duo's drawing, editable until you hand it in.
   Neither of you ever receives the other's cells before the reveal — the server
   redacts them, this file just renders what arrives. */
import { PixelPad, mountPalette } from '../pixelpad.js';

const SKETCH_EVERY = 1500;   // ms between draft saves

export function mountMirror({ root, bus, socket, bootstrap }) {
  const els = {
    turn: root.querySelector('[data-mi="turn"]'),
    mineCanvas: root.querySelector('[data-mi="mine-canvas"]'),
    copyCanvas: root.querySelector('[data-mi="copy-canvas"]'),
    minePalette: root.querySelector('[data-mi="mine-palette"]'),
    copyPalette: root.querySelector('[data-mi="copy-palette"]'),
    minePanel: root.querySelector('[data-mi="mine-panel"]'),
    copyPanel: root.querySelector('[data-mi="copy-panel"]'),
    mineNote: root.querySelector('[data-mi="mine-note"]'),
    copyNote: root.querySelector('[data-mi="copy-note"]'),
    lock: root.querySelector('[data-mi="lock"]'),
    clearMine: root.querySelector('[data-mi="clear-mine"]'),
    clearCopy: root.querySelector('[data-mi="clear-copy"]'),
    submit: root.querySelector('[data-mi="submit"]'),
    peek: root.querySelector('[data-mi="peek"]'),
    peekClock: root.querySelector('[data-mi="peek-clock"]'),
    budgetMine: root.querySelector('[data-mi="budget-mine"]'),
    budgetCopy: root.querySelector('[data-mi="budget-copy"]'),
    scores: root.querySelector('[data-mi="scores"]'),
  };
  let current = bootstrap;
  let pendingSketch = null;
  let peekTimer = null;

  const size = bootstrap.state.size;
  const colors = bootstrap.state.colors;

  const budget = bootstrap.state.budget;

  function paintBudget() {
    if (els.budgetMine) {
      els.budgetMine.textContent = `${mine.spent()} / ${budget} pixels`;
      els.budgetMine.classList.toggle('is-urgent', mine.spent() >= budget);
    }
    if (els.budgetCopy) {
      els.budgetCopy.textContent = `${copy.spent()} / ${budget} pixels`;
      els.budgetCopy.classList.toggle('is-urgent', copy.spent() >= budget);
    }
  }

  const mine = new PixelPad({
    canvas: els.mineCanvas, size, colors, limit: budget, onChange: paintBudget,
  });
  const copy = new PixelPad({
    canvas: els.copyCanvas,
    size,
    colors,
    limit: budget,
    // Drafts are saved on a timer, not per stroke: painting fires dozens of
    // changes a second and each one would be a websocket frame.
    onChange: () => {
      paintBudget();
      if (pendingSketch) return;
      pendingSketch = setTimeout(() => {
        pendingSketch = null;
        if (current.state.started && !theirLane()?.submitted) {
          socket.send('match.action', {
            match: current.id, action: 'sketch', payload: { cells: copy.getCells() },
          });
        }
      }, SKETCH_EVERY);
    },
  });
  mountPalette(els.minePalette, mine, colors);
  mountPalette(els.copyPalette, copy, colors);

  const myLane = () => current.state.lanes[String(current.you)];
  const theirId = () => Object.keys(current.state.lanes).find((id) => id !== String(current.you));
  const theirLane = () => current.state.lanes[theirId()];

  els.lock?.addEventListener('click', () => {
    socket.send('match.action', {
      match: current.id, action: 'lock', payload: { cells: mine.getCells() },
    });
  });
  els.clearMine?.addEventListener('click', () => { mine.clear(); paintBudget(); });
  els.clearCopy?.addEventListener('click', () => { copy.clear(); paintBudget(); });
  els.peek?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'peek', payload: {} }));
  els.submit?.addEventListener('click', () => {
    socket.send('match.action', {
      match: current.id, action: 'submit', payload: { cells: copy.getCells() },
    });
  });

  /* --- the countdown on an open look ------------------------------------
     One long-lived interval reading one deadline, rather than a fresh closure
     per render kept alive by the first `setInterval`. That earlier shape meant
     an *expiring old* look could fire `reveal({ghost: null})` and wipe a look
     that had since been reopened. */
  let peekUntil = null;

  function tickPeek() {
    if (!els.peekClock) return;
    if (!peekUntil) { els.peekClock.hidden = true; return; }
    const left = (new Date(peekUntil) - Date.now()) / 1000;
    if (left > 0) {
      els.peekClock.hidden = false;
      els.peekClock.textContent = `${left.toFixed(1)} s`;
      return;
    }
    // Shut it here rather than waiting for the next broadcast — the server has
    // already stopped sending the cells, this just stops showing them.
    peekUntil = null;
    els.peekClock.hidden = true;
    copy.reveal({ ghost: null, wrong: null });
    socket.send('match.action', {
      match: current.id, action: 'sketch', payload: { cells: copy.getCells() },
    });
  }

  function paintPeekClock(other) {
    peekUntil = other.looking ? other.peek_until : null;
    if (!peekTimer) peekTimer = setInterval(tickPeek, 100);
    tickPeek();
  }

  function scoreCard(lane, { title }) {
    const result = lane.result;
    if (!result) return `<p class="muted">${title} : en cours…</p>`;
    const bits = [
      `<b class="tally tally--exact">${result.exact}</b> pile (×2)`,
      `<b class="tally tally--near">${result.near}</b> bon pixel (×1)`,
    ];
    if (result.missed) bits.push(`<b class="tally">${result.missed}</b> oubliée${result.missed > 1 ? 's' : ''}`);
    if (result.spilled) bits.push(`<b class="tally tally--spill">${result.spilled}</b> à côté (−1)`);
    return `<div class="tallies">
      <p><strong>${title} : ${result.points} / ${result.max} points</strong>
         <span class="muted">— ${result.score} %</span></p>
      <p class="muted">${bits.join(' · ')}</p>
    </div>`;
  }

  function render(state) {
    current = state;
    const lane = myLane();
    const other = theirLane();
    const locked = lane.locked;
    const handedIn = other.submitted;
    const bothLocked = state.state.started;

    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (!bothLocked ? 'Chacun dessine son motif'
        : (handedIn ? 'En attente de la copie de ton duo' : 'Regarde, puis refais de mémoire'));
    els.turn.className = `turn ${bothLocked && !handedIn ? 'turn--yours' : 'turn--theirs'}`;

    // Your own drawing: yours to edit until you lock it, then read-only.
    if (locked) {
      mine.setCells(lane.cells);
      mine.readOnly = true;
      els.minePalette.hidden = true;
      els.lock.hidden = true;
      els.clearMine.hidden = true;
    }
    els.mineNote.textContent = locked
      ? (bothLocked ? `Ton duo a posé ${lane.copy_filled} case(s) sur sa copie.`
                    : 'Verrouillé. En attente du dessin de ton duo.')
      : 'Dessine, puis verrouille. Ton duo n\'y aura droit qu\'à un coup d\'œil.';

    // Your copy of theirs.
    els.copyPanel.hidden = !bothLocked;
    if (bothLocked && other.copy && !handedIn) {
      // Reload safety: the server is holding the draft.
      if (copy.getCells().every((v) => !v)) copy.setCells(other.copy);
    }

    // The look. `other.cells` is only present while the server says the window
    // is open, so this shows and hides itself purely from the state it is sent.
    if (!handedIn) {
      copy.reveal({ ghost: other.looking ? other.cells : null, wrong: null });
    }
    if (els.peek) {
      els.peek.hidden = handedIn || !bothLocked;
      els.peek.disabled = other.looking || other.peeks_left === 0;
      els.peek.textContent = other.peeks_left === 0
        ? 'Plus de coup d\'œil'
        : `Regarder ${state.state.peek} s (${other.peeks_left} restant${other.peeks_left > 1 ? 's' : ''})`;
    }
    paintPeekClock(other);
    if (handedIn) {
      copy.readOnly = true;
      els.copyPalette.hidden = true;
      els.submit.hidden = true;
      els.clearCopy.hidden = true;
      if (other.cells) {
        copy.setCells(other.copy || copy.getCells());
        copy.reveal({ ghost: other.cells,
                      wrong: other.result?.wrong || null,
                      half: other.result?.half || null });
      }
      if (els.peek) els.peek.hidden = true;
    }
    els.copyNote.textContent = handedIn
      ? 'Rendu. Le dessin original apparaît en dessous, tes erreurs sont cerclées.'
      : (other.looking
        ? 'Regarde bien — il disparaît dans un instant.'
        : 'Reproduis de mémoire. Rends quand tu es prêt.');

    // The reveal of your own drawing, once your duo has handed their copy in.
    if (lane.submitted && lane.copy) {
      mine.reveal({ ghost: lane.copy,
                    wrong: lane.result?.wrong || null,
                    half: lane.result?.half || null });
    }

    els.scores.hidden = state.status !== 'finished';
    if (state.status === 'finished') {
      els.scores.innerHTML = scoreCard(other, { title: 'Ta copie' })
        + scoreCard(lane, { title: 'La copie de ton duo' });
    }

    // The shared pending bar: the two moments you have handed something over and
    // cannot do anything until it comes back.
    window.duo?.waiting(
      state.status === 'finished' ? null
        : (locked && !bothLocked ? 'Ton motif est verrouillé — il manque le sien'
          : (handedIn && !lane.submitted ? 'Ta copie est rendue — ton duo refait encore le tien'
            : null)),
    );
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
