/* Code secret — same contract as Nombre juste: render, send, never grade. */
export function mountPinBreak({ root, bus, socket, bootstrap }) {
  const els = {
    turn: root.querySelector('[data-pb="turn"]'),
    mine: root.querySelector('[data-pb="mine"]'),
    theirs: root.querySelector('[data-pb="theirs"]'),
    lockForm: root.querySelector('[data-pb="lock"]'),
    guessForm: root.querySelector('[data-pb="guess"]'),
    counts: root.querySelector('[data-pb="counts"]'),
    assist: root.querySelector('[data-pb="assist"]'),
    assistHint: root.querySelector('[data-pb="assist-hint"]'),
  };
  let current = bootstrap;

  els.lockForm.addEventListener('submit', (event) => {
    event.preventDefault();
    socket.send('match.action', {
      match: current.id, action: 'lock',
      payload: { code: els.lockForm.querySelector('input').value },
    });
    els.lockForm.reset();
  });

  els.guessForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const data = new FormData(els.guessForm);
    socket.send('match.action', {
      match: current.id, action: 'attempt',
      payload: { code: data.get('code'), exact: data.get('exact'), misplaced: data.get('misplaced') },
    });
    els.guessForm.reset();
    els.guessForm.querySelector('input').focus();
  });

  // Machine assist: ask for it, and it turns on only once your duo has too.
  els.assist?.addEventListener('click', () => {
    const mine = Boolean(current.state?.assist_votes?.[String(current.you)]);
    socket.send('match.action', {
      match: current.id, action: 'assist', payload: { on: !mine },
    });
  });

  function renderAssist(state) {
    if (!els.assist) return;
    const votes = state.assist_votes || {};
    const mine = Boolean(votes[String(current.you)]);
    const on = Boolean(state.assist);
    els.assist.setAttribute('aria-pressed', String(mine));
    els.assist.textContent = on
      ? 'Machine assistante : active'
      : (mine ? 'Machine assistante : en attente de ton duo' : 'Machine assistante');
    // When the engine grades, typing the counts yourself is meaningless.
    if (els.counts) els.counts.hidden = on;
    root.querySelectorAll('[data-pb="counts"] input').forEach((i) => { i.required = !on; });
    if (els.assistHint) {
      els.assistHint.textContent = on
        ? "C'est la machine qui compte."
        : 'Ton duo te donne les deux chiffres, tu les inscris.';
    }
  }

  root.querySelector('[data-pb="undo"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'undo', payload: {} }));
  root.querySelector('[data-pb="reveal"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'reveal', payload: {} }));

  const pegs = (exact, misplaced, length) => {
    const cells = [];
    for (let i = 0; i < exact; i += 1) cells.push('<i class="peg peg--exact"></i>');
    for (let i = 0; i < misplaced; i += 1) cells.push('<i class="peg peg--near"></i>');
    while (cells.length < length) cells.push('<i class="peg"></i>');
    return `<span class="pegs">${cells.join('')}</span>`;
  };

  function laneMarkup(lane, { title, isMine, length }) {
    if (!lane.locked) {
      return `<h3>${title}</h3><p class="empty">${isMine ? 'Choisis ton code.' : 'En attente de son code.'}</p>`;
    }
    const rows = lane.attempts.map((attempt, index) => `
      <tr>
        <td class="muted">${index + 1}</td>
        <td class="n">${attempt.code}</td>
        <td>${pegs(attempt.exact, attempt.misplaced, length)}</td>
        <td class="muted">${attempt.exact} · ${attempt.misplaced}</td>
      </tr>`).join('');

    const audit = lane.audit?.length
      ? `<p class="muted">Vérification : ${lane.audit.length} ligne(s) ne correspondent pas au code.</p>`
      : (lane.revealed ? '<p class="muted">Vérification : tout le tableau était exact.</p>' : '');

    return `
      <h3>${title}</h3>
      ${lane.secret ? `<p class="mono" style="font-size:1.6rem;letter-spacing:.3em">${lane.secret}</p>`
                    : `<p class="muted">${lane.attempt_count} essai(s).</p>`}
      ${lane.attempts.length ? `
        <table class="ledger">
          <thead><tr><th>#</th><th>Code</th><th>Indices</th><th>B · M</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>` : '<p class="empty">Le tableau est vide.</p>'}
      ${lane.solved_in ? `<p><strong>Percé en ${lane.solved_in} essais.</strong></p>` : ''}
      ${audit}`;
  }

  function render(state) {
    current = state;
    const lanes = state.state.lanes;
    const mineId = String(state.you);
    const theirId = Object.keys(lanes).find((id) => id !== mineId);
    const yourTurn = state.state.turn === state.you;
    const length = state.state.length;

    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (!state.state.started ? 'En attente des deux codes' : (yourTurn ? 'À toi de proposer' : 'À ton duo'));
    els.turn.className = `turn ${yourTurn ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(yourTurn);

    els.mine.innerHTML = laneMarkup(lanes[mineId], { title: 'Ton code', isMine: true, length });
    els.theirs.innerHTML = laneMarkup(lanes[theirId], { title: 'Le sien', isMine: false, length });
    els.lockForm.hidden = lanes[mineId].locked;
    els.guessForm.hidden = !state.state.started || lanes[theirId].closed || !yourTurn;
    els.lockForm.querySelector('input').maxLength = length;
    els.guessForm.querySelector('input[name=code]').maxLength = length;
    root.querySelector('[data-pb="reveal"]').hidden = !(lanes[mineId].closed && !lanes[mineId].revealed);
    renderAssist(state.state);
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
