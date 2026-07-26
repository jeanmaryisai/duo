/* Nombre juste — view layer only.
   Every decision (whose turn, what is visible, whether an attempt is legal)
   was already made server-side; this file renders the projection it receives
   and sends intent back. It never derives a hint. */
const VERDICT_LABEL = { higher: 'Plus haut', lower: 'Plus bas', hit: 'Trouvé', miss: 'Non' };

export function mountNumberDuel({ root, bus, socket, bootstrap }) {
  const els = {
    turn: root.querySelector('[data-nd="turn"]'),
    mine: root.querySelector('[data-nd="mine"]'),
    theirs: root.querySelector('[data-nd="theirs"]'),
    lockForm: root.querySelector('[data-nd="lock"]'),
    guessForm: root.querySelector('[data-nd="guess"]'),
    verdicts: root.querySelector('[data-nd="verdicts"]'),
    ask: root.querySelector('[data-nd="ask"]'),
    assist: root.querySelector('[data-nd="assist"]'),
    assistHint: root.querySelector('[data-nd="assist-hint"]'),
  };
  let current = bootstrap;

  els.lockForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const value = els.lockForm.querySelector('input').value;
    socket.send('match.action', { match: current.id, action: 'lock', payload: { value } });
    els.lockForm.reset();
  });

  els.guessForm.addEventListener('click', (event) => {
    const verdict = event.target.dataset.verdict;
    if (!verdict) return;
    const input = els.guessForm.querySelector('input');
    socket.send('match.action', {
      match: current.id, action: 'attempt', payload: { value: input.value, verdict },
    });
    input.value = '';
    input.focus();
  });

  // With assist on there is no verdict to record: you send the guess and the
  // machine answers.
  els.ask?.addEventListener('click', () => {
    const input = els.guessForm.querySelector('input');
    socket.send('match.action', {
      match: current.id, action: 'attempt', payload: { value: input.value },
    });
    input.value = '';
    input.focus();
  });

  els.assist?.addEventListener('click', () => {
    const mine = Boolean(current.state?.assist_votes?.[String(current.you)]);
    socket.send('match.action', { match: current.id, action: 'assist', payload: { on: !mine } });
  });

  function renderAssist(state) {
    if (!els.assist) return;
    const mine = Boolean(state.assist_votes?.[String(current.you)]);
    const on = Boolean(state.assist);
    els.assist.setAttribute('aria-pressed', String(mine));
    els.assist.textContent = on
      ? 'Machine assistante : active'
      : (mine ? 'Machine assistante : en attente de ton duo' : 'Machine assistante');
    if (els.verdicts) els.verdicts.hidden = on;
    if (els.ask) els.ask.hidden = !on;
    if (els.assistHint) {
      els.assistHint.textContent = on
        ? "C'est la machine qui répond plus haut ou plus bas."
        : 'Ton duo te répond de vive voix, tu inscris sa réponse.';
    }
  }

  root.querySelector('[data-nd="undo"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'undo', payload: {} }));
  root.querySelector('[data-nd="reveal"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'reveal', payload: {} }));
  root.querySelector('[data-nd="concede"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'concede', payload: {} }));

  function laneMarkup(lane, { title, isMine, hints }) {
    if (!lane.locked) {
      return `<h3>${title}</h3><p class="empty">${isMine ? 'Verrouille ton nombre pour commencer.' : 'En attente de son nombre.'}</p>`;
    }
    const rows = lane.attempts.map((attempt, index) => `
      <tr>
        <td class="muted">${index + 1}</td>
        <td class="n">${attempt.n}</td>
        <td class="verdict verdict--${attempt.verdict || 'miss'}">${attempt.verdict ? VERDICT_LABEL[attempt.verdict] : '·'}</td>
      </tr>`).join('');

    const audit = lane.audit?.length
      ? `<p class="muted">Vérification : ${lane.audit.length} indice(s) ne collent pas au nombre — n°${lane.audit.map((a) => a.index).join(', ')}.</p>`
      : (lane.revealed ? '<p class="muted">Vérification : tous les indices étaient justes.</p>' : '');

    const secret = lane.secret != null
      ? `<p class="mono" style="font-size:1.6rem">${lane.secret}</p>`
      : `<p class="muted">${lane.attempt_count} essai(s) enregistré(s).</p>`;

    return `
      <h3>${title}</h3>
      ${secret}
      ${lane.attempts.length ? `
        <table class="ledger">
          <thead><tr><th>#</th><th>Essai</th><th>${hints === 'direction' ? 'Réponse' : 'Oui / non'}</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>` : '<p class="empty">Aucun essai pour l\'instant.</p>'}
      ${lane.solved_in ? `<p><strong>Trouvé en ${lane.solved_in} essais.</strong></p>` : ''}
      ${audit}`;
  }

  function render(state) {
    current = state;
    const you = state.you;
    const lanes = state.state.lanes;
    const mineId = String(you);
    const theirId = Object.keys(lanes).find((id) => id !== mineId);
    const yourTurn = state.state.turn === you;

    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (!state.state.started ? 'En attente des deux nombres' : (yourTurn ? 'À toi de deviner' : 'À ton duo de deviner'));
    els.turn.className = `turn ${yourTurn ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(yourTurn);

    const hints = state.config.hints;
    els.mine.innerHTML = laneMarkup(lanes[mineId], { title: 'Ton nombre', isMine: true, hints });
    els.theirs.innerHTML = laneMarkup(lanes[theirId], { title: 'Le sien', isMine: false, hints });

    els.lockForm.hidden = lanes[mineId].locked;
    els.guessForm.hidden = !state.state.started || lanes[theirId].closed || !yourTurn;
    els.guessForm.querySelectorAll('[data-verdict]').forEach((button) => {
      button.hidden = hints === 'binary'
        ? ['higher', 'lower'].includes(button.dataset.verdict)
        : button.dataset.verdict === 'miss';
    });
    root.querySelector('[data-nd="reveal"]').hidden = !(lanes[mineId].closed && !lanes[mineId].revealed);
    root.querySelector('[data-nd="concede"]').hidden = !state.state.started || lanes[theirId].closed;
    renderAssist(state.state);

    // The shared pending bar, for the two things you send and then owe an answer
    // on. Your duo simply thinking about their guess is not one of them.
    const votes = state.state.assist_votes || {};
    window.duo?.waiting(
      state.status === 'finished' ? null
        : (lanes[mineId].locked && !lanes[theirId].locked
          ? 'Ton nombre est verrouillé — il manque le sien'
          : (votes[mineId] && !state.state.assist ? 'Machine assistante demandée' : null)),
    );
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
