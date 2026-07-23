/* The line.
   One drawn cable between the two mascots. It sags when the room is idle,
   pulls taut when it is your turn, and a message travels along it as a bead
   from the sender's end to the other. It is the only ambient motion in the
   app, and it always means something. */
import { prefersReducedMotion } from './bus.js';

export class Line {
  constructor(svg) {
    this.svg = svg;
    this.path = svg.querySelector('[data-line="cable"]');
    this.bead = svg.querySelector('[data-line="bead"]');
    this.sag = 26;
    this.sagTarget = 26;
    this.travel = null;
  }

  // Taut vs. slack is a discrete state indicator (whose turn it is), not
  // decorative motion, so it isn't gated on reduced motion.
  setTension(taut) { this.sagTarget = taut ? 6 : 26; }

  // The bead's glide is decorative; for reduced motion it still marks that a
  // message arrived, just much faster instead of a slow travel.
  pulse(fromLeft) {
    this.travel = { t: 0, dir: fromLeft ? 1 : -1, speed: prefersReducedMotion() ? 8 : 1.6 };
  }

  update(dt, a, b, bounds) {
    this.sag += (this.sagTarget - this.sag) * Math.min(1, dt * 5);
    const x1 = a.x * bounds.width;
    const y1 = a.y * bounds.height - 26;
    const x2 = b.x * bounds.width;
    const y2 = b.y * bounds.height - 26;
    const cx = (x1 + x2) / 2;
    const cy = (y1 + y2) / 2 + this.sag;
    this.path.setAttribute('d', `M${x1.toFixed(1)} ${y1.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`);

    if (!this.travel) { this.bead.setAttribute('opacity', '0'); return; }
    this.travel.t += dt * this.travel.speed;
    if (this.travel.t >= 1) { this.travel = null; return; }
    const t = this.travel.dir === 1 ? this.travel.t : 1 - this.travel.t;
    const mt = 1 - t;
    const bx = mt * mt * x1 + 2 * mt * t * cx + t * t * x2;
    const by = mt * mt * y1 + 2 * mt * t * cy + t * t * y2;
    this.bead.setAttribute('cx', bx.toFixed(1));
    this.bead.setAttribute('cy', by.toFixed(1));
    this.bead.setAttribute('opacity', '1');
  }
}
