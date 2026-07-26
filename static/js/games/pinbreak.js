/* Code secret — render, send, never grade.

   A turn is two moves. You propose a code; your duo, the only person who can
   see their own secret, marks it case by case: green for well placed, yellow
   for the right symbol in the wrong place. `state.phase` says which of the two
   the player whose turn it is owes.

   With machine assist on there is no marking step at all — the engine does it. */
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
    judgePanel: root.querySelector('[data-pb="judge-panel"]'),
    judgeCode: root.querySelector('[data-pb="judge-code"]'),
    judgeMarks: root.querySelector('[data-pb="judge-marks"]'),
    judgeSend: root.querySelector('[data-pb="judge-send"]'),
    judgeAll: root.querySelector('[data-pb="judge-all"]'),
    waiting: root.querySelector('[data-pb="waiting"]'),
    assist: root.querySelector('[data-pb="assist"]'),
    assistHint: root.querySelector('[data-pb="assist-hint"]'),
    rules: root.querySelector('[data-pb="rules"]'),
  };
  let current = bootstrap;
  let marks = [];
  //: "Tout bon" is armed by the first press and sent by the second. It closes
  //: the round, and a one-tap button that ends a game is a button you will one
  //: day end a game with by accident.
  let armed = false;

  const length = () => current.state?.length || 4;
  const letters = () => current.state?.alphabet === 'letters';
  const myLane = () => current.state.lanes[String(current.you)];
  const theirId = () => Object.keys(current.state.lanes).find((id) => id !== String(current.you));
  const myTurn = () => current.state.turn === current.you && current.status !== 'finished';
  const judging = () => myTurn() && current.state.phase === 'judge' && Boolean(myLane().pending);

  /* --- the marking strip (used only when you are the judge) -------------- */
  function paintMarks() {
    if (!els.judgeMarks) return;
    const pending = myLane().pending;
    const code = (pending?.code || '').toUpperCase();
    els.judgeMarks.innerHTML = '';
    for (let i = 0; i < length(); i += 1) {
      const cell = document.createElement('button');
      cell.type = 'button';
      cell.className = `case case--${marks[i] || 'absent'}`;
      cell.dataset.index = String(i);
      cell.textContent = code[i] || '·';
      cell.setAttribute('aria-label', `Case ${i + 1} : ${MARK_LABEL[marks[i] || 'absent']}`);
      els.judgeMarks.appendChild(cell);
    }
  }

  /* --- "tout bon", in one tap --------------------------------------------- */
  function paintArmed() {
    if (!els.judgeAll) return;
    els.judgeAll.classList.toggle('is-armed', armed);
    els.judgeAll.textContent = armed ? 'Confirmer : tout bon' : 'Tout bon — c\'est percé';
  }

  function disarm() {
    if (!armed) return;
    armed = false;
    paintArmed();
  }

  function sendMarks() {
    socket.send('match.action', {
      match: current.id, action: 'judge', payload: { marks: marks.slice() },
    });
    disarm();
  }

  els.judgeMarks?.addEventListener('click', (event) => {
    const cell = event.target.closest('[data-index]');
    if (!cell) return;
    const i = Number(cell.dataset.index);
    marks[i] = CYCLE[(CYCLE.indexOf(marks[i] || 'absent') + 1) % CYCLE.length];
    // Touching a case means you are marking by hand after all.
    disarm();
    paintMarks();
  });

  els.judgeSend?.addEventListener('click', sendMarks);

  els.judgeAll?.addEventListener('click', () => {
    if (!armed) {
      // Fill the strip first, so the second tap confirms something visible
      // rather than something remembered.
      marks = Array.from({ length: length() }, () => 'exact');
      armed = true;
      paintMarks();
      paintArmed();
      return;
    }
    sendMarks();
  });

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
    socket.send('match.action', {
      match: current.id, action: 'attempt', payload: { code: els.codeInput.value },
    });
    els.codeInput.value = '';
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
    if (els.assistHint) {
      els.assistHint.textContent = on
        ? "C'est la machine qui corrige, plus personne n'a à marquer."
        : "C'est ton duo qui corrige tes essais, et toi les siens.";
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
          <thead><tr><th>#</th><th>Essai</th><th>V · J</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>` : '<p class="empty">Le tableau est vide.</p>'}
      ${lane.solved_in ? `<p><strong>Percé en ${lane.solved_in} essais.</strong></p>` : ''}
      ${audit}`;
  }

  function turnLabel(state) {
    if (state.status === 'finished') return 'Partie terminée';
    if (!state.state.started) return `En attente des deux ${letters() ? 'mots' : 'codes'}`;
    if (state.state.phase === 'judge') {
      return myTurn() ? 'À toi de corriger' : 'Ton duo corrige ton essai';
    }
    return myTurn() ? 'À toi de proposer' : 'À ton duo de proposer';
  }

  function render(state) {
    const grew = state.state.length !== current.state?.length;
    current = state;
    const lanes = state.state.lanes;
    const mineId = String(state.you);
    const size = state.state.length;
    const isLetters = letters();
    const mine = lanes[mineId];
    const other = lanes[theirId()];

    els.turn.textContent = turnLabel(state);
    els.turn.className = `turn ${myTurn() ? 'turn--yours' : 'turn--theirs'}`;
    window.duo?.setTension(myTurn());

    els.mine.innerHTML = laneMarkup(mine, { title: isLetters ? 'Ton mot' : 'Ton code', isMine: true, size, isLetters });
    els.theirs.innerHTML = laneMarkup(other, { title: 'Le sien', isMine: false, size, isLetters });
    els.lockForm.hidden = mine.locked;

    // Exactly one of the three panels is ever on screen.
    const canGuess = myTurn() && state.state.phase === 'guess'
      && state.state.started && !other.closed;
    els.guessForm.hidden = !canGuess;
    els.judgePanel.hidden = !judging();
    els.waiting.hidden = canGuess || judging() || !state.state.started
      || state.status === 'finished';
    if (!els.waiting.hidden) {
      els.waiting.textContent = state.state.phase === 'judge'
        ? 'Ton duo est en train de corriger ton essai.'
        : 'Ton duo réfléchit à sa proposition.';
    }

    // The shared pending bar, for the two things you *send* here and then owe an
    // answer on: a proposed code, and a locked secret. Someone else thinking
    // about their own move is not a pending request and does not go on it.
    const votes = state.state.assist_votes || {};
    const askedForAssist = Boolean(votes[mineId]) && !state.state.assist;
    window.duo?.waiting(
      state.status === 'finished' ? null
        : (other.pending && other.pending.by === state.you
          ? `Ton duo corrige ${other.pending.code}`
          : (mine.locked && !other.locked
            ? `Ton ${isLetters ? 'mot' : 'code'} est verrouillé — il manque le sien`
            : (askedForAssist ? 'Machine assistante demandée' : null))),
    );

    root.querySelector('[data-pb="reveal"]').hidden = !(mine.closed && !mine.revealed);
    root.querySelector('[data-pb="concede"]').hidden = !state.state.started || other.closed;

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

    // A fresh strip for each guess you have to mark.
    const pendingCode = mine.pending?.code || '';
    if (grew || marks.length !== size || pendingCode !== (els.judgeCode?.dataset.code || '')) {
      marks = Array.from({ length: size }, () => 'absent');
      // A new guess to mark: nothing carried over from the last one, least of
      // all a primed "tout bon".
      armed = false;
    }
    if (els.judgeCode) {
      els.judgeCode.dataset.code = pendingCode;
      els.judgeCode.textContent = pendingCode;
    }
    paintMarks();
    paintArmed();
    renderAssist(state.state);
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
