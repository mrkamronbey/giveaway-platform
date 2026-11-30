import { useAnimationFrame, type MotionValue } from "motion/react";
import { useRef, type RefObject } from "react";

const W = 420;
const CX = W / 2;
const N = 16;
const THREADS = 15;
const SILK = ["#f6d27a", "#e0a93c", "#ffe9b3", "#c88f2c", "#f0c25a"];
/** Medallion, cap and tassel below the end of the cord. */
export const CHARM = 106;

type P = { x: number; y: number; px: number; py: number };
const at = (x: number, y: number): P => ({ x, y, px: x, py: y });

interface Props {
  /** Speed of the shelf: books drag the bookmark along. */
  speed: MotionValue<number>;
  /** Where the tassel ends, from the middle of the screen. */
  tip: number;
  still: boolean;
}

/** A real bookmark: a twisted cord with a medallion and a silk tassel, simulated as a rope. */
export function Bookmark({ speed, tip, still }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const cord = useRef<SVGPathElement>(null) as RefObject<SVGPathElement>;
  const twist = useRef<SVGPathElement>(null) as RefObject<SVGPathElement>;
  const charm = useRef<SVGGElement>(null) as RefObject<SVGGElement>;
  const threads = useRef<(SVGPathElement | null)[]>([]);
  const sim = useRef({ rope: Array.from({ length: N }, (_, i) => at(CX, -40 - (N - i))), tips: Array.from({ length: THREADS }, () => at(CX, 0)), len: 0, vlen: 0, t: 0, placed: false });

  useAnimationFrame((_, delta) => {
    const box = svg.current;
    if (!box) return;
    const s = sim.current;
    const { rope, tips } = s;
    const want = Math.max(24, box.clientHeight / 2 + tip - CHARM);
    const steps = Math.max(1, Math.min(4, Math.round(delta / 8)));
    const dt = 1 / 120;
    const v = Math.max(-2800, Math.min(2800, speed.get()));
    if (!s.placed) {
      s.placed = true;
      if (still) s.len = want;
    }
    for (let k = 0; k < steps; k++) {
      s.t += dt;
      // The cord is let out softly and bounces a little.
      s.vlen += ((want - s.len) * 60 - s.vlen * 13) * dt;
      s.len = Math.max(0, s.len + s.vlen * dt);
      const gust = still ? 0 : Math.sin(s.t * 1.2) * 34 + (v / 2800) * Math.sin(s.t * 13) * 260;
      const wind = v * 0.4 + gust;
      const seg = s.len / (N - 1);
      rope[0]!.x = CX;
      rope[0]!.y = -6;
      for (let i = 1; i < N; i++) {
        const p = rope[i]!;
        const vx = (p.x - p.px) * 0.986;
        const vy = (p.y - p.py) * 0.986;
        p.px = p.x;
        p.py = p.y;
        p.x += vx + wind * (i / N) * dt * dt;
        p.y += vy + 2300 * dt * dt;
      }
      for (let c = 0; c < 22; c++) {
        for (let i = 1; i < N; i++) {
          const a = rope[i - 1]!;
          const b = rope[i]!;
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const d = Math.hypot(dx, dy) || 0.001;
          const shift = (d - seg) / d;
          const share = i === 1 ? 1 : 0.5;
          if (i > 1) {
            a.x += dx * shift * 0.5;
            a.y += dy * shift * 0.5;
          }
          b.x -= dx * shift * share;
          b.y -= dy * shift * share;
        }
      }
      const end = rope[N - 1]!;
      const prev = rope[N - 4]!;
      const angle = Math.atan2(end.x - prev.x, Math.max(1, end.y - prev.y));
      const sin = Math.sin(angle);
      const cos = Math.cos(angle);
      for (let i = 0; i < THREADS; i++) {
        const p = tips[i]!;
        const side = (i - (THREADS - 1) / 2) / ((THREADS - 1) / 2);
        const bx = end.x + sin * 52 + cos * side * 5;
        const by = end.y + cos * 52 - sin * side * 5;
        const length = 52 - Math.abs(side) * 5 + (i % 3);
        const vx = (p.x - p.px) * 0.94;
        const vy = (p.y - p.py) * 0.94;
        p.px = p.x;
        p.py = p.y;
        p.x += vx + (wind * 1.15 + side * 330 + (still ? 0 : Math.sin(s.t * 2.6 + i) * 40)) * dt * dt;
        p.y += vy + 1700 * dt * dt;
        const dx = p.x - bx;
        const dy = p.y - by;
        // Silk stays together: a thread never swings far from the line of the cord.
        const off = Math.atan2(dx, dy) - angle;
        const free = Math.atan2(Math.sin(off), Math.cos(off));
        const dir = angle + Math.max(-0.5, Math.min(0.5, free));
        p.x = bx + Math.sin(dir) * length;
        p.y = by + Math.cos(dir) * length;
      }
    }
    const end = rope[N - 1]!;
    const prev = rope[N - 4]!;
    const angle = Math.atan2(end.x - prev.x, Math.max(1, end.y - prev.y));
    const sin = Math.sin(angle);
    const cos = Math.cos(angle);
    let d = `M${rope[0]!.x.toFixed(1)} ${rope[0]!.y.toFixed(1)}`;
    for (let i = 1; i < N - 1; i++) {
      const a = rope[i]!;
      const b = rope[i + 1]!;
      d += `Q${a.x.toFixed(1)} ${a.y.toFixed(1)} ${((a.x + b.x) / 2).toFixed(1)} ${((a.y + b.y) / 2).toFixed(1)}`;
    }
    d += `L${end.x.toFixed(1)} ${end.y.toFixed(1)}`;
    cord.current.setAttribute("d", d);
    twist.current.setAttribute("d", d);
    charm.current.setAttribute("transform", `translate(${end.x.toFixed(1)} ${end.y.toFixed(1)}) rotate(${((-angle * 180) / Math.PI).toFixed(2)})`);
    tips.forEach((p, i) => {
      const side = (i - (THREADS - 1) / 2) / ((THREADS - 1) / 2);
      const bx = end.x + sin * 52 + cos * side * 5;
      const by = end.y + cos * 52 - sin * side * 5;
      threads.current[i]?.setAttribute("d", `M${bx.toFixed(1)} ${by.toFixed(1)}Q${(bx + sin * 24 + cos * side * 9).toFixed(1)} ${(by + cos * 24 - sin * side * 9).toFixed(1)} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`);
    });
  });

  return (
    <svg ref={svg} className="ds-bookmark" width={W}>
      <defs>
        <linearGradient id="ds-cord" x1="0" x2="1">
          <stop offset="0" stopColor="#b98228" />
          <stop offset=".45" stopColor="#ffe2a0" />
          <stop offset="1" stopColor="#c48d30" />
        </linearGradient>
        <radialGradient id="ds-gold" cx=".35" cy=".28" r=".9">
          <stop offset="0" stopColor="#fff3cf" />
          <stop offset=".4" stopColor="#f0c25a" />
          <stop offset="1" stopColor="#a06f1c" />
        </radialGradient>
        <radialGradient id="ds-enamel" cx=".4" cy=".3" r=".9">
          <stop offset="0" stopColor="#7d59e0" />
          <stop offset="1" stopColor="#35196b" />
        </radialGradient>
      </defs>
      <path ref={cord} fill="none" stroke="#d9a440" strokeWidth={4.5} strokeLinecap="round" />
      <path ref={twist} fill="none" stroke="#fff0c4" strokeWidth={4.5} strokeDasharray="2.5 5" opacity={0.6} />
      <g>
        {Array.from({ length: THREADS }, (_, i) => (
          <path key={i} ref={(n) => { threads.current[i] = n; }} fill="none" stroke={SILK[i % SILK.length]} strokeWidth={1.9} strokeLinecap="round" />
        ))}
      </g>
      <g ref={charm}>
        <circle cx={0} cy={2} r={4} fill="none" stroke="url(#ds-gold)" strokeWidth={2.4} />
        <circle cx={0} cy={23} r={18} fill="url(#ds-gold)" />
        <circle cx={0} cy={23} r={14.2} fill="url(#ds-enamel)" stroke="#8a5d14" strokeWidth={0.8} />
        <path d="M0 18.2C-2.6 16.2-6 15.8-9 16.6V28.4C-6 27.6-2.6 28-0 30C2.6 28 6 27.6 9 28.4V16.6C6 15.8 2.6 16.2 0 18.2Z" fill="#fbf0d2" />
        <path d="M0 18.4V29.6" stroke="#35196b" strokeWidth={1.2} />
        <path d="M-5 41H5L6.6 50Q0 54 -6.6 50Z" fill="url(#ds-gold)" />
        <path d="M-5.6 44.5H5.6M-6.2 47.8H6.2" stroke="#8a5d14" strokeWidth={0.9} />
      </g>
    </svg>
  );
}
