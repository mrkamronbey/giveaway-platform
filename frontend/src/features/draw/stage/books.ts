export interface Volume {
  name: string;
  width: number;
  height: number;
  cloth: string;
  bands: number;
}

const CLOTH = ["#6b45c9", "#1d7478", "#a8404a", "#3a5fae", "#567a36", "#b0672a", "#83346a", "#34566b"];

function hash(text: string): number {
  let h = 7;
  for (let i = 0; i < text.length; i++) h = Math.imul(h, 31) + text.charCodeAt(i);
  h = Math.imul(h ^ (h >>> 16), 0x45d9f3b);
  return (h ^ (h >>> 15)) >>> 0;
}

/** A person's book always looks the same: on the shelf, in the hands and in the list. */
export const clothOf = (name: string) => CLOTH[hash(name) % CLOTH.length]!;

export function volume(name: string, shelf: number): Volume {
  const h = hash(name);
  return {
    name,
    width: Math.round(shelf * (0.165 + ((h >>> 3) % 5) * 0.011)),
    height: Math.round(shelf * (0.8 + ((h >>> 6) % 6) * 0.035)),
    cloth: clothOf(name),
    bands: (h >>> 9) % 3,
  };
}

/** The largest lettering with which the whole name still fits on the spine. */
export const lettering = (v: Pick<Volume, "name" | "width" | "height">) => Math.max(9, Math.min(v.width * 0.36, 26, (v.height * 0.78) / (v.name.length * 0.58)));

function shuffled<T>(list: T[]): T[] {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j]!, a[i]!];
  }
  return a;
}

/** Shelf filling: the same person never stands twice side by side when there are others. */
export function fill(names: string[], count: number): string[] {
  const out: string[] = [];
  while (out.length < count && names.length) {
    const round = shuffled(names);
    if (round.length > 1 && round[0] === out[out.length - 1]) round.push(round.shift()!);
    out.push(...round);
  }
  return out.slice(0, count);
}

export const TRAVEL = 58;

export interface Row {
  books: Volume[];
  /** Distance from the start of the row to the middle of every book. */
  centers: number[];
  start: number;
  target: number;
}

const layout = (books: Volume[]) => {
  let x = 0;
  return books.map((b) => {
    const c = x + b.width / 2;
    x += b.width + 3;
    return c;
  });
};

export function buildRow(names: string[], shelf: number, width: number): Row {
  const half = Math.ceil(width / 2 / (shelf * 0.165)) + 2;
  // Room on the left for the idle sway and the run-up before the spin.
  const start = half + Math.ceil(260 / (shelf * 0.165));
  const target = start + TRAVEL;
  const books = fill(names.length ? names : ["?"], target + half + 1).map((n) => volume(n, shelf));
  return { books, centers: layout(books), start, target };
}

/** Puts the winner's book at the target place, far off screen; nothing here decides who wins. */
export function placeWinner(row: Row, winner: string, shelf: number): Row {
  const books = [...row.books];
  const others = books.filter((b) => b.name !== winner);
  // The winner's own book must not also stand right next to the chosen one.
  if (others.length) for (let i = row.target - 3; i <= row.target + 3; i++) if (books[i]!.name === winner) books[i] = others[i % others.length]!;
  books[row.target] = volume(winner, shelf);
  return { ...row, books, centers: layout(books) };
}
