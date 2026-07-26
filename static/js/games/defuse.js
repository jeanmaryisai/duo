/* Désamorçage — two very different screens from one redacted state.

   For the module in front of you, the server sent you either `view` (you are
   holding the bomb) or `manual` (you are reading). This file never has both, so
   it cannot accidentally show you your partner's half. */
const WIRE_HEX = {
  rouge: '#e03131', bleu: '#4c8ef0', vert: '#4fbf6a',
  jaune: '#f2c94c', noir: '#2b3a30', blanc: '#f2ede0',
};

const escape = (value) => String(value).replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

export function mountDefuse({ root, bus, socket, bootstrap }) {
  const els = {
    clock: root.querySelector('[data-df="clock"]'),
    strikes: root.querySelector('[data-df="strikes"]'),
    arm: root.querySelector('[data-df="arm"]'),
    armNote: root.querySelector('[data-df="arm-note"]'),
    stage: root.querySelector('[data-df="stage"]'),
    steps: root.querySelector('[data-df="steps"]'),
    verdict: root.querySelector('[data-df="verdict"]'),
  };
  let current = bootstrap;
  let ticking = null;
  let calledTime = false;

  els.arm?.addEventListener('click', () => {
    const mine = Boolean(current.state.armed_votes?.[String(current.you)]);
    socket.send('match.action', { match: current.id, action: 'arm', payload: { ready: !mine } });
  });

  // One delegated listener for every control the module renders.
  els.stage?.addEventListener('click', (event) => {
    const target = event.target.closest('[data-value]');
    if (!target || target.disabled) return;
    socket.send('match.action', {
      match: current.id, action: 'input', payload: { value: target.dataset.value },
    });
  });

  /* --- the fuse --------------------------------------------------------- */
  function paintClock() {
    const deadline = current.state.deadline;
    if (!deadline) {
      els.clock.textContent = '—:—';
      els.clock.classList.remove('is-urgent');
      return;
    }
    const left = Math.max(0, (new Date(deadline) - Date.now()) / 1000);
    const minutes = Math.floor(left / 60);
    const seconds = Math.floor(left % 60);
    els.clock.textContent = `${minutes}:${String(seconds).padStart(2, '0')}`;
    els.clock.classList.toggle('is-urgent', left < 30);
    // The server owns the deadline; when our clock says zero we only ask it to
    // look. Once, so a stalled socket doesn't turn into a flood.
    if (left <= 0 && !calledTime && !current.state.boom && !current.state.defused) {
      calledTime = true;
      socket.send('match.action', { match: current.id, action: 'check', payload: {} });
    }
  }

  /* --- module rendering ------------------------------------------------- */
  function holderMarkup(module) {
    const view = module.view;
    const off = module.solved || current.state.boom || !module.current;
    if (module.type === 'wires') {
      return `
        <p class="muted">Décris ces fils à ton duo, dans l'ordre. Il te dira lequel couper.</p>
        <div class="wires">${view.wires.map((color, index) => `
          <button type="button" class="wire" data-value="${index}" ${off ? 'disabled' : ''}
                  style="--wire:${WIRE_HEX[color] || '#f2ede0'}">
            <span class="wire__n">${index + 1}</span>
            <span class="wire__line"></span>
            <span class="wire__name">${escape(color)}</span>
          </button>`).join('')}</div>`;
    }
    if (module.type === 'keypad') {
      return `
        <p class="muted">Lis-lui ces quatre symboles. Il te dira dans quel ordre appuyer.</p>
        <div class="keypad">${view.keys.map((key) => `
          <button type="button" class="keycap" data-value="${escape(key)}" ${off ? 'disabled' : ''}>
            ${escape(key)}
          </button>`).join('')}</div>`;
    }
    return `
      <p class="muted">Dis-lui ce qu'affiche l'écran. Il te dira sur quel mot appuyer.</p>
      <p class="bomb-display">${escape(view.display)}</p>
      <div class="keypad">${view.buttons.map((word) => `
        <button type="button" class="keycap keycap--word" data-value="${escape(word)}" ${off ? 'disabled' : ''}>
          ${escape(word)}
        </button>`).join('')}</div>`;
  }

  function readerMarkup(module) {
    const manual = module.manual;
    if (module.type === 'wires') {
      return `
        <p class="muted">Ton duo a ${manual.count} fils. Applique la première règle qui colle,
        et dis-lui quel fil couper.</p>
        <ol class="manual">${manual.rules.map((rule) => `<li>${escape(rule)}</li>`).join('')}</ol>`;
    }
    if (module.type === 'keypad') {
      return `
        <p class="muted">Voici la colonne. Ses quatre symboles doivent être enfoncés dans
        <strong>cet ordre-là</strong>.</p>
        <ol class="manual manual--column">${manual.column.map((symbol) => `
          <li><span class="keycap keycap--flat">${escape(symbol)}</span></li>`).join('')}</ol>`;
    }
    return `
      <p class="muted">Demande-lui ce qu'affiche l'écran, puis lis la ligne correspondante.</p>
      <table class="ledger"><thead><tr><th>Affiche</th><th>Appuie sur</th></tr></thead>
        <tbody>${manual.table.map((row) => `
          <tr><td class="mono">${escape(row.shows)}</td><td class="mono">${escape(row.press)}</td></tr>`).join('')}
        </tbody></table>`;
  }

  function moduleMarkup(module) {
    const role = module.role === 'holder' ? 'Tu tiens la bombe' : 'Tu as le manuel';
    const body = module.role === 'holder' ? holderMarkup(module) : readerMarkup(module);
    const progress = module.type === 'keypad' && module.progress.length
      ? `<p class="mono muted">Enfoncés : ${module.progress.map(escape).join(' ')}</p>`
      : '';
    return `
      <article class="card ${module.role === 'holder' ? 'card--one' : 'card--two'} stack">
        <div class="row">
          <h3 style="margin:0">${escape(module.label)}</h3>
          <span class="pill mono">${role}</span>
        </div>
        ${body}
        ${progress}
      </article>`;
  }

  function render(state) {
    current = state;
    const s = state.state;

    els.strikes.textContent = '✕'.repeat(s.strikes) + '·'.repeat(Math.max(0, s.max_strikes - s.strikes));
    els.strikes.classList.toggle('is-urgent', s.strikes >= s.max_strikes - 1);

    const mineArmed = Boolean(s.armed_votes?.[String(state.you)]);
    els.arm.hidden = s.armed;
    els.arm.setAttribute('aria-pressed', String(mineArmed));
    els.arm.textContent = mineArmed ? 'Prêt — en attente de ton duo' : 'Je suis prêt';
    els.armNote.hidden = s.armed;
    els.armNote.textContent = 'Le chrono ne part que quand vous êtes prêts tous les deux.';

    // Only the module in play, plus the ones already behind you for reference.
    const shown = s.modules.filter((m) => m.current || m.solved || s.boom);
    els.stage.innerHTML = shown.map(moduleMarkup).join('');

    els.steps.innerHTML = s.modules.map((m, i) => `
      <span class="step ${m.solved ? 'is-done' : (m.current ? 'is-now' : '')}">${i + 1}</span>`).join('');

    els.verdict.hidden = !(s.boom || s.defused);
    if (s.boom) {
      els.verdict.className = 'card card--shared is-boom';
      els.verdict.innerHTML = '<h3>Boum.</h3><p class="muted">Les deux moitiés sont affichées ci-dessus — regardez où ça a dérapé.</p>';
    } else if (s.defused) {
      els.verdict.className = 'card card--shared';
      els.verdict.innerHTML = `<h3>Désamorcée ✦</h3><p class="muted">À deux, avec ${s.strikes} erreur(s).</p>`;
    }

    paintClock();
    if (!ticking && s.armed) ticking = setInterval(paintClock, 250);
    if (ticking && (s.boom || s.defused)) { clearInterval(ticking); ticking = null; }

    // The shared pending bar. "Ready" is the one thing you send here that the
    // other has to answer before the clock starts.
    window.duo?.waiting(mineArmed && !s.armed ? 'Tu es prêt — il manque ton duo' : null);
  }

  bus.on('match.state', (state) => { if (state.id === current.id) render(state); });
  render(bootstrap);
}
