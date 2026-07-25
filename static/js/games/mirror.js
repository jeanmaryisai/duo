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
    scores: root.querySelector('[data-mi="scores"]'),
  };
  let current = bootstrap;
  let pendingSketch = null;

  const size = bootstrap.state.size;
  const colors = bootstrap.state.colors;

  const mine = new PixelPad({ canvas: els.mineCanvas, size, colors });
  const copy = new PixelPad({
    canvas: els.copyCanvas,
    size,
    colors,
    // Drafts are saved on a timer, not per stroke: painting fires dozens of
    // changes a second and each one would be a websocket frame.
    onChange: () => {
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
  els.clearMine?.addEventListener('click', () => mine.clear());
  els.clearCopy?.addEventListener('click', () => copy.clear());
  els.submit?.addEventListener('click', () => {
    socket.send('match.action', {
      match: current.id, action: 'submit', payload: { cells: copy.getCells() },
    });
  });

  function scoreCard(lane, { title }) {
    const result = lane.result;
    if (!result) return `<p class="muted">${title} : en cours…</p>`;
    return `<p><strong>${title} : ${result.score} %</strong>
      <span class="muted">— ${result.same}/${result.total} cases, forme ${result.shape} %</span></p>`;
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
        : (handedIn ? 'En attente de la copie de ton duo' : 'Décrivez-vous vos dessins'));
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
      : 'Dessine, puis verrouille. Ton duo ne le verra jamais avant la fin.';

    // Your copy of theirs.
    els.copyPanel.hidden = !bothLocked;
    if (bothLocked && other.copy && !handedIn) {
      // Reload safety: the server is holding the draft.
      if (copy.getCells().every((v) => !v)) copy.setCells(other.copy);
    }
    if (handedIn) {
      copy.readOnly = true;
      els.copyPalette.hidden = true;
      els.submit.hidden = true;
      els.clearCopy.hidden = true;
      if (other.cells) {
        copy.setCells(other.copy || copy.getCells());
        copy.reveal({ ghost: other.cells, wrong: other.result?.wrong || null });
      }
    }
    els.copyNote.textContent = handedIn
      ? 'Rendu. Le dessin original apparaît en dessous, tes erreurs sont cerclées.'
      : 'Écoute la description et reproduis. Rends quand tu es prêt.';

    // The reveal of your own drawing, once your duo has handed their copy in.
    if (lane.submitted && lane.copy) {
      mine.reveal({ ghost: lane.copy, wrong: lane.result?.wrong || null });
    }

    els.scores.hidden = state.status !== 'finished';
    if (state.status === 'finished') {
      els.scores.innerHTML = scoreCard(other, { title: 'Ta copie' })
        + scoreCard(lane, { title: 'La copie de ton duo' });
    }
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
