import { animate, motion, useMotionValue, useSpring, useTransform, useVelocity, type MotionValue } from "motion/react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { thud, tick } from "@/shared/lib/sound";
import { getTelegram } from "@/shared/lib/telegram";
import { cx } from "@/shared/ui";
import { buildRow, lettering, volume } from "./books";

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
  /** The chosen book has left the shelf. */
  taken: boolean;
  onDone: () => void;
}

export function Shelf({ names, winner, shelf, taken, onDone }: Props) {
  const [row] = useState(() => buildRow(names, winner, shelf, window.innerWidth));
  const x = useMotionValue(-row.centers[row.start]!);
  // The ribbon is dragged along by the books and swings back.
  const speed = useVelocity(x);
  const sway = useSpring(useTransform(speed, [-2600, 0, 2600], [-13, 0, 13], { clamp: true }), { stiffness: 130, damping: 9 });
  const [landed, setLanded] = useState(false);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });

  useEffect(() => {
    if (winner === null) {
      const drift = animate(x, x.get() - 900, { duration: 90, ease: "linear" });
      return () => drift.stop();
    }
    const end = -row.centers[row.target]!;
    const nudge = row.books[row.target]!.width * (Math.random() * 0.66 - 0.33);
    let at = row.start;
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
    x.set(-row.centers[row.start]!);
    let run = animate(x, end + nudge, { duration: 8.2, ease: [0.16, 0.66, 0.06, 1] });
    void run.then(() => {
      if (stopped) return;
      run = animate(x, end, { type: "spring", stiffness: 160, damping: 18 });
      setLanded(true);
      thud();
      getTelegram()?.HapticFeedback?.impactOccurred("heavy");
      timer = window.setTimeout(() => done.current(), 1050);
    });
    return () => {
      stopped = true;
      off();
      run.stop();
      window.clearTimeout(timer);
    };
  }, [x, row, winner]);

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
      {winner !== null && (
        <motion.div className="ds-ribbon" style={{ rotate: sway, height: `calc(50% + ${landed ? shelf / 2 - row.books[row.target]!.height + 4 : 6 - shelf / 2}px)` }} initial={{ y: "-100%" }} animate={{ y: taken ? "-110%" : 0 }} transition={{ type: "spring", stiffness: 120, damping: 14 }} />
      )}
    </div>
  );
}
