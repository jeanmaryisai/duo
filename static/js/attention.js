/* Where do I look?
 *
 * duo is two people on two phones who are almost never looking at the same
 * thing at the same moment. Your duo marks your code while you are reading the
 * board; they wave while you are lining up a shot; they win while your thumb is
 * still on the screen. Every cue in this file answers the same question, and
 * they are graded so that the loudest one is the rarest:
 *
 *   a message      → the bubble leans out and back
 *   they acted     → a pop-up that *points* at what changed
 *   they waved     → the mascot drops in from the top and plays it
 *   somebody won   → one big word across the screen
 *
 * All of it is decoration over state that already arrived. Nothing here is the
 * only way to learn anything — the board says it too — which is why it is all
 * safe to skip under `prefers-reduced-motion`.
 */
import { prefersReducedMotion } from './bus.js';

//: The pop-up currently on screen, so a new one can retire it properly — its
//: `visibilitychange` listener lives on `document` and would outlive the node.
let showing = null;

/** Point at something. `target` is an element; the arrow finds its own side. */
export function nudge(text, target, { life = 4200 } = {}) {
  // One at a time. While the tab is hidden the clock below is stopped, so a duo
  // taking four turns while you are elsewhere would otherwise leave four
  // identical pop-ups stacked on the same pixel.
  showing?.();

  const box = target?.getBoundingClientRect?.();
  const node = document.createElement('div');
  node.className = 'nudge';
  node.setAttribute('role', 'status');
  node.textContent = text;
  document.body.appendChild(node);

  if (!box || (!box.width && !box.height)) {
    // Nothing to point at — sit at the bottom, like an ordinary toast. The
    // centring is a class using the `translate` property rather than an inline
    // `transform`, which the entrance keyframes would spend their 0.28s
    // overwriting.
    node.classList.add('nudge--toast');
  } else {
    const size = node.getBoundingClientRect();
    // Above the target if there is room, otherwise below it: an arrow pointing
    // off the top of the screen points at nothing.
    const above = box.top > size.height + 24;
    const top = above ? box.top - size.height - 14 : box.bottom + 14;
    const left = Math.max(8, Math.min(window.innerWidth - size.width - 8,
      box.left + box.width / 2 - size.width / 2));
    node.classList.add(above ? 'nudge--above' : 'nudge--below');
    node.style.left = `${Math.round(left)}px`;
    node.style.top = `${Math.round(top)}px`;
    // The arrow tracks the target, not the middle of the pop-up: clamped to the
    // screen edge, the two are not the same place.
    node.style.setProperty('--arrow-x', `${Math.round(box.left + box.width / 2 - left - 9)}px`);
  }

  // The clock only runs while somebody could be reading it. A pop-up raised for
  // a backgrounded tab whose four seconds expire before you switch back has
  // told nobody anything — and it is raised for a backgrounded tab on purpose.
  let timer = null;
  const done = () => {
    clearTimeout(timer);
    document.removeEventListener('visibilitychange', arm);
    if (showing === done) showing = null;
    node.remove();
  };
  function arm() {
    clearTimeout(timer);
    timer = document.hidden ? null : setTimeout(done, life);
  }
  node.addEventListener('click', done);
  document.addEventListener('visibilitychange', arm);
  showing = done;
  arm();
  return node;
}

/** Drop a mascot in from the top and let it play a gesture. */
export function popMascot({ build, name, label }) {
  if (document.querySelector('.mascot-pop')) return;      // one at a time
  const pop = document.createElement('div');
  pop.className = 'mascot-pop';
  const stage = document.createElement('div');
  stage.style.cssText = 'position:relative;width:56px;height:56px';
  const caption = document.createElement('span');
  caption.className = 'muted';
  caption.textContent = label;
  pop.append(stage, caption);
  document.body.appendChild(pop);

  const mascot = build(stage);
  mascot?.play?.(name);
  // Long enough to see the gesture through, short enough not to become chrome.
  setTimeout(() => pop.remove(), 2600);
}

/** One word, across the screen, when a game ends. */
export function flourish(text, won) {
  const node = document.createElement('div');
  node.className = `flourish flourish--${won ? 'win' : 'lose'}`;
  node.textContent = text;
  document.body.appendChild(node);
  setTimeout(() => node.remove(), 2000);
}

/** The chat bubble leans out and back when a message lands. */
export function buzz(dock) {
  if (!dock || prefersReducedMotion()) return;
  dock.classList.remove('is-buzzing');
  // Reading `offsetWidth` restarts the animation; without it a second message
  // inside the first one's two seconds does nothing at all.
  void dock.offsetWidth;
  dock.classList.add('is-buzzing');
  setTimeout(() => dock.classList.remove('is-buzzing'), 1600);
}
