/* The one place in the app that says "you did something, and your duo has not
   answered yet."

   Every game had its own sentence for this, in its own corner, in its own words,
   and half of them had none at all — so sending a code and getting a blank
   screen back was indistinguishable from the app having dropped it. This is a
   single bar in a single place on every page, so the answer to "did that go
   through?" is always in the same spot.

   Two things make it honest rather than decorative:

   * **It counts.** A pending state with no clock reads as frozen after about
     five seconds. The elapsed time is the difference between "waiting" and
     "stuck".
   * **It says whether they are even here.** Waiting for somebody who closed the
     tab is not waiting, and the bar has to be able to tell you that — which is
     what `presence` is for below.

   The dots are a CSS animation, so the global `prefers-reduced-motion` rule in
   duo.css already stops them; nothing here drives motion from JS. */

export function mountWaiting({ bus, socket, you }) {
  const root = document.querySelector('[data-waiting]');
  if (!root) return { set: () => {}, clear: () => {} };
  const label = root.querySelector('[data-waiting-text]');
  const meta = root.querySelector('[data-waiting-meta]');

  let message = null;
  let since = 0;
  let partnerHere = false;
  //: Set once we have heard from the partner at all. Until then "not connected"
  //: would be a guess, and a bar that guesses is worse than a bar that is quiet.
  let heard = false;

  /* --- who is actually on the other end ---------------------------------
     There is no server-side presence registry, so a client that connects
     *second* would never learn that the first one is already there: it missed
     the join. So an incumbent answers a newcomer's arrival with its own — once,
     guarded by `partnerHere`, or the two of them would announce at each other
     forever. */
  bus.on('presence.join', ({ user }) => {
    if (user === you) return;
    const known = partnerHere;
    partnerHere = true;
    heard = true;
    if (!known) socket.send('presence.here', {});
    paint();
  });

  bus.on('presence.leave', ({ user }) => {
    if (user === you) return;
    partnerHere = false;
    heard = true;
    paint();
  });

  function paint() {
    root.hidden = !message;
    if (!message) return;
    label.textContent = message;
    const seconds = Math.floor((Date.now() - since) / 1000);
    const clock = seconds < 60
      ? `depuis ${seconds} s`
      : `depuis ${Math.floor(seconds / 60)} min`;
    meta.textContent = heard && !partnerHere
      ? `${clock} · ton duo n'a pas la page ouverte`
      : clock;
    root.classList.toggle('is-cold', heard && !partnerHere);
  }

  // One second is a clock tick, not an animation: it changes text, and text
  // that stands still for a minute is what made the old states look frozen.
  setInterval(paint, 1000);

  return {
    /** Show the bar. Passing the same message twice does **not** restart the
     *  clock — a re-render on every snapshot would otherwise pin it at 0 s. */
    set(text) {
      if (!text) return this.clear();
      if (text !== message) {
        message = text;
        since = Date.now();
      }
      paint();
      return undefined;
    },
    clear() {
      message = null;
      paint();
      return undefined;
    },
  };
}
