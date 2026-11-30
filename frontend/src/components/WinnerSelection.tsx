/**
 * Animated winner selection.
 *
 * IMPORTANT: the winners are chosen and stored by the backend (POST /draws,
 * cryptographically secure, verifiable). This component only *animates* the
 * already-saved result — nothing in the animation influences who wins.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, useAnimationControls } from "framer-motion";
import confetti from "canvas-confetti";
import { BadgeCheck, CheckCircle2, Crown, Download, FileText, Fingerprint, Search, ShieldCheck, Sparkles, Trophy, Users } from "lucide-react";
import { api, download } from "../api/client";
import type { Draw, EligibleSummary, MiniParticipant, Page, Participant, Winner } from "../api/types";
import { useAsync, useAuth, useToast } from "../context/app";
import { displayName } from "../lib/format";
import MessageButton from "./MessageButton";
import { Avatar, Badge, Button, Card, EmptyState, Input, Loading, Modal, Pagination, Select, useDebounced } from "./ui";

const CARD_W = 132; // card width + gap (px)
const TARGET_INDEX = 54;

type Phase = "idle" | "drawing" | "spinning" | "revealed" | "done";

function fireConfetti() {
  const colors = ["#6366f1", "#a855f7", "#f59e0b", "#10b981", "#ec4899"];
  confetti({ particleCount: 140, spread: 90, origin: { y: 0.55 }, colors, zIndex: 9999 });
  setTimeout(() => confetti({ particleCount: 80, angle: 60, spread: 70, origin: { x: 0, y: 0.7 }, colors, zIndex: 9999 }), 200);
  setTimeout(() => confetti({ particleCount: 80, angle: 120, spread: 70, origin: { x: 1, y: 0.7 }, colors, zIndex: 9999 }), 350);
}

interface Slot {
  key: string;
  name: string;
  username: string | null;
  avatar: string | null;
  isWinner: boolean;
}

function buildStrip(pool: MiniParticipant[], winner: Winner): Slot[] {
  const source: MiniParticipant[] = pool.length ? pool : [{ id: winner.participant_id, telegram_id: winner.telegram_id, username: winner.username, full_name: winner.full_name, avatar_url: winner.avatar_url }];
  const slots: Slot[] = [];
  for (let i = 0; i < TARGET_INDEX + 6; i++) {
    if (i === TARGET_INDEX) {
      slots.push({ key: `w-${winner.participant_id}`, name: displayName(winner), username: winner.username, avatar: winner.avatar_url, isWinner: true });
      continue;
    }
    const p = source[Math.floor(Math.random() * source.length)];
    slots.push({ key: `s-${i}-${p.id}`, name: displayName(p), username: p.username, avatar: p.avatar_url, isWinner: false });
  }
  return slots;
}

function Roulette({ pool, winner, onDone }: { pool: MiniParticipant[]; winner: Winner; onDone: () => void }) {
  const controls = useAnimationControls();
  const box = useRef<HTMLDivElement>(null);
  const strip = useMemo(() => buildStrip(pool, winner), [pool, winner]);
  const [landed, setLanded] = useState(false);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    let cancelled = false;
    const width = box.current?.clientWidth ?? 600;
    const jitter = (Math.random() - 0.5) * (CARD_W * 0.5);
    const target = -(TARGET_INDEX * CARD_W - width / 2 + CARD_W / 2) + jitter * 0.2;
    controls.set({ x: 0 });
    void controls.start({ x: target, transition: { duration: 6, ease: [0.08, 0.82, 0.12, 1] } }).then(() => {
      if (cancelled) return;
      setLanded(true);
      setTimeout(() => !cancelled && doneRef.current(), 650);
    });
    return () => {
      cancelled = true;
    };
  }, [controls]);

  return (
    <div ref={box} className="relative overflow-hidden rounded-3xl border border-white/10 bg-slate-950/60 py-6 shadow-inner">
      <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-24 bg-gradient-to-r from-slate-950 to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-24 bg-gradient-to-l from-slate-950 to-transparent" />
      <div className="pointer-events-none absolute inset-y-2 left-1/2 z-20 w-[3px] -translate-x-1/2 rounded-full bg-gradient-to-b from-amber-300 via-amber-400 to-amber-300 shadow-[0_0_18px_rgba(251,191,36,.9)]" />
      <div className="pointer-events-none absolute left-1/2 top-0 z-20 -translate-x-1/2 border-x-8 border-t-[12px] border-x-transparent border-t-amber-400" />
      <motion.div animate={controls} className="flex gap-3 pl-3" style={{ willChange: "transform" }}>
        {strip.map((s) => (
          <div
            key={s.key}
            className={`flex h-36 w-[120px] shrink-0 flex-col items-center justify-center gap-2 rounded-2xl border p-2 text-center transition-all duration-500 ${
              landed && s.isWinner ? "scale-110 border-amber-300 bg-gradient-to-b from-amber-400/30 to-amber-500/10 shadow-[0_0_40px_rgba(251,191,36,.45)]" : "border-white/10 bg-white/5"
            }`}
          >
            <Avatar src={s.avatar} name={s.name} size={52} />
            <p className="line-clamp-2 text-xs font-semibold text-white">{s.name}</p>
            <p className="truncate text-[10px] text-white/50">{s.username ? `@${s.username}` : ""}</p>
          </div>
        ))}
      </motion.div>
    </div>
  );
}

function WinnerReveal({ winner, total }: { winner: Winner; total: number }) {
  useEffect(() => {
    fireConfetti();
  }, [winner.participant_id]);
  return (
    <motion.div
      key={winner.participant_id}
      initial={{ opacity: 0, scale: 0.6, rotateX: 40 }}
      animate={{ opacity: 1, scale: 1, rotateX: 0 }}
      transition={{ type: "spring", damping: 14, stiffness: 160 }}
      className="relative mx-auto max-w-md overflow-hidden rounded-3xl border border-amber-300/40 bg-gradient-to-b from-amber-400/20 via-violet-500/10 to-transparent p-8 text-center"
    >
      <motion.div className="absolute inset-0 -z-10 opacity-60" animate={{ rotate: 360 }} transition={{ duration: 18, repeat: Infinity, ease: "linear" }}>
        <div className="absolute left-1/2 top-1/2 h-[140%] w-[140%] -translate-x-1/2 -translate-y-1/2 bg-[conic-gradient(from_0deg,transparent,rgba(251,191,36,.18),transparent_30%)]" />
      </motion.div>
      <p className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-amber-400/20 px-3 py-1 text-xs font-bold uppercase tracking-widest text-amber-200">
        <Crown className="h-3.5 w-3.5" /> {winner.position}-g'olib {total > 1 ? `/ ${total}` : ""}
      </p>
      <div className="relative mx-auto mb-4 w-fit">
        <motion.div className="absolute -inset-2 rounded-full bg-gradient-to-tr from-amber-300 via-pink-400 to-violet-500 blur-md" animate={{ opacity: [0.5, 1, 0.5] }} transition={{ duration: 2, repeat: Infinity }} />
        <Avatar src={winner.avatar_url} name={displayName(winner)} size={112} className="relative ring-4 ring-white/80" />
      </div>
      <h2 className="text-3xl font-extrabold tracking-tight text-white">{displayName(winner)}</h2>
      {winner.username && <p className="mt-1 text-lg text-white/70">@{winner.username}</p>}
      <div className="mt-5 flex justify-center gap-3 text-sm">
        <span className="rounded-xl bg-white/10 px-3 py-2 text-white/80">
          ID <b className="tabular-nums text-white">{winner.telegram_id}</b>
        </span>
        <span className="rounded-xl bg-emerald-400/20 px-3 py-2 text-emerald-100">
          <b className="tabular-nums">{winner.valid_referrals}</b> ta haqiqiy taklif
        </span>
      </div>
    </motion.div>
  );
}

function Leaderboard({ contestId }: { contestId: number }) {
  const [q, setQ] = useState("");
  const [eligible, setEligible] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q);
  const { data, loading } = useAsync(() => api.get<Page<Participant>>(`/contests/${contestId}/leaderboard`, { q: dq, eligible, page, page_size: 20 }), [contestId, dq, eligible, page]);
  return (
    <Card title={<span className="flex items-center gap-2"><Users className="h-4 w-4" /> Ishtirokchilar{data ? ` (${data.total})` : ""}</span>}>
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
          <Input className="pl-9" placeholder="ID, @username yoki ism" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <Select className="w-44" value={eligible} onChange={(e) => { setEligible(e.target.value); setPage(1); }}>
          <option value="">Hammasi</option>
          <option value="true">Faqat da'vogarlar</option>
          <option value="false">Da'vogar emaslar</option>
        </Select>
      </div>
      {loading && !data ? (
        <Loading />
      ) : !data || data.items.length === 0 ? (
        <EmptyState title="Hech kim topilmadi" />
      ) : (
        <>
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.items.map((p, i) => {
              const rank = (page - 1) * 20 + i + 1;
              return (
                <li key={p.id} className="py-3">
                  <div className="flex items-center gap-3">
                  <span className={`w-7 text-center text-sm font-bold tabular-nums ${rank <= 3 ? "text-amber-500" : "text-slate-400"}`}>{rank}</span>
                  <Avatar src={p.avatar_url} name={displayName(p)} size={44} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{displayName(p)}</p>
                    <p className="truncate text-xs text-slate-500">{p.username ? `@${p.username}` : "username yo'q"}</p>
                    <p className="text-xs tabular-nums text-slate-500">ID: {p.telegram_id}</p>
                  </div>
                  <span className="text-sm font-bold tabular-nums text-emerald-600">{p.valid_referrals}</span>
                  {p.is_eligible ? <BadgeCheck className="h-5 w-5 text-emerald-500" /> : <span className="h-5 w-5" />}
                  <MessageButton id={p.id} username={p.username} name={displayName(p)} className="hidden sm:inline-flex" />
                  </div>
                  <MessageButton id={p.id} username={p.username} name={displayName(p)} className="mt-2 w-full sm:hidden" />
                </li>
              );
            })}
          </ul>
          <Pagination page={page} pageSize={20} total={data.total} onChange={setPage} />
        </>
      )}
    </Card>
  );
}

function FinalResults({ draw, onChange, compact }: { draw: Draw; onChange: (d: Draw) => void; compact?: boolean }) {
  const { can } = useAuth();
  const toast = useToast();
  const [verifyOpen, setVerifyOpen] = useState(false);
  const verification = useAsync(() => (verifyOpen ? api.get<{ valid: boolean; snapshot_hash_valid: boolean; selection_reproducible: boolean }>(`/draws/${draw.id}/verify`) : Promise.resolve(null)), [verifyOpen, draw.id]);
  const confirm = async () => {
    if (!window.confirm("Natijani yakuniy tasdiqlaysizmi?")) return;
    try {
      onChange(await api.post<Draw>(`/draws/${draw.id}/confirm`));
      toast.success("Natija tasdiqlandi");
    } catch (e) {
      toast.error(e);
    }
  };
  const exp = (format: "csv" | "pdf") => download(`/draws/${draw.id}/export`, { format }, `winners.${format}`).catch(toast.error);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Trophy className="h-5 w-5 text-amber-400" />
          <h3 className="text-lg font-bold text-white">G'oliblar</h3>
          {draw.status === "CONFIRMED" ? <Badge tone="green"><CheckCircle2 className="h-3 w-3" /> Tasdiqlangan</Badge> : <Badge tone="amber">Tasdiqlanmagan</Badge>}
        </div>
        <div className="flex flex-wrap gap-2">
          {can("winners.draw") && draw.status !== "CONFIRMED" && (
            <Button variant="success" size="sm" icon={<ShieldCheck className="h-4 w-4" />} onClick={confirm}>Tasdiqlash</Button>
          )}
          {can("export") && (
            <>
              <Button variant="secondary" size="sm" icon={<Download className="h-4 w-4" />} onClick={() => exp("csv")}>CSV</Button>
              <Button variant="secondary" size="sm" icon={<FileText className="h-4 w-4" />} onClick={() => exp("pdf")}>PDF</Button>
            </>
          )}
          <Button variant="secondary" size="sm" icon={<Fingerprint className="h-4 w-4" />} onClick={() => setVerifyOpen(true)}>Audit</Button>
        </div>
      </div>
      <div className={`grid gap-3 ${compact ? "" : "sm:grid-cols-2 lg:grid-cols-3"}`}>
        {draw.winners.map((w) => (
          <motion.div key={w.participant_id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: w.position * 0.06 }} className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-3">
            <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-black ${w.position === 1 ? "bg-amber-400 text-amber-950" : w.position === 2 ? "bg-slate-300 text-slate-900" : w.position === 3 ? "bg-orange-400 text-orange-950" : "bg-white/10 text-white"}`}>{w.position}</span>
            <Avatar src={w.avatar_url} name={displayName(w)} size={44} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-white">{displayName(w)}</p>
              <p className="truncate text-xs text-white/60">{w.username ? `@${w.username} · ` : ""}{w.telegram_id}</p>
              {w.phone && <p className="text-xs text-white/50">{w.phone}</p>}
            </div>
            <span className="text-sm font-bold text-emerald-300">{w.valid_referrals}</span>
          </motion.div>
        ))}
      </div>
      <p className="text-xs text-white/40">
        Draw #{draw.id} · {new Date(draw.drawn_at).toLocaleString("ru-RU")} · da'vogarlar: {draw.eligible_count} · boshlagan: {draw.initiated_by ?? "—"}
      </p>
      <Modal open={verifyOpen} onClose={() => setVerifyOpen(false)} title="Tasodifiy tanlov auditi">
        <div className="space-y-3 text-sm">
          <p>G'oliblar serverda kriptografik xavfsiz <code>secrets</code> urug'i va HMAC-SHA256 asosida tanlangan. Urug' va da'vogarlar ro'yxati saqlangan — natijani istalgan vaqtda qayta hisoblab tekshirish mumkin.</p>
          <dl className="space-y-2 break-all rounded-xl bg-slate-50 p-3 font-mono text-xs dark:bg-slate-800">
            <div><dt className="text-slate-500">Algoritm</dt><dd>{draw.algorithm}</dd></div>
            <div><dt className="text-slate-500">Snapshot SHA-256</dt><dd>{draw.snapshot_hash}</dd></div>
            <div><dt className="text-slate-500">Seed</dt><dd>{draw.seed ?? "—"}</dd></div>
          </dl>
          {verification.loading ? <Loading /> : verification.data && (
            <div className={`rounded-xl p-3 font-medium ${verification.data.valid ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300" : "bg-red-50 text-red-700"}`}>
              {verification.data.valid ? "✓ Natija qayta hisoblandi va to'liq mos keldi" : "✗ Natija mos kelmadi!"}
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}

export default function WinnerSelection({ contestId, compact = false }: { contestId: number; compact?: boolean }) {
  const { can } = useAuth();
  const toast = useToast();
  const summary = useAsync(() => api.get<EligibleSummary>(`/contests/${contestId}/eligible`), [contestId]);
  const [draw, setDraw] = useState<Draw | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [index, setIndex] = useState(0);
  const [pool, setPool] = useState<MiniParticipant[]>([]);
  const [count, setCount] = useState<number>(1);

  useEffect(() => {
    setDraw(null);
    setPhase("idle");
    setIndex(0);
  }, [contestId]);

  useEffect(() => {
    const s = summary.data;
    if (!s) return;
    setCount(Math.min(s.winners_count, Math.max(s.eligible_count, 1)));
    if (s.existing_draw_id) {
      api.get<Draw>(`/draws/${s.existing_draw_id}`).then((d) => {
        setDraw(d);
        setPhase("done");
      }).catch(toast.error);
    }
  }, [summary.data, toast.error]);

  const start = async () => {
    const s = summary.data;
    if (!s) return;
    if (!window.confirm(`${count} ta g'olib aniqlanadi. Natija darhol saqlanadi va o'zgartirib bo'lmaydi. Davom etamizmi?`)) return;
    setPhase("drawing");
    try {
      const visualPool = await api.get<MiniParticipant[]>(`/contests/${contestId}/draw-pool`, { limit: 80 }).catch(() => []);
      setPool(visualPool);
      const result = await api.post<Draw>(`/contests/${contestId}/draws`, { winners_count: count });
      setDraw(result);
      setIndex(0);
      setPhase("spinning");
    } catch (e) {
      toast.error(e);
      setPhase("idle");
      summary.reload();
    }
  };

  const next = () => {
    if (!draw) return;
    if (index + 1 < draw.winners.length) {
      setIndex(index + 1);
      setPhase("spinning");
    } else {
      setPhase("done");
      summary.reload();
    }
  };

  if (summary.loading && !summary.data) return <Loading />;
  const s = summary.data;
  if (!s) return <EmptyState title="Ma'lumot yuklanmadi" text={summary.error ?? undefined} />;
  const current = draw?.winners[index];

  return (
    <div className="space-y-6">
      <div className="relative overflow-hidden rounded-[28px] bg-slate-950 p-5 text-white shadow-2xl sm:p-8">
        <div className="pointer-events-none absolute -left-20 -top-24 h-72 w-72 rounded-full bg-brand-600/40 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -right-10 h-80 w-80 rounded-full bg-violet-600/30 blur-3xl" />
        <div className="relative">
          <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-300">G'olibni aniqlash</p>
              <h2 className="mt-1 text-2xl font-extrabold sm:text-3xl">{s.contest_title}</h2>
            </div>
            <div className={`grid grid-cols-2 gap-2 ${compact ? "" : "sm:grid-cols-4"}`}>
              {[
                ["Ishtirokchilar", s.total_participants],
                ["Da'vogarlar", s.eligible_count],
                ["Min. taklif", s.min_referrals],
                ["G'oliblar", draw?.winners_requested ?? count],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-2xl border border-white/10 bg-white/5 px-4 py-2.5 backdrop-blur">
                  <p className="text-[10px] uppercase tracking-wider text-white/50">{label}</p>
                  <p className="text-xl font-bold tabular-nums">{Number(value).toLocaleString("ru-RU")}</p>
                </div>
              ))}
            </div>
          </div>

          <AnimatePresence mode="wait">
            {phase === "idle" && (
              <motion.div key="idle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, scale: 0.95 }} className="flex flex-col items-center py-8 text-center">
                {s.can_draw && can("winners.draw") ? (
                  <>
                    <div className="mb-6 flex items-center gap-3 text-sm text-white/70">
                      G'oliblar soni:
                      <input
                        type="number"
                        min={1}
                        max={s.eligible_count}
                        value={count}
                        onChange={(e) => setCount(Math.max(1, Math.min(Number(e.target.value) || 1, s.eligible_count)))}
                        className="h-10 w-20 rounded-xl border border-white/20 bg-white/10 text-center text-lg font-bold text-white focus:outline-none focus:ring-2 focus:ring-amber-400"
                      />
                    </div>
                    <motion.button
                      onClick={start}
                      whileHover={{ scale: 1.04 }}
                      whileTap={{ scale: 0.97 }}
                      className="group relative rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-pink-500 px-10 py-5 text-lg font-black uppercase tracking-wider text-white shadow-[0_10px_40px_rgba(249,115,22,.45)] sm:px-14 sm:text-xl"
                    >
                      <motion.span className="absolute inset-0 rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-pink-500 blur-xl" animate={{ opacity: [0.4, 0.9, 0.4] }} transition={{ duration: 2.2, repeat: Infinity }} />
                      <span className="relative flex items-center gap-3">
                        <Sparkles className="h-6 w-6" /> G'OLIBNI ANIQLASH
                      </span>
                    </motion.button>
                    <p className="mt-5 max-w-md text-xs text-white/50">G'olib serverda kriptografik xavfsiz tasodifiy usulda tanlanadi va darhol saqlanadi. Animatsiya natijaga ta'sir qilmaydi.</p>
                  </>
                ) : (
                  <div className="max-w-md text-white/70">
                    <Trophy className="mx-auto mb-3 h-10 w-10 text-white/30" />
                    {!can("winners.draw")
                      ? "G'olib aniqlash uchun ruxsatingiz yo'q."
                      : s.eligible_count === 0
                        ? "Hozircha g'oliblikka da'vogar ishtirokchilar yo'q."
                        : "G'olibni aniqlash uchun avval konkursni yakunlang."}
                  </div>
                )}
              </motion.div>
            )}

            {phase === "drawing" && (
              <motion.div key="drawing" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col items-center py-16">
                <motion.div animate={{ rotate: 360 }} transition={{ duration: 1, repeat: Infinity, ease: "linear" }}>
                  <Sparkles className="h-12 w-12 text-amber-300" />
                </motion.div>
                <p className="mt-4 text-white/70">Tasodifiy tanlov amalga oshirilmoqda…</p>
              </motion.div>
            )}

            {phase === "spinning" && current && (
              <motion.div key={`spin-${index}`} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <p className="mb-4 text-center text-sm font-semibold uppercase tracking-widest text-white/60">
                  {index + 1}-g'olib aniqlanmoqda…
                </p>
                <Roulette pool={pool} winner={current} onDone={() => setPhase("revealed")} />
              </motion.div>
            )}

            {phase === "revealed" && current && draw && (
              <motion.div key={`rev-${index}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="space-y-6 py-2">
                <WinnerReveal winner={current} total={draw.winners.length} />
                <div className="flex justify-center">
                  <Button size="lg" onClick={next} className="rounded-full bg-white text-slate-900 hover:bg-white/90">
                    {index + 1 < draw.winners.length ? "Keyingi g'olib →" : "Yakuniy natijalar"}
                  </Button>
                </div>
              </motion.div>
            )}

            {phase === "done" && draw && (
              <motion.div key="done" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                <FinalResults draw={draw} onChange={setDraw} compact={compact} />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
      <Leaderboard contestId={contestId} />
    </div>
  );
}
