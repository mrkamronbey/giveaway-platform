import "@fontsource-variable/literata";
import { create as createConfetti } from "canvas-confetti";
import { Check, LoaderCircle, Minus, PartyPopper, Plus, Volume2, VolumeX, X } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useCongratulate } from "@/features/congratulate";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import type { Draw, EligibleSummary, MiniParticipant, Winner } from "@/shared/api/types";
import { displayName, fmtNum } from "@/shared/lib/format";
import { useMedia } from "@/shared/lib/hooks";
import { usePreferences } from "@/shared/lib/preferences";
import { fanfare, unlockSound } from "@/shared/lib/sound";
import { getTelegram } from "@/shared/lib/telegram";
import { Avatar, cx } from "@/shared/ui";
import { Book, OPEN_AT } from "./Book";
import { clothOf } from "./books";
import { Shelf } from "./Shelf";
import "./stage.css";

// The default instance starts a blob: worker, which the CSP forbids.
const confetti = createConfetti(undefined, { resize: true, useWorker: false, disableForReducedMotion: true });
const COLORS = ["#f0c25a", "#fbf4e4", "#c8324a", "#8b6dff", "#2a9d8f"];

function celebrate() {
  const base = { colors: COLORS, zIndex: 9999, ticks: 260 };
  void confetti({ ...base, particleCount: 110, spread: 100, startVelocity: 42, origin: { y: 0.5 }, scalar: 1.1 });
  void confetti({ ...base, particleCount: 60, angle: 60, spread: 60, startVelocity: 58, origin: { x: 0, y: 0.85 } });
  void confetti({ ...base, particleCount: 60, angle: 120, spread: 60, startVelocity: 58, origin: { x: 1, y: 0.85 } });
}

function GoldCongratulate({ draw, winner, small }: { draw: Draw; winner: Winner; small?: boolean }) {
  const { open, byBot, done, pending, unsure } = useCongratulate(draw.id, winner);
  const size = small ? 17 : 20;
  return (
    <span className="ds-congrats">
      <button type="button" className={cx("ds-btn", done ? "ds-done" : "ds-gold", small && "ds-small")} disabled={pending} onClick={open} aria-label={`${displayName(winner)}: tabriklash`}>
        {pending ? <LoaderCircle size={size} className="animate-spin" /> : done ? <Check size={size} /> : <PartyPopper size={size} />}
        {done ? "Yana tabriklash" : "Tabriklash"}
      </button>
      {unsure && <button type="button" className="ds-link" onClick={byBot}>Chat ochilmadimi? Bot orqali</button>}
    </span>
  );
}

