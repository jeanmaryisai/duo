/* Character pixel data for the mascots.

   Each character is a small string-based pixel map: one string per row, one
   character per pixel. A single letter maps to a palette colour, so a whole
   animal is a compact, readable block you can edit by eye. `mascot.js` reads
   this data, tints the accent with each partner's ink, and animates it.

   Design choices that keep this easy to extend with a 7th character later:
   - Bodies are drawn WITHOUT a mouth (and mostly without expressive eyes);
     the engine draws eyes/mouth/brows procedurally from the `face` anchors,
     so every character gets the full expression set (blink, happy, cry, …)
     for free without hand-drawing each frame.
   - The lower body (collar + torso + arms + legs) is shared where possible,
     so a new character usually only needs a head and a palette.
   - Two letters are reserved and filled at draw time with the partner ink:
       '@'  accent   (collar / ear-tips)      -> the ink, solid
       'c'  cheek     (blush)                  -> the ink, translucent
     Every other letter comes from the character's `palette`. '.' is empty.

   Grid: 16 wide x 18 tall. Column 0 is the sprite's left; the engine mirrors
   the whole thing horizontally when the character faces left. */

export const SPRITE_W = 16;
export const SPRITE_H = 18;

// Colours shared by most characters (outline / white / pupil). A character's
// own `palette` is merged on top of these, so it can override any of them.
const DEFAULTS = {
  o: '#2a1e17', // outline / dark ink that still reads on the dark-green stage
  w: '#f6f1e4', // white  (eye whites, teeth, fluff)
  e: '#241a13', // pupil
};

/* Shared lower body: rows 10-17.
   10-11 collar (accent '@'),  12-14 torso + arm stubs,  15-16 legs/feet. */
const BODY = [
  '...o@@@@@@@@o...', // 10  collar (ink)
  '..o@@@@@@@@@@o..', // 11  collar (ink)
  '..o####--####o..', // 12  torso + arms, belly '-'
  '..o###----###o..', // 13
  '...o##----##o...', // 14
  '....o##o..o##o..', // 15  legs
  '....oooo..oooo..', // 16  feet
  '................', // 17  (dynamic ground shadow is drawn here by engine)
];

// Panda variant: black arms and legs (letter 'x').
const BODY_PANDA = [
  '...o@@@@@@@@o...',
  '..o@@@@@@@@@@o..',
  '..x####--####x..',
  '..x###----###x..',
  '...x##----##x...',
  '....x##x..x##x..',
  '....xxxx..xxxx..',
  '................',
];

/* --- characters -------------------------------------------------------- */
/* Each: palette (letter -> hex), head (rows 0-9), body (rows 10-17), and the
   procedural-feature anchors the engine needs. `eyes` is [ [x,y,w,h], … ]
   boxes the engine covers/redraws for expressions; `eyeBg` is the letter of
   the colour sitting behind the eyes (so "closed" eyes can paint over the
   baked open eye); `mouth` is [x,y]; `browY` sits just above the eyes;
   `arm` gives shoulder anchors for the procedural raised paw; `foot` is the
   walk-cycle contact row (unused for now but handy for extension). */

