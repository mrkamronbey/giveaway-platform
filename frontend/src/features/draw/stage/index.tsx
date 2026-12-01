import "@fontsource-variable/literata";
import { create as createConfetti } from "canvas-confetti";
import { Check, LoaderCircle, PartyPopper, Volume2, VolumeX, X } from "lucide-react";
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
import { enterFullscreen, getTelegram } from "@/shared/lib/telegram";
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

function GoldCongratulate({ draw, winner, small, onOpen }: { draw: Draw; winner: Winner; small?: boolean; onOpen: () => void }) {
  const { open, byBot, done, pending, unsure } = useCongratulate(draw.id, winner);
  const size = small ? 17 : 20;
  return (
    <span className="ds-congrats">
      <button type="button" className={cx("ds-btn", done ? "ds-done" : "ds-gold", small && "ds-small")} disabled={pending} onClick={() => { onOpen(); open(); }} aria-label={`${displayName(winner)}: tabriklash`}>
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

type Phase = "ready" | "spin" | "reveal" | "list";

export interface StageProps {
  summary: EligibleSummary;
  pool: MiniParticipant[];
  /** The stored result so far; it grows by one winner per click. */
  stored?: Draw;
  /** Shows a finished result again, without drawing. */
  replay: boolean;
  from?: { index: number; phase: "ready" | "reveal" | "list" };
  onClose: () => void;
}

/** Full screen show. The server picks and stores one winner per click; the show tells who it is. */
export function Stage({ summary, pool, stored, replay, from, onClose }: StageProps) {
  const still = useMedia("(prefers-reduced-motion: reduce)");
  const sound = usePreferences((s) => s.sound);
  const scene = useScene();
  const [shelf] = useState(() => Math.round(Math.max(170, Math.min(window.innerHeight * 0.4, 430))));
  const [draw, setDraw] = useState<Draw | null>(stored ?? null);
  const [index, setIndex] = useState(from?.index ?? (replay ? 0 : (stored?.winners.length ?? 0)));
  const [phase, setPhase] = useState<Phase>(from?.phase ?? "ready");
  const [asking, setAsking] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const busy = useRef(false);
  const away = useRef(from !== undefined);

  const winners = draw?.winners ?? [];
  // Skipped contenders may leave fewer winners than the limit known when the stage opened.
  const total = replay ? winners.length : Math.min(summary.winners_limit, draw ? draw.eligible_count - draw.skipped.length : summary.winners_limit);
  const winner = phase === "ready" ? undefined : winners[index];
  const last = index + 1 >= total;
  // Winners already shown have left the shelf.
  const before = new Set(winners.slice(0, index).map((w) => w.participant_id));
  const names = pool.filter((p) => !before.has(p.id)).map(displayName);
  const found = winners.slice(0, phase === "reveal" || phase === "list" ? Math.max(index + 1, replay ? 0 : winners.length) : index);

  const close = () => {
    usePreferences.getState().set({ show: null });
    onClose();
  };

  useEffect(() => {
    const at = phase === "spin" ? "reveal" : phase;
    if (phase === "ready" && !draw) return; // nothing to come back to yet
    usePreferences.getState().set({ show: { contestId: summary.contest_id, replay, index, phase: at, at: Date.now() } });
  }, [phase, index, draw, replay, summary.contest_id]);

  useEffect(() => {
    const app = document.getElementById("root");
    const tg = getTelegram();
    // Only the ✕ closes the stage at once. "Back" and Esc may also come from Telegram itself
    // (opening a chat, leaving full screen), so they ask first.
    const ask = () => setAsking(true);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && ask();
    // Opening a chat drops full screen; the next touch of the stage brings it back.
    const onDown = () => {
      if (!away.current) return;
      away.current = false;
      if (!getTelegram()?.isFullscreen) enterFullscreen();
    };
    app?.setAttribute("inert", "");
    root.current?.focus();
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    if (tg?.isVersionAtLeast?.("6.1")) {
      tg.BackButton?.onClick(ask);
      tg.BackButton?.show();
      tg.setHeaderColor?.("#170a2b");
    }
    if (tg?.isVersionAtLeast?.("6.2")) tg.enableClosingConfirmation?.();
    return () => {
      app?.removeAttribute("inert");
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
      confetti.reset();
      if (tg?.isVersionAtLeast?.("6.1")) {
        tg.BackButton?.offClick(ask);
        tg.BackButton?.hide();
        tg.setHeaderColor?.(getComputedStyle(document.documentElement).getPropertyValue("--color-shell").trim());
      }
      if (tg?.isVersionAtLeast?.("6.2")) tg.disableClosingConfirmation?.();
    };
  }, []);

  const next = useAction((position: number) => api.post<Draw>(`/contests/${summary.contest_id}/draws/next`, { position }), {
    refresh: false,
    onSuccess: (d) => {
      setDraw(d);
      setPhase(still ? "reveal" : "spin");
    },
  });
  const start = () => {
    unlockSound();
    if (index < winners.length) setPhase(still ? "reveal" : "spin");
    else if (!busy.current) {
      busy.current = true; // a double click arrives before the button gets disabled
      next.mutate(index + 1, { onSettled: () => { busy.current = false; } });
    }
  };
  const forward = () => {
    confetti.reset();
    setIndex(index + 1);
    setPhase("ready");
  };
  const toList = () => {
    if (replay) setIndex(winners.length - 1);
    setPhase("list");
  };
  const left = () => {
    // The click itself is still going on: wait for it, then watch for the return.
    window.setTimeout(() => { away.current = true; }, 400);
  };

  // The cover opens: light, sound, paper. Not when an interrupted show is restored.
  const quiet = useRef(from?.phase === "reveal");
  useEffect(() => {
    if (phase !== "reveal") return;
    if (quiet.current) return;
    const timer = window.setTimeout(() => {
      fanfare();
      celebrate();
      getTelegram()?.HapticFeedback?.notificationOccurred("success");
    }, still ? 0 : (OPEN_AT + 0.35) * 1000);
    return () => window.clearTimeout(timer);
  }, [phase, index, still]);
  useEffect(() => {
    if (phase !== "reveal") quiet.current = false;
  }, [phase]);

  return createPortal(
    <div ref={root} role="dialog" aria-modal="true" aria-label="G'olib aniqlash" tabIndex={-1} className={`ds ds-${phase}`}>
      {phase !== "list" && (
        <Shelf key={index} names={names} winner={winner ? displayName(winner) : null} shelf={shelf} still={still} taken={phase === "reveal"} onDone={() => setPhase("reveal")} />
      )}

      <header className="ds-top">
        <p className="ds-title">{summary.contest_title}</p>
        <button type="button" className="ds-icon" aria-label={sound ? "Ovozni o'chirish" : "Ovozni yoqish"} onClick={() => usePreferences.getState().set({ sound: !sound })}>
          {sound ? <Volume2 size={20} /> : <VolumeX size={20} />}
        </button>
        <button type="button" className="ds-icon" aria-label="Yopish" onClick={close}><X size={20} /></button>
      </header>

      {phase === "ready" && (
        <div className="ds-bottom">
          {found.length > 0 ? (
            <button type="button" className="ds-found" onClick={() => { setIndex(index - 1); setPhase("list"); }}>
              <span>{found.slice(-4).map((w) => <Avatar key={w.participant_id} src={w.avatar_url} name={displayName(w)} size={34} />)}</span>
              {fmtNum(found.length)} ta g'olib aniqlandi
            </button>
          ) : (
            <p className="ds-lead">Javonda {fmtNum(summary.eligible_count)} ta da'vogarning kitobi turibdi</p>
          )}
          <button type="button" className="ds-btn ds-gold ds-big" disabled={next.isPending} onClick={start}>
            {next.isPending && <LoaderCircle size={20} className="animate-spin" />}
            {total > 1 ? `${index + 1}-g'olibni aniqlash` : "G'olibni aniqlash"}
          </button>
          <p className="ds-note">
            {total > 1 && `Jami ${fmtNum(total)} ta g'olib. `}
            {replay ? "Saqlangan natija qayta ko'rsatiladi." : "Har bosishda bitta g'olib aniqlanadi va saqlanadi."}
          </p>
        </div>
      )}

      {phase === "spin" && winner && (
        <div className="ds-bottom">
          <p className="ds-lead" aria-live="polite">{total > 1 ? `${index + 1}-g'olib izlanmoqda` : "G'olib izlanmoqda"}</p>
          <button type="button" className="ds-link" onClick={() => setPhase("reveal")}>O'tkazib yuborish</button>
        </div>
      )}

      {phase === "reveal" && draw && winner && (
        <>
          <div className="ds-center">
            <div className="ds-glow" />
            <Book key={index} winner={winner} total={total} title={summary.contest_title} shelf={shelf} still={still || quiet.current} {...scene} />
          </div>
          <motion.div key={`b${index}`} className="ds-bottom" initial={still ? false : { opacity: 0, y: 24, visibility: "hidden" }} animate={{ opacity: 1, y: 0, visibility: "visible" }} transition={{ delay: still || quiet.current ? 0 : OPEN_AT + 0.9, duration: 0.45 }}>
            <p className="sr-only" role="status">{`${winner.position}-g'olib: ${displayName(winner)}`}</p>
            <div className="ds-actions">
              <GoldCongratulate draw={draw} winner={winner} onOpen={left} />
              {!last && <button type="button" className="ds-btn ds-ghost" onClick={forward}>Keyingi g'olib</button>}
              {last && <button type="button" className="ds-btn ds-ghost" onClick={() => (total > 1 ? toList() : close())}>{total > 1 ? "Barcha g'oliblar" : "Yakunlash"}</button>}
            </div>
            {replay && !last && <button type="button" className="ds-link" onClick={toList}>Qolganini ham birdan ko'rsatish</button>}
          </motion.div>
        </>
      )}

      {phase === "list" && draw && (
        <div className="ds-names">
          <div className="ds-glow" />
          <h2>{last ? "Tabriklaymiz, g'oliblar!" : "Aniqlangan g'oliblar"}</h2>
          <ul>
            {found.map((w) => (
              <li key={w.participant_id} style={{ borderLeftColor: clothOf(displayName(w)) }}>
                <b className="ds-no">{w.position}</b>
                <Avatar src={w.avatar_url} name={displayName(w)} size={48} />
                <div className="ds-who">
                  <p>{displayName(w)}</p>
                  <span>{w.username ? `@${w.username}` : `ID ${w.telegram_id}`}</span>
                </div>
                <GoldCongratulate draw={draw} winner={w} small onOpen={left} />
              </li>
            ))}
          </ul>
          <div className="ds-actions">
            {!last && <button type="button" className="ds-btn ds-gold" onClick={forward}>{index + 2}-g'olibga o'tish</button>}
            <button type="button" className="ds-btn ds-ghost" onClick={close}>Panelga qaytish</button>
          </div>
        </div>
      )}

      {asking && (
        <div className="ds-ask" role="alertdialog" aria-label="Sahnadan chiqish">
          <p className="ds-lead">Sahnadan chiqilsinmi?</p>
          <p className="ds-note">Aniqlangan g'oliblar saqlangan, keyin davom ettirish mumkin.</p>
          <div className="ds-actions">
            <button type="button" className="ds-btn ds-gold" autoFocus onClick={() => setAsking(false)}>Sahnada qolish</button>
            <button type="button" className="ds-btn ds-ghost" onClick={close}>Chiqish</button>
          </div>
        </div>
      )}
    </div>,
    document.body,
  );
}