function useScene() {
  const [size, set] = useState({ w: window.innerWidth, h: window.innerHeight });
  useEffect(() => {
    const update = () => set({ w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);
  const low = size.h < 520 && size.w > size.h; // a phone on its side: buttons go to the right (see the CSS)
  const spread = size.w >= 760 && !low;
  const height = Math.round(Math.max(200, Math.min(low ? size.h - 90 : size.h - 270, (spread ? size.w * 0.4 : size.w * 0.8) * 1.4, 600)));
  return { spread, height, width: Math.round(height / 1.4) };
}

type Phase = "ready" | "spin" | "reveal" | "final";

interface Props {
  summary: EligibleSummary;
  pool: MiniParticipant[];
  /** Replays a stored result; without it the stage makes the draw. */
  stored?: Draw;
  onClose: () => void;
}

/** Full screen show. The server picks and stores the winners; the show only tells who they are. */
export function Stage({ summary, pool, stored, onClose }: Props) {
  const still = useMedia("(prefers-reduced-motion: reduce)");
  const sound = usePreferences((s) => s.sound);
  const scene = useScene();
  const [shelf] = useState(() => Math.round(Math.max(170, Math.min(window.innerHeight * 0.4, 430))));
  const [draw, setDraw] = useState<Draw | null>(stored ?? null);
  const [phase, setPhase] = useState<Phase>(stored ? (still ? "reveal" : "spin") : "ready");
  const [index, setIndex] = useState(0);
  const [count, setCount] = useState(Math.max(1, Math.min(summary.winners_count, summary.eligible_count)));
  const root = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const app = document.getElementById("root");
    const tg = getTelegram();
    const back = () => close.current();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    app?.setAttribute("inert", "");
    root.current?.focus();
    window.addEventListener("keydown", onKey);
    if (tg?.isVersionAtLeast?.("6.1")) {
      tg.BackButton?.onClick(back);
      tg.BackButton?.show();
      tg.setHeaderColor?.("#170a2b");
    }
    return () => {
      app?.removeAttribute("inert");
      window.removeEventListener("keydown", onKey);
      confetti.reset();
      if (tg?.isVersionAtLeast?.("6.1")) {
        tg.BackButton?.offClick(back);
        tg.BackButton?.hide();
        tg.setHeaderColor?.(getComputedStyle(document.documentElement).getPropertyValue("--color-shell").trim());
      }
    };
  }, []);

  const start = useAction(() => api.post<Draw>(`/contests/${summary.contest_id}/draws`, { winners_count: count }), {
    refresh: false,
    onSuccess: (d) => {
      setDraw(d);
      setPhase(still ? "reveal" : "spin");
    },
  });

  // The cover opens: light, sound, paper.
  useEffect(() => {
    if (phase !== "reveal") return;
    const timer = window.setTimeout(() => {
      fanfare();
      celebrate();
      getTelegram()?.HapticFeedback?.notificationOccurred("success");
    }, still ? 0 : (OPEN_AT + 0.35) * 1000);
    return () => window.clearTimeout(timer);
  }, [phase, index, still]);

  const winners = draw?.winners ?? [];
  const winner = winners[index];
  const last = index + 1 >= winners.length;
  const shown = new Set(winners.slice(0, index).map((w) => w.participant_id));
  const names = pool.filter((p) => !shown.has(p.id)).map(displayName);
  const next = () => {
    setIndex(index + 1);
    setPhase(still ? "reveal" : "spin");
  };
  const step = (n: number) => setCount(Math.max(1, Math.min(summary.eligible_count, n || 1)));

  return createPortal(
    <div ref={root} role="dialog" aria-modal="true" aria-label="G'olib aniqlash" tabIndex={-1} className={`ds ds-${phase}`}>
      {phase !== "final" && (
        <Shelf key={draw ? `w${index}` : "idle"} names={names} winner={draw && winner ? displayName(winner) : null} shelf={shelf} taken={phase === "reveal"} onDone={() => setPhase("reveal")} />
      )}

      <header className="ds-top">
        <p className="ds-title">{summary.contest_title}</p>
        <button type="button" className="ds-icon" aria-label={sound ? "Ovozni o'chirish" : "Ovozni yoqish"} onClick={() => usePreferences.getState().set({ sound: !sound })}>
          {sound ? <Volume2 size={20} /> : <VolumeX size={20} />}
        </button>
        <button type="button" className="ds-icon" aria-label="Yopish" onClick={onClose}><X size={20} /></button>
      </header>

      {phase === "ready" && (
        <div className="ds-bottom">
          <p className="ds-lead">Javonda {fmtNum(summary.eligible_count)} ta da'vogarning kitobi turibdi</p>
          <div className="ds-count" role="group" aria-label="G'oliblar soni">
            <span>G'oliblar soni</span>
            <button type="button" className="ds-icon" aria-label="Kamaytirish" disabled={count <= 1} onClick={() => step(count - 1)}><Minus size={18} /></button>
            <input type="number" inputMode="numeric" aria-label="G'oliblar soni" min={1} max={summary.eligible_count} value={count} onFocus={(e) => e.target.select()} onChange={(e) => step(Math.trunc(Number(e.target.value)))} />
            <button type="button" className="ds-icon" aria-label="Ko'paytirish" disabled={count >= summary.eligible_count} onClick={() => step(count + 1)}><Plus size={18} /></button>
          </div>
          <button type="button" className="ds-btn ds-gold ds-big" disabled={start.isPending} onClick={() => { unlockSound(); start.mutate(undefined); }}>
            {start.isPending && <LoaderCircle size={20} className="animate-spin" />}
            {count > 1 ? `${count} ta g'olibni aniqlash` : "G'olibni aniqlash"}
          </button>
          <p className="ds-note">Natija darhol saqlanadi va o'zgartirib bo'lmaydi.</p>
        </div>
      )}

      {phase === "spin" && winner && (
        <div className="ds-bottom">
          <p className="ds-lead" aria-live="polite">{winners.length > 1 ? `${index + 1}-g'olib izlanmoqda` : "G'olib izlanmoqda"}</p>
          <button type="button" className="ds-link" onClick={() => setPhase("reveal")}>O'tkazib yuborish</button>
        </div>
      )}

      {phase === "reveal" && draw && winner && (
        <>
          <div className="ds-center">
            <div className="ds-glow" />
            <Book key={index} winner={winner} total={winners.length} title={summary.contest_title} shelf={shelf} still={still} {...scene} />
          </div>
          <motion.div key={`b${index}`} className="ds-bottom" initial={still ? false : { opacity: 0, y: 24, visibility: "hidden" }} animate={{ opacity: 1, y: 0, visibility: "visible" }} transition={{ delay: still ? 0 : OPEN_AT + 0.9, duration: 0.45 }}>
            <p className="sr-only" role="status">{`${winner.position}-g'olib: ${displayName(winner)}`}</p>
            <div className="ds-actions">
              <GoldCongratulate draw={draw} winner={winner} />
              {!last && <button type="button" className="ds-btn ds-ghost" onClick={next}>Keyingi g'olib</button>}
              {last && <button type="button" className="ds-btn ds-ghost" onClick={() => (winners.length > 1 ? setPhase("final") : onClose())}>{winners.length > 1 ? "Barcha g'oliblar" : "Yakunlash"}</button>}
            </div>
            {!last && <button type="button" className="ds-link" onClick={() => setPhase("final")}>Qolganini ham birdan ko'rsatish</button>}
          </motion.div>
        </>
      )}

      {phase === "final" && draw && (
        <div className="ds-list">
          <div className="ds-glow" />
          <h2>Tabriklaymiz, g'oliblar!</h2>
          <ul>
            {winners.map((w) => (
              <li key={w.participant_id} style={{ borderLeftColor: clothOf(displayName(w)) }}>
                <b className="ds-no">{w.position}</b>
                <Avatar src={w.avatar_url} name={displayName(w)} size={48} />
                <div className="ds-who">
                  <p>{displayName(w)}</p>
                  <span>{w.username ? `@${w.username}` : `ID ${w.telegram_id}`}</span>
                </div>
                <GoldCongratulate draw={draw} winner={w} small />
              </li>
            ))}
          </ul>
          <button type="button" className="ds-btn ds-ghost" onClick={onClose}>Panelga qaytish</button>
        </div>
      )}
    </div>,
    document.body,
  );
}