const CHARACTERS = {
  cat: {
    label: 'Chat',
    palette: { '#': '#aeb9c6', '+': '#8893a2', '-': '#dde3ea', n: '#e58aa6', p: '#f0a9be' },
    head: [
      '...o........o...', // 0  ear tips
      '..o#o......o#o..', // 1  ears
      '.o#p#o....o#p#o.', // 2  ears (pink inner 'p')
      '..o##########o..', // 3  head
      '.o############o.', // 4
      '.o############o.', // 5
      '.o##ee####ee##o.', // 6  eyes
      '.o##ee####ee##o.', // 7
      '.oc####nn####co.', // 8  nose 'nn', cheeks 'c'
      '...o########o...', // 9
    ],
    body: BODY,
    eyeBg: '#', eyes: [[4, 6, 2, 2], [10, 6, 2, 2]], mouth: [7, 9], browY: 5,
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },

  fox: {
    label: 'Renard',
    palette: { '#': '#e8823c', '+': '#c4661f', '-': '#f3e7cf', n: '#2a1e17' },
    head: [
      '...o........o...', // 0
      '..o#o......o#o..', // 1  pointed ears
      '.o#-#o....o#-#o.', // 2  cream inner ear
      '..o##########o..', // 3
      '.o############o.', // 4
      '.o############o.', // 5
      '.o##ee####ee##o.', // 6  eyes
      '.o##ee####ee##o.', // 7
      '.oc###-nn-###co.', // 8  white muzzle around nose
      '...o########o...', // 9
    ],
    body: BODY,
    eyeBg: '#', eyes: [[4, 6, 2, 2], [10, 6, 2, 2]], mouth: [7, 9], browY: 5,
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },

  bunny: {
    label: 'Lapin',
    palette: { '#': '#e9e2d0', '+': '#c9bda0', '-': '#f6f0e0', n: '#e58aa6', p: '#f0a9be' },
    head: [
      '....o#o..o#o....', // 0  long ears (tips)
      '....opo..opo....', // 1  pink inner
      '....opo..opo....', // 2
      '....o#o..o#o....', // 3
      '..o##########o..', // 4  head
      '.o############o.', // 5
      '.o##ee####ee##o.', // 6  eyes
      '.o##ee####ee##o.', // 7
      '.oc####nn####co.', // 8
      '...o########o...', // 9
    ],
    body: BODY,
    eyeBg: '#', eyes: [[4, 6, 2, 2], [10, 6, 2, 2]], mouth: [7, 9], browY: 5,
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },

  frog: {
    label: 'Grenouille',
    palette: { '#': '#7cc24f', '+': '#5a9a34', '-': '#c8e89b', n: '#2a1e17' },
    head: [
      '................', // 0
      '...o#o..o#o.....', // 1  eye bumps on top
      '...oeo..oeo.....', // 2  eyes
      '..o##########o..', // 3  wide head
      '.o############o.', // 4
      '.o############o.', // 5
      '.oc########co...', // 6  cheeks
      '..oooooooooo....', // 7  wide mouth
      '..o########o....', // 8
      '...o######o.....', // 9
    ],
    body: BODY,
    eyeBg: '#', eyes: [[4, 2, 1, 1], [11, 2, 1, 1]], mouth: [7, 7], browY: 1,
    hasMouth: false, // frog keeps its baked wide mouth
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },

  panda: {
    label: 'Panda',
    palette: { '#': '#eef0ee', '+': '#c9ccc9', '-': '#dfe2df', x: '#2b2b30', o: '#1c1c20', n: '#2b2b30' },
    head: [
      '..xxx......xxx..', // 0  round black ears
      '.xxxxx....xxxxx.', // 1
      '.xxxxx....xxxxx.', // 2
      '..o##########o..', // 3  white head
      '.o############o.', // 4
      '.o#xxx####xxx#o.', // 5  black eye patches ('x')
      '.o#xex####xex#o.', // 6  eyes inside patches
      '.o#xxx####xxx#o.', // 7
      '.oc####nn####co.', // 8  nose
      '...o########o...', // 9
    ],
    body: BODY_PANDA,
    eyeBg: 'x', eyes: [[4, 6, 1, 1], [11, 6, 1, 1]], mouth: [7, 9], browY: 4,
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },

  owl: {
    label: 'Chouette',
    palette: { '#': '#b07a44', '+': '#8a5c2e', '-': '#e8cfa0', y: '#f2b03a' },
    head: [
      '..o..........o..', // 0  ear tuft tips
      '.o##o....o##o...', // 1  tufts
      '.o############o.', // 2  round head
      '.o############o.', // 3
      '.o#wwww##wwww#o.', // 4  big eye discs
      '.o#weww##wwew#o.', // 5  pupils
      '.o#wwwwyywwww#o.', // 6  beak 'y'
      '.o#wwwwyywwww#o.', // 7
      '.oc###yy###co...', // 8  beak point, cheeks
      '...o########o...', // 9
    ],
    body: BODY,
    eyeBg: 'w', eyes: [[3, 4, 4, 4], [9, 4, 4, 4]], mouth: [8, 9], browY: 3,
    hasMouth: false, // owl has a beak, no drawn mouth
    arm: { l: [3, 12], r: [12, 12] }, foot: 16,
  },
};

