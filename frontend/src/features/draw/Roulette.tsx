import { motion, useAnimationControls } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { MiniParticipant, Winner } from "@/shared/api/types";
import { displayName } from "@/shared/lib/format";
import { Avatar, cx } from "@/shared/ui";

const CARD = 132; // card width + gap
const TARGET = 54;

/** Only animates the result already stored on the server; nothing here decides who wins. */
export function Roulette({ pool, winner, onDone }: { pool: MiniParticipant[]; winner: Winner; onDone: () => void }) {
  const controls = useAnimationControls();
  const box = useRef<HTMLDivElement>(null);
  const [landed, setLanded] = useState(false);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });
  const strip = useMemo(
    () =>
      Array.from({ length: TARGET + 6 }, (_, i) => {
        const p = i === TARGET || !pool.length ? winner : pool[Math.floor(Math.random() * pool.length)];
        return { key: i, name: displayName(p), username: p.username, avatar: p.avatar_url };
      }),
    [pool, winner],
  );

  useEffect(() => {
    let timer = 0;
    let cancelled = false;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = box.current?.clientWidth ?? 600;
    const x = -(TARGET * CARD - width / 2 + CARD / 2);
    controls.set({ x: 0 });
    void controls.start({ x, transition: { duration: reduced ? 0.01 : 6, ease: [0.08, 0.82, 0.12, 1] } }).then(() => {
      if (cancelled) return;
      setLanded(true);
      timer = window.setTimeout(() => done.current(), 650);
    });
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [controls]);

  return (
    <div ref={box} className="relative overflow-hidden rounded-2xl border border-border bg-subtle py-6">
      <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-16 bg-linear-to-r from-subtle to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-16 bg-linear-to-l from-subtle to-transparent" />
      <div className="pointer-events-none absolute inset-y-2 left-1/2 z-20 w-[3px] -translate-x-1/2 rounded-full bg-primary" />
      <motion.div animate={controls} className="flex gap-3 pl-[6px]" style={{ willChange: "transform" }}>
        {strip.map((s) => (
          <div
            key={s.key}
            className={cx(
              "flex h-36 w-[120px] shrink-0 flex-col items-center justify-center gap-2 rounded-2xl border bg-bg p-2 text-center transition-all duration-500",
              landed && s.key === TARGET ? "scale-110 border-primary shadow-lg" : "border-border",
            )}
          >
            <Avatar src={s.avatar} name={s.name} size={52} />
            <p className="m-0 line-clamp-2 text-xs font-bold text-heading">{s.name}</p>
            <p className="m-0 max-w-full truncate text-[10px] text-muted">{s.username ? `@${s.username}` : ""}</p>
          </div>
        ))}
      </motion.div>
    </div>
  );
}
