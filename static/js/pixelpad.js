/* A small pixel canvas: draw on it, read it back, or show it read-only.

   Two things here exist purely so the game is playable *by voice*, which is the
   whole point of Miroir: graph-paper rules every 4 cases, and numbered rows and
   columns. Without them "la case en haut à droite du truc" is the best either
   of you can manage.
*/
export const PALETTE = [
  null,        // 0 — empty
  '#f2ede0',   // 1 crème
  '#f0426b',   // 2 framboise
  '#4fbf6a',   // 3 feuille
  '#f2c94c',   // 4 beurre
  '#ff9f43',   // 5 abricot
  '#9ad7ff',   // 6 ciel
];
export const PALETTE_NAMES = [
  'gomme', 'crème', 'framboise', 'feuille', 'beurre', 'abricot', 'ciel',
];

const GUTTER = 16;          // room for the row/column numbers
const GRID = 'rgba(242,237,224,.10)';
const GRID_MAJOR = 'rgba(242,237,224,.26)';
const PAPER = '#0f1813';

export class PixelPad {
  constructor({ canvas, size, colors = 6, readOnly = false, onChange = null,
                labels = true, limit = Infinity }) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.size = size;
    this.colors = colors;
    this.readOnly = readOnly;
    this.onChange = onChange;
    this.labels = labels;
    //: How many cells may be filled at once. Enforced here as well as on the
    //  server, so running out of paint feels like the brush stopping rather
    //  than like an error message after the fact.
    this.limit = limit;
    this.cells = new Array(size * size).fill(0);
    this.color = 1;
    this.wrong = null;      // indices to circle after a reveal
    this.half = null;       // …of which these are worth a point: right pixel, wrong paint
    this.ghost = null;      // a second grid drawn faintly underneath

    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this._painting = false;
    this._observer = new ResizeObserver(() => this.resize());
    this._observer.observe(canvas);
    this.resize();
    // Always bound: `readOnly` is checked at paint time, because a pad becomes
    // read-only mid-game (the moment you lock or hand in) and rebinding
    // listeners for that would be a way to leave one attached by accident.
    this._bindPainting();
  }

  /* --- geometry --------------------------------------------------------- */
  resize() {
    const rect = this.canvas.getBoundingClientRect();
    const side = Math.max(80, Math.min(rect.width, rect.height || rect.width));
    this.canvas.width = Math.round(side * this.dpr);
    this.canvas.height = Math.round(side * this.dpr);
    this.gutter = this.labels ? GUTTER : 0;
    this.cell = (side - this.gutter) / this.size;
    this.scale = this.dpr;
    this.draw();
  }

  _cellAt(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    const x = ((clientX - rect.left) / rect.width) * (this.canvas.width / this.dpr) - this.gutter;
    const y = ((clientY - rect.top) / rect.height) * (this.canvas.height / this.dpr) - this.gutter;
    const col = Math.floor(x / this.cell);
    const row = Math.floor(y / this.cell);
    if (col < 0 || row < 0 || col >= this.size || row >= this.size) return -1;
    return row * this.size + col;
  }

  /* --- painting --------------------------------------------------------- */
  _bindPainting() {
    const paint = (event) => {
      if (this.readOnly) return;
      const index = this._cellAt(event.clientX, event.clientY);
      if (index < 0) return;
      if (this.cells[index] === this.color) return;
      // Painting a fresh cell costs paint; erasing and recolouring do not.
      if (this.color && !this.cells[index] && this.spent() >= this.limit) return;
      this.cells[index] = this.color;
      this.draw();
      this.onChange?.(this.cells);
    };
    this.canvas.style.touchAction = 'none';
    this.canvas.addEventListener('pointerdown', (event) => {
      if (this.readOnly) return;
      event.preventDefault();
      this.canvas.setPointerCapture(event.pointerId);
      this._painting = true;
      paint(event);
    });
    this.canvas.addEventListener('pointermove', (event) => {
      if (this._painting) paint(event);
    });
    const stop = () => { this._painting = false; };
    this.canvas.addEventListener('pointerup', stop);
    this.canvas.addEventListener('pointercancel', stop);
  }

  /* --- state ------------------------------------------------------------ */
  setCells(cells) {
    if (!cells) return;
    this.cells = cells.slice();
    this.draw();
  }

  getCells() {
    return this.cells.slice();
  }

  /** How much paint is on the board. */
  spent() {
    return this.cells.reduce((n, value) => n + (value ? 1 : 0), 0);
  }

  setColor(index) {
    this.color = index;
  }

  clear() {
    this.cells.fill(0);
    this.draw();
    this.onChange?.(this.cells);
  }

  /** After a reveal: the original underneath, the mistakes ringed. */
  reveal({ ghost = null, wrong = null, half = null } = {}) {
    this.ghost = ghost;
    this.wrong = wrong;
    this.half = half;
    this.draw();
  }

  /* --- drawing ---------------------------------------------------------- */
  draw() {
    const { ctx, size, cell, gutter } = this;
    const side = this.canvas.width / this.dpr;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, side, side);
    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, side, side);

    if (this.ghost) {
      ctx.globalAlpha = 0.3;
      this._paintCells(this.ghost);
      ctx.globalAlpha = 1;
    }
    this._paintCells(this.cells);

    // Graph-paper rules: light every case, stronger every four, so you can say
    // "trois cases après la grosse ligne" and be understood.
    for (let i = 0; i <= size; i += 1) {
      const at = gutter + i * cell;
      ctx.strokeStyle = i % 4 === 0 ? GRID_MAJOR : GRID;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(Math.round(at) + 0.5, gutter);
      ctx.lineTo(Math.round(at) + 0.5, side);
      ctx.moveTo(gutter, Math.round(at) + 0.5);
      ctx.lineTo(side, Math.round(at) + 0.5);
      ctx.stroke();
    }

    // Two rings, because two of those cases are not the same kind of miss: a
    // case where you found the pixel but not the paint still scored a point,
    // and ringing it like an outright error would misreport your own score.
    if (this.wrong || this.half) {
      const half = new Set(this.half || []);
      const ring = (index, colour) => {
        const col = index % size;
        const row = Math.floor(index / size);
        ctx.strokeStyle = colour;
        ctx.strokeRect(gutter + col * cell + 1, gutter + row * cell + 1, cell - 2, cell - 2);
      };
      ctx.lineWidth = 2;
      (this.wrong || []).forEach((index) => { if (!half.has(index)) ring(index, '#ff9f43'); });
      half.forEach((index) => ring(index, '#f2c94c'));
    }

    if (this.labels) this._paintLabels(side);
  }

  _paintCells(cells) {
    const { ctx, size, cell, gutter } = this;
    for (let index = 0; index < cells.length; index += 1) {
      const value = cells[index];
      if (!value) continue;
      const col = index % size;
      const row = Math.floor(index / size);
      ctx.fillStyle = PALETTE[value] || PALETTE[1];
      ctx.fillRect(gutter + col * cell, gutter + row * cell, Math.ceil(cell), Math.ceil(cell));
    }
  }

  _paintLabels(side) {
    const { ctx, size, cell, gutter } = this;
    ctx.fillStyle = '#6f8a78';
    ctx.font = '9px "JetBrains Mono", monospace';
    ctx.textBaseline = 'middle';
    // Every case on a small grid, every second one when they would collide.
    const step = cell < 14 ? 2 : 1;
    for (let i = 0; i < size; i += step) {
      const label = String(i + 1);
      ctx.textAlign = 'center';
      ctx.fillText(label, gutter + i * cell + cell / 2, gutter / 2);
      ctx.textAlign = 'right';
      ctx.fillText(label, gutter - 3, gutter + i * cell + cell / 2);
    }
    ctx.textAlign = 'left';
  }

  destroy() {
    this._observer.disconnect();
  }
}

/** Build a row of colour swatches wired to a pad. */
export function mountPalette(root, pad, colors) {
  root.innerHTML = '';
  const buttons = [];
  for (let index = 0; index <= colors; index += 1) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'swatch';
    button.dataset.color = String(index);
    button.title = PALETTE_NAMES[index] || `couleur ${index}`;
    button.setAttribute('aria-label', button.title);
    if (index === 0) {
      button.classList.add('swatch--eraser');
      button.textContent = '×';
    } else {
      button.style.background = PALETTE[index];
    }
    button.addEventListener('click', () => {
      pad.setColor(index);
      buttons.forEach((b) => b.setAttribute('aria-pressed', String(b === button)));
    });
    root.appendChild(button);
    buttons.push(button);
  }
  buttons[1]?.setAttribute('aria-pressed', 'true');
  pad.setColor(1);
  return buttons;
}
