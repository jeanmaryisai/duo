/* Code secret — same contract as Nombre juste: render, send, never grade.

   Feedback is per case, not a pair of totals. You type the code you proposed,
   then tap each case to say what your duo told you about it:
     absent → dedans (mal placé) → bien placé → absent …
   With machine assist on, the marking strip disappears: the engine marks the
   cases and says exactly which ones are well placed. */
const CYCLE = ['absent', 'near', 'exact'];
const MARK_LABEL = { exact: 'bien placé', near: 'dedans, mal placé', absent: 'absent' };

export function mountPinBreak({ root, bus, socket, bootstrap }) {
  const els = {
    turn: root.querySelector('[data-pb="turn"]'),
    mine: root.querySelector('[data-pb="mine"]'),
    theirs: root.querySelector('[data-pb="theirs"]'),
    lockForm: root.querySelector('[data-pb="lock"]'),
    guessForm: root.querySelector('[data-pb="guess"]'),
    codeInput: root.querySelector('[data-pb="code"]'),
    marks: root.querySelector('[data-pb="marks"]'),
    marksHint: root.querySelector('[data-pb="marks-hint"]'),
    assist: root.querySelector('[data-pb="assist"]'),
    assistHint: root.querySelector('[data-pb="assist-hint"]'),
    rules: root.querySelector('[data-pb="rules"]'),
  };
  let current = bootstrap;
  let marks = [];

  const length = () => current.state?.length || 4;
  const letters = () => current.state?.alphabet === 'letters';

  /* --- the marking strip ------------------------------------------------- */
  function resetMarks() {
    marks = Array.from({ length: length() }, () => 'absent');
    paintMarks();
  }

  function paintMarks() {
    if (!els.marks) return;
    const code = (els.codeInput?.value || '').toUpperCase();
    els.marks.innerHTML = '';
    for (let i = 0; i < length(); i += 1) {
      const cell = document.createElement('button');
      cell.type = 'button';
      cell.className = `case case--${marks[i]}`;
      cell.dataset.index = String(i);
      cell.textContent = code[i] || '·';
      cell.setAttribute('aria-label', `Case ${i + 1} : ${MARK_LABEL[marks[i]]}`);
      els.marks.appendChild(cell);
    }
  }

  els.marks?.addEventListener('click', (event) => {
    const cell = event.target.closest('[data-index]');
    if (!cell) return;
    const i = Number(cell.dataset.index);
    marks[i] = CYCLE[(CYCLE.indexOf(marks[i]) + 1) % CYCLE.length];
    paintMarks();
  });

  els.codeInput?.addEventListener('input', paintMarks);

  /* --- actions ---------------------------------------------------------- */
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
    const payload = { code: els.codeInput.value };
    // With assist on the engine marks the cases itself, so sending our strip
    // would be noise at best and a contradiction at worst.
    if (!current.state?.assist) payload.marks = marks.slice();
    socket.send('match.action', { match: current.id, action: 'attempt', payload });
    els.codeInput.value = '';
    resetMarks();
    els.codeInput.focus();
  });

  // Machine assist: ask for it, and it turns on only once your duo has too.
  els.assist?.addEventListener('click', () => {
    const mine = Boolean(current.state?.assist_votes?.[String(current.you)]);
    socket.send('match.action', {
      match: current.id, action: 'assist', payload: { on: !mine },
    });
  });

  root.querySelector('[data-pb="undo"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'undo', payload: {} }));
  root.querySelector('[data-pb="reveal"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'reveal', payload: {} }));
  root.querySelector('[data-pb="concede"]')?.addEventListener('click', () =>
    socket.send('match.action', { match: current.id, action: 'concede', payload: {} }));

  function renderAssist(state) {
    if (!els.assist) return;
    const votes = state.assist_votes || {};
    const mine = Boolean(votes[String(current.you)]);
    const on = Boolean(state.assist);
    els.assist.setAttribute('aria-pressed', String(mine));
    els.assist.textContent = on
      ? 'Machine assistante : active'
      : (mine ? 'Machine assistante : en attente de ton duo' : 'Machine assistante');
    if (els.marks) els.marks.hidden = on;
    if (els.marksHint) els.marksHint.hidden = on;
    if (els.assistHint) {
      els.assistHint.textContent = on
        ? "C'est la machine qui marque les cases."
        : 'Tape chaque case selon ce que ton duo t\'a dit.';
    }
  }

  /* --- the board -------------------------------------------------------- */
  const strip = (attempt, size) => {
    const code = attempt.code || '';
    const rowMarks = attempt.marks
      || [...Array(attempt.exact || 0).fill('exact'),
          ...Array(attempt.misplaced || 0).fill('near')];
    const cells = [];
    for (let i = 0; i < size; i += 1) {
      cells.push(`<i class="case case--${rowMarks[i] || 'absent'}">${code[i] || ''}</i>`);
    }
    return `<span class="case-row">${cells.join('')}</span>`;
  };

  function laneMarkup(lane, { title, isMine, size, isLetters }) {
    const noun = isLetters ? 'mot' : 'code';
    if (!lane.locked) {
      return `<h3>${title}</h3><p class="empty">${isMine ? `Choisis ton ${noun}.` : `En attente de son ${noun}.`}</p>`;
    }
    const rows = lane.attempts.map((attempt, index) => `
      <tr>
        <td class="muted">${index + 1}</td>
        <td>${strip(attempt, size)}</td>
        <td class="muted mono">${attempt.exact} · ${attempt.misplaced}</td>
      </tr>`).join('');

    let audit = '';
    if (lane.revealed) {
      audit = lane.audit?.length
        ? `<p class="muted">Vérification : ${lane.audit.length} ligne(s) mal marquée(s)${
            lane.audit.some((a) => a.cases?.length)
              ? ` — n°${lane.audit.map((a) => `${a.index} (case ${(a.cases || []).join(', ')})`).join(', ')}`
              : ''}.</p>`
        : '<p class="muted">Vérification : tout le tableau était exact.</p>';
    }

    return `
      <h3>${title}</h3>
      ${lane.secret ? `<p class="secret-word">${lane.secret}</p>`
                    : `<p class="muted">${lane.attempt_count} essai(s).</p>`}
      ${lane.attempts.length ? `
        <table class="ledger">
          <thead><tr><th>#</th><th>Essai</th><th>B · D</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>` : '<p class="empty">Le tableau est vide.</p>'}
      ${lane.solved_in ? `<p><strong>Percé en ${lane.solved_in} essais.</strong></p>` : ''}
      ${audit}`;
  }

  function render(state) {
    const grew = state.state.length !== current.state?.length;
    current = state;
    const lanes = state.state.lanes;
    const mineId = String(state.you);
    const theirId = Object.keys(lanes).find((id) => id !== mineId);
    const yourTurn = state.state.turn === state.you;
    const size = state.state.length;
    const isLetters = letters();

    els.turn.textContent = state.status === 'finished'
      ? 'Partie terminée'
      : (!state.state.started
        ? `En attente des deux ${isLetters ? 'mots' : 'codes'}`
        : (yourTurn ? 'À toi de proposer' : 'À ton duo'));
    els.turn.className = `turn ${yourTurn ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(yourTurn);

    els.mine.innerHTML = laneMarkup(lanes[mineId], { title: isLetters ? 'Ton mot' : 'Ton code', isMine: true, size, isLetters });
    els.theirs.innerHTML = laneMarkup(lanes[theirId], { title: 'Le sien', isMine: false, size, isLetters });
    els.lockForm.hidden = lanes[mineId].locked;
    els.guessForm.hidden = !state.state.started || lanes[theirId].closed || !yourTurn;
    root.querySelector('[data-pb="reveal"]').hidden = !(lanes[mineId].closed && !lanes[mineId].revealed);
    root.querySelector('[data-pb="concede"]').hidden = !state.state.started || lanes[theirId].closed;

    // Input shape follows the alphabet: a numeric keypad for digits, plain
    // text (uppercased by CSS) for a word.
    [els.lockForm.querySelector('input'), els.codeInput].forEach((input) => {
      if (!input) return;
      input.maxLength = size;
      input.inputMode = isLetters ? 'text' : 'numeric';
      input.pattern = isLetters ? '[A-Za-zÀ-ÿ]*' : '[0-9]*';
      input.autocapitalize = isLetters ? 'characters' : 'off';
      input.classList.toggle('numeric', !isLetters);
      input.classList.toggle('worded', isLetters);
    });
    if (els.rules) {
      els.rules.textContent = isLetters
        ? `${size} lettres. Les accents sont ignorés.`
        : `${size} chiffres.`;
    }

    if (grew || marks.length !== size) resetMarks();
    else paintMarks();
    renderAssist(state.state);
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
