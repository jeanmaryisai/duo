/* A thumb stick.

   Shared by every game that has to be playable one-thumb-per-hand on a phone.
   It reports a direction and how far the thumb is pushed; what that *means*
   (fly there, aim there, steer that way) is the game's business, not this
   file's.

   Pointer events only, so one finger per stick works without any of the
   touch-identifier bookkeeping `touchmove` would need. The pad captures its
   pointer, so a thumb that slides off the pad keeps steering instead of
   silently dropping the input mid-turn — which on a phone reads as the
   controls sticking.
*/
export function mountStick({ pad, knob, onChange, deadZone = 0.08 }) {
  const state = { active: false, angle: 0, power: 0, dx: 0, dy: 0 };

  const emit = () => onChange?.(state);

  function place(event) {
    const rect = pad.getBoundingClientRect();
    const max = rect.width / 2;
    let dx = event.clientX - (rect.left + rect.width / 2);
    let dy = event.clientY - (rect.top + rect.height / 2);
    const dist = Math.hypot(dx, dy);
    if (dist > max) { dx *= max / dist; dy *= max / dist; }

    state.active = true;
    state.dx = dx;
    state.dy = dy;
    state.power = Math.min(1, dist / max);
    // Below the dead zone the angle is noise — a resting thumb wobbles.
    if (state.power > deadZone) state.angle = Math.atan2(dy, dx);
    if (knob) knob.style.transform = `translate(${dx.toFixed(0)}px, ${dy.toFixed(0)}px)`;
    emit();
  }

  function release(event) {
    if (event?.pointerId != null && pad.hasPointerCapture?.(event.pointerId)) {
      pad.releasePointerCapture(event.pointerId);
    }
    state.active = false;
    state.power = 0;
    state.dx = state.dy = 0;
    if (knob) knob.style.transform = 'translate(0px, 0px)';
    emit();
  }

  pad.addEventListener('pointerdown', (event) => {
    event.preventDefault();
    pad.setPointerCapture(event.pointerId);
    place(event);
  });
  pad.addEventListener('pointermove', (event) => { if (state.active) place(event); });
  pad.addEventListener('pointerup', release);
  pad.addEventListener('pointercancel', release);
  // A stick must never keep steering after the browser takes the pointer away
  // (a notification, a call, the app going to the background).
  window.addEventListener('blur', () => release());

  return state;
}

/** True on a device whose primary input is a finger — a laptop keeps its
 *  keyboard and mouse and gets no fake joystick. */
export function isTouchDevice() {
  return matchMedia('(hover: none), (pointer: coarse)').matches;
}

const TOUCH_PREF = 'duo.touch';

/** Whether the on-screen pads should be up.
 *
 *  Detection is a starting guess, not an answer. A tablet in a keyboard case
 *  reports a coarse pointer and gets pads it does not want; a tablet held in two
 *  hands reports the same thing and wants them badly. Only the person holding it
 *  knows, so the guess is overridable and the choice is remembered.
 */
export function touchControlsOn() {
  try {
    const saved = localStorage.getItem(TOUCH_PREF);
    if (saved === 'on') return true;
    if (saved === 'off') return false;
  } catch { /* private mode: fall through to detection */ }
  return isTouchDevice();
}

/** Wire a button that flips the pads on and off.
 *
 *  `apply` is called immediately and on every change, so a game never has to
 *  read the preference itself — it just says what to do with the answer.
 */
export function mountTouchToggle({ button, apply }) {
  let on = touchControlsOn();

  const paint = () => {
    apply(on);
    if (!button) return;
    button.setAttribute('aria-pressed', String(on));
    button.textContent = on ? 'Commandes tactiles' : 'Commandes clavier';
  };

  button?.addEventListener('click', () => {
    on = !on;
    try { localStorage.setItem(TOUCH_PREF, on ? 'on' : 'off'); } catch { /* ignore */ }
    paint();
  });

  paint();
}