// Skin aliases: DB values ('bun', 'frog'), French names, English names all
// resolve to a canonical character. Unknown skins fall back to the cat.
const ALIASES = {
  cat: 'cat', chat: 'cat',
  fox: 'fox', renard: 'fox',
  bun: 'bunny', bunny: 'bunny', lapin: 'bunny', rabbit: 'bunny',
  frog: 'frog', grenouille: 'frog',
  panda: 'panda',
  owl: 'owl', chouette: 'owl', hibou: 'owl',
};

export function resolveSkin(name) {
  const key = ALIASES[String(name || '').toLowerCase()] || 'cat';
  const spec = CHARACTERS[key];
  return {
    key,
    label: spec.label,
    palette: { ...DEFAULTS, ...spec.palette },
    rows: [...spec.head, ...spec.body],
    eyeBg: spec.eyeBg,
    eyes: spec.eyes,
    mouth: spec.mouth,
    browY: spec.browY,
    hasMouth: spec.hasMouth !== false,
    arm: spec.arm,
    foot: spec.foot,
  };
}

export const SKIN_KEYS = Object.keys(CHARACTERS);
export const SKIN_LABELS = Object.fromEntries(SKIN_KEYS.map((k) => [k, CHARACTERS[k].label]));

/* --- overlay glyphs ---------------------------------------------------- */
/* Tiny pixel stamps the engine floats in "world" space above the head
   (they don't flip or rotate with the body). Any non-'.' pixel is filled
   with the colour the engine passes in. */
export const GLYPHS = {
  heart: [
    '.#.#.',
    '#####',
    '#####',
    '.###.',
    '..#..',
  ],
  spark: [
    '..#..',
    '..#..',
    '#####',
    '..#..',
    '..#..',
  ],
  star: [
    '..#..',
    '.###.',
    '#####',
    '.###.',
    '..#..',
  ],
  note: [
    '..##',
    '..#.',
    '..#.',
    '###.',
    '###.',
  ],
  drop: [
    '.#.',
    '.#.',
    '###',
    '###',
    '.#.',
  ],
  excl: [
    '#',
    '#',
    '#',
    '.',
    '#',
  ],
  cloud: [
    '.###.',
    '#####',
    '#####',
    '.###.',
  ],
  z: [
    '###',
    '..#',
    '.#.',
    '#..',
    '###',
  ],
};

/* --- dev validation ---------------------------------------------------- */
/* Not called on import (a bad pixel just renders transparent, never crashes).
   Run from a throwaway node script during development to catch typos:
     import { validate } from './sprites.js'; console.log(validate()); */
export function validate() {
  const problems = [];
  const reserved = new Set(['.', '@', 'c']);
  for (const [key, spec] of Object.entries(CHARACTERS)) {
    const palette = { ...DEFAULTS, ...spec.palette };
    const rows = [...spec.head, ...spec.body];
    if (rows.length !== SPRITE_H) problems.push(`${key}: ${rows.length} rows, expected ${SPRITE_H}`);
    rows.forEach((row, y) => {
      if (row.length !== SPRITE_W) problems.push(`${key}: row ${y} is ${row.length} wide, expected ${SPRITE_W}`);
      for (const ch of row) {
        if (reserved.has(ch)) continue;
        if (!(ch in palette)) problems.push(`${key}: row ${y} uses '${ch}' with no palette entry`);
      }
    });
    for (const box of spec.eyes) {
      const [x, y, w, h] = box;
      if (x < 0 || y < 0 || x + w > SPRITE_W || y + h > SPRITE_H) problems.push(`${key}: eye box ${box} out of bounds`);
    }
  }
  return problems;
}
