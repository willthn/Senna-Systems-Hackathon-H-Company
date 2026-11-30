import { useEffect, useState } from "react";

// Decorative right side of the login page, in the spirit of the HappyRobot login.
// One grid: a connected cluster of cells grows and shrinks (outlines draw in, fade out).
// S-curves run corner to corner across drawn cells of the cluster, and photos
// (high-speed train, metro, tram) only appear inside a drawn cell, always on top,
// never in a cell a curve is crossing. The cluster has cells
// touching the form's right edge (x = 0) only at the middle of the screen (two cells at most),
// and those appear and disappear over time.
// Pure decoration, no data. Photos: Unsplash, free licence (front/src/login/photos/).

const CELL = 100;
const COLS = 8;
const ROWS = 10;
const TICK_MS = 450;
const MIN_CELLS = 13;
const MAX_CELLS = 20;
const MAX_PHOTOS = 3;
const CELL_IN_MS = 800;
const CELL_OUT_MS = 1000;
const CURVE_MS = 4200;
const PHOTO_MS = 5200;

/** The only rows of the first column (touching the form): the two cells around the middle of the screen. */
const EDGE_ROWS = [4, 5];
const CENTER = { col: 3, row: 4.5 };

const PHOTOS = Object.values(
  import.meta.glob<string>("./photos/*.jpg", { eager: true, query: "?url", import: "default" }),
);

interface Cell { key: string; col: number; row: number; born: number; delay: number; leaving: number | null }
/** cells: the keys of the cells the curve crosses (one or two). */
interface Curve { id: number; born: number; delay: number; d: string; cells: string[] }
interface Photo { id: number; born: number; delay: number; key: string; src: string }
interface Scene { cells: Map<string, Cell>; curves: Curve[]; photos: Photo[] }

const rand = (n: number) => Math.floor(Math.random() * n);
const pick = <T,>(list: readonly T[]): T => list[rand(list.length)];
const keyOf = (col: number, row: number) => `${col},${row}`;
const parse = (key: string) => key.split(",").map(Number) as [number, number];
// Cells touching by an edge or by a corner: gives the airy, checkered cluster of the reference.
const neighbours = (col: number, row: number): [number, number][] => [
  [col + 1, row], [col - 1, row], [col, row + 1], [col, row - 1],
  [col + 1, row + 1], [col + 1, row - 1], [col - 1, row + 1], [col - 1, row - 1],
];
// Roughly a diamond around CENTER, except against the form where any of EDGE_ROWS is allowed.
const inside = (col: number, row: number) =>
  col >= 0 && col < COLS && row >= 1 && row < ROWS - 1 &&
  (col === 0 ? EDGE_ROWS.includes(row) : Math.abs(col - CENTER.col) / 4.6 + Math.abs(row - CENTER.row) / 4.6 <= 1);

let nextId = 1;

/** The cluster stays in one piece without `without`. */
function canRemove(cells: Map<string, Cell>, without: string): boolean {
  const live = [...cells.values()].filter((c) => c.leaving === null && c.key !== without);
  if (!live.length) return false;
  const set = new Set(live.map((c) => c.key));
  const seen = new Set<string>();
  const stack = [live[0].key];
  while (stack.length) {
    const k = stack.pop()!;
    if (seen.has(k)) continue;
    seen.add(k);
    const [c, r] = parse(k);
    for (const [nc, nr] of neighbours(c, r)) if (set.has(keyOf(nc, nr))) stack.push(keyOf(nc, nr));
  }
  return seen.size === set.size;
}

function growCandidates(cells: Map<string, Cell>): [number, number][] {
  const out: [number, number][] = [];
  for (const c of cells.values()) {
    if (c.leaving !== null) continue;
    for (const [nc, nr] of neighbours(c.col, c.row)) {
      if (inside(nc, nr) && !cells.has(keyOf(nc, nr))) out.push([nc, nr]);
    }
  }
  return out;
}

