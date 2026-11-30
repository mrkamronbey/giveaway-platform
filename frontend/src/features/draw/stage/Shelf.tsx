import { animate, motion, useMotionValue, useTransform, useVelocity, type MotionValue } from "motion/react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { thud, tick } from "@/shared/lib/sound";
import { getTelegram } from "@/shared/lib/telegram";
import { cx } from "@/shared/ui";
import { Bookmark } from "./Bookmark";
import { buildRow, lettering, placeWinner, volume } from "./books";

const TILE = 960;

/** Nameless rows above and below; they slide slower, which gives the wall its depth. */
function BackRow({ x, speed, shelf, className }: { x: MotionValue<number>; speed: number; shelf: number; className: string }) {
  const id = useId();
  const shift = useTransform(x, (v) => -((((-v * speed) % TILE) + TILE) % TILE));
  const books = useMemo(() => {
    const out = [];
    for (let at = 0, i = 0; at < TILE; i++) {
      const v = volume(`${id}${i}`, shelf);
      const width = Math.min(v.width, TILE - at);
      out.push({ ...v, at, width });
      at += width + 2;
    }
    return out;
  }, [id, shelf]);
  return (
    <div className={cx("ds-back", className)} style={{ height: shelf }}>
      <motion.svg height={shelf} style={{ x: shift, width: `calc(100% + ${TILE}px)` }}>
        <defs>
          <pattern id={id} width={TILE} height={shelf} patternUnits="userSpaceOnUse">
            {books.map((b) => (
              <g key={b.at}>
                <rect x={b.at} y={shelf - b.height} width={b.width} height={b.height} rx={3} fill={b.cloth} />
                <rect x={b.at} y={shelf - b.height * 0.86} width={b.width} height={3} fill="#f0c25a" opacity={0.45} />
                <rect x={b.at} y={shelf - b.height * 0.16} width={b.width} height={3} fill="#f0c25a" opacity={0.45} />
              </g>
            ))}
          </pattern>
        </defs>
        <rect width="100%" height={shelf} fill={`url(#${id})`} />
      </motion.svg>
      <div className="ds-board" />
    </div>
  );
}

interface Props {
  names: string[];
  /** null: the shelf waits. */
  winner: string | null;
  shelf: number;
  still: boolean;
  /** The chosen book has left the shelf. */
  taken: boolean;
  onDone: () => void;
}

export function Shelf({ names, winner, shelf, still, taken, onDone }: Props) {
  const [base] = useState(() => buildRow(names, shelf, window.innerWidth));
  const row = useMemo(() => (winner === null ? base : placeWinner(base, winner, shelf)), [base, winner, shelf]);
  const x = useMotionValue(-base.centers[base.start]!);
  const speed = useVelocity(x);
  const [landed, setLanded] = useState(false);
  const done = useRef(onDone);
  const gone = useRef(taken);
  const halt = useRef<() => void>(() => undefined);
  useEffect(() => {
    done.current = onDone;
  });

  useEffect(() => {
    if (winner === null) {
      if (still) return;
      const drift = animate(x, x.get() + 150, { duration: 14, ease: "easeInOut", repeat: Infinity, repeatType: "mirror" });
      return () => drift.stop();
    }
    if (gone.current) return; // the show was restored with the book already open
    const end = -row.centers[row.target]!;
    const nudge = row.books[row.target]!.width * (Math.random() * 0.66 - 0.33);
    let at = 0;
    while (row.centers[at + 1]! <= -x.get()) at++;
    let last = at;
    let ticked = 0;
    let timer = 0;
    let stopped = false;
    const off = x.on("change", (v) => {
      while (at < row.target && row.centers[at + 1]! - row.books[at + 1]!.width / 2 <= -v) at++;
      const now = performance.now();
      if (at !== last && now - ticked > 34) {
        ticked = now;
        tick();
        getTelegram()?.HapticFeedback?.selectionChanged();
      }
      last = at;
    });
    // A run-up backwards, then the flight.
    let run = animate(x, x.get() + 70, { duration: 0.5, ease: [0.3, 0, 0.4, 1] });
    void run
      .then(() => {
        if (stopped) return;
        run = animate(x, end + nudge, { duration: 8, ease: [0.3, 0.62, 0.06, 1] });
        return run;
      })
      .then(() => {
        if (stopped) return;
        run = animate(x, end, { type: "spring", stiffness: 160, damping: 18 });
        setLanded(true);
        thud();
        getTelegram()?.HapticFeedback?.impactOccurred("heavy");
        timer = window.setTimeout(() => done.current(), 1500);
      });
    return (halt.current = () => {
      stopped = true;
      off();
      run.stop();
      window.clearTimeout(timer);
    });
  }, [x, row, winner, still]);

  // Skipped: no more ticking behind the open book.
  useEffect(() => {
    gone.current = taken;
    if (taken) halt.current();
  }, [taken]);

  // The tassel hangs above the books, sinks for the spin and finally touches the chosen book.
  const top = shelf / 2 - row.books[row.target]!.height - 20;
  const tip = landed ? top + 10 : winner !== null ? -shelf / 2 + 2 : -shelf / 2 - 26;
  return (
    <div className="ds-wall" aria-hidden="true">
      <BackRow x={x} speed={0.35} shelf={shelf} className="ds-back-top" />
      <BackRow x={x} speed={0.35} shelf={shelf} className="ds-back-bottom" />
      <div className="ds-row" style={{ height: shelf }}>
        <motion.div className="ds-strip" style={{ x }}>
          {row.books.map((b, i) => {
            const chosen = i === row.target && winner !== null;
            return (
              <div
                key={i}
                className={cx("ds-spine", landed && (chosen ? "ds-chosen" : "ds-passed"), taken && chosen && "ds-taken")}
                data-bands={b.bands}
                style={{ width: b.width, height: b.height, background: b.cloth, fontSize: lettering(b) }}
              >
                <span>{b.name}</span>
              </div>
            );
          })}
        </motion.div>
        <div className="ds-board" />
      </div>
      <div className="ds-dark" />
      <Bookmark speed={speed} tip={tip} still={still} />
      {landed && !taken && (
        <div className="ds-touch" style={{ top: `calc(50% + ${top + 4}px)` }}>
          {Array.from({ length: 14 }, (_, i) => (
            <i key={i} style={{ rotate: `${i * (360 / 14)}deg`, animationDelay: `${0.25 + (i % 3) * 0.06}s` }} />
          ))}
        </div>
      )}
    </div>
  );
}