/** One step of the choreography. `delay` is 0 live, negative when pre-rolling the first frame. */
function step(scene: Scene, now: number, delay: number): Scene {
  const cells = new Map(scene.cells);
  for (const c of cells.values()) if (c.leaving !== null && now - c.leaving > CELL_OUT_MS) cells.delete(c.key);
  const curves = scene.curves.filter((c) => now - c.born < CURVE_MS);
  const photos = scene.photos.filter((p) => now - p.born < PHOTO_MS);
  const live = [...cells.values()].filter((c) => c.leaving === null);
  const drawn = live.filter((c) => now - c.born >= CELL_IN_MS);
  const withPhoto = new Set(photos.map((p) => p.key));
  const withCurve = new Set(curves.flatMap((c) => c.cells));

  // Grow or shrink the cluster by one cell.
  const grow = live.length < MIN_CELLS || (live.length < MAX_CELLS && Math.random() < 0.55);
  if (grow) {
    const options = growCandidates(cells);
    if (options.length) {
      // Prefer cells away from the middle rows (spread in height) and, now and then, a new
      // cell against the form, so the cells touching the form keep changing.
      const weighted = options.flatMap((o) =>
        o[0] === 0 ? [o, o, o] : Math.abs(o[1] - CENTER.row) > 1.5 ? [o, o] : [o],
      );
      const [col, row] = pick(weighted);
      cells.set(keyOf(col, row), { key: keyOf(col, row), col, row, born: now, delay, leaving: null });
    }
  } else {
    // Cells against the form are removed more eagerly, again so that they change.
    const removable = live.filter((c) => !withPhoto.has(c.key) && !withCurve.has(c.key) && canRemove(cells, c.key));
    if (removable.length) {
      const c = pick(removable.flatMap((r) => (r.col === 0 ? [r, r, r] : [r])));
      cells.set(c.key, { ...c, leaving: now });
    }
  }

  // Extra move on the form's edge (at most the two middle cells): they disappear and come back.
  if (Math.random() < 0.25) {
    const edge = [...cells.values()].filter((c) => c.leaving === null && c.col === 0);
    const droppable = edge.filter((c) => !withPhoto.has(c.key) && !withCurve.has(c.key) && canRemove(cells, c.key));
    if (droppable.length && Math.random() < (edge.length === 2 ? 0.6 : 0.35)) {
      const c = pick(droppable);
      cells.set(c.key, { ...c, leaving: now });
    } else {
      const options = growCandidates(cells).filter(([col]) => col === 0);
      if (options.length) {
        const [col, row] = pick(options);
        cells.set(keyOf(col, row), { key: keyOf(col, row), col, row, born: now, delay, leaving: null });
      }
    }
  }

  // An S-curve corner to corner across a drawn cell (or two side by side), never over a photo.
  const free = drawn.filter((c) => !withPhoto.has(c.key) && !withCurve.has(c.key));
  if (Math.random() < 0.8 && free.length) {
    const c = pick(free);
    const x = c.col * CELL;
    const y = c.row * CELL;
    const down = Math.random() < 0.5;
    const right = keyOf(c.col + 1, c.row);
    const wide = Math.random() < 0.35 && free.some((o) => o.key === right);
    if (Math.random() < 0.6) {
      const w = wide ? 2 * CELL : CELL;
      const [y0, y1] = down ? [y, y + CELL] : [y + CELL, y];
      const d = `M ${x} ${y0} C ${x + w / 2} ${y0} ${x + w / 2} ${y1} ${x + w} ${y1}`;
      curves.push({ id: nextId++, born: now, delay, d, cells: wide ? [c.key, right] : [c.key] });
    } else {
      const [x0, x1] = down ? [x, x + CELL] : [x + CELL, x];
      const d = `M ${x0} ${y} C ${x0} ${y + CELL / 2} ${x1} ${y + CELL / 2} ${x1} ${y + CELL}`;
      curves.push({ id: nextId++, born: now, delay, d, cells: [c.key] });
    }
  }

  // A photo inside a drawn cell with no curve, never next to another photo.
  if (PHOTOS.length && photos.length < MAX_PHOTOS && Math.random() < 0.3) {
    const busy = new Set(curves.flatMap((c) => c.cells));
    const spots = drawn.filter((c) =>
      c.row >= 2 && c.row <= 7 && !busy.has(c.key) &&
      !photos.some((p) => {
        const [pc, pr] = parse(p.key);
        return Math.abs(pc - c.col) + Math.abs(pr - c.row) < 3;
      }),
    );
    if (spots.length) {
      const used = new Set(photos.map((p) => p.src));
      const unused = PHOTOS.filter((src) => !used.has(src));
      photos.push({ id: nextId++, born: now, delay, key: pick(spots).key, src: pick(unused.length ? unused : PHOTOS) });
    }
  }
  return { cells, curves, photos };
}

/** Pre-roll the choreography so the first frame already shows a full cluster. */
function initialScene(): Scene {
  const now = performance.now();
  const start = now - 60 * TICK_MS;
  const row = pick(EDGE_ROWS);
  let scene: Scene = { cells: new Map(), curves: [], photos: [] };
  scene.cells.set(keyOf(0, row), { key: keyOf(0, row), col: 0, row, born: start, delay: start - now, leaving: null });
  for (let i = 59; i > 0; i -= 1) {
    const t = now - i * TICK_MS;
    scene = step(scene, t, t - now);
  }
  return scene;
}

const reducedMotion = () => {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
};

export function TransitGrid() {
  const [scene, setScene] = useState<Scene>(initialScene);

  useEffect(() => {
    if (reducedMotion()) return;
    const timer = window.setInterval(() => setScene((s) => step(s, performance.now(), 0)), TICK_MS);
    return () => window.clearInterval(timer);
  }, []);

  // Order matters: cells, then curves, then photos on top of everything.
  return (
    <svg className="tg" viewBox={`0 0 ${COLS * CELL} ${ROWS * CELL}`} preserveAspectRatio="xMinYMid slice" aria-hidden="true">
      {[...scene.cells.values()].map((c) => (
        <rect
          key={c.key + (c.leaving === null ? "" : ":out")}
          className={c.leaving === null ? "tg-cell" : "tg-cell tg-cell-out"}
          style={c.leaving === null ? { animationDuration: `${CELL_IN_MS}ms`, animationDelay: `${c.delay}ms` } : { animationDuration: `${CELL_OUT_MS}ms` }}
          x={c.col * CELL}
          y={c.row * CELL}
          width={CELL}
          height={CELL}
          pathLength={1}
        />
      ))}
      {scene.curves.map((c) => (
        <path key={c.id} className="tg-curve" d={c.d} pathLength={1}
          style={{ animationDuration: `${CURVE_MS}ms`, animationDelay: `${c.delay}ms` }} />
      ))}
      {scene.photos.map((p) => {
        const [col, row] = parse(p.key);
        const timing = { animationDuration: `${PHOTO_MS}ms`, animationDelay: `${p.delay}ms` };
        return (
          <g key={p.id} className="tg-photo" style={timing}>
            <svg x={col * CELL} y={row * CELL} width={CELL} height={CELL} viewBox="0 0 100 100">
              <rect width={100} height={100} fill="#ffffff" />
              <image className="tg-photo-img" href={p.src} width={100} height={100} preserveAspectRatio="xMidYMid slice" style={timing} />
            </svg>
            <rect className="tg-photo-frame" x={col * CELL} y={row * CELL} width={CELL} height={CELL} />
          </g>
        );
      })}
    </svg>
  );
}
