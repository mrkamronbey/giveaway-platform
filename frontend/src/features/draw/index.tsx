import { App, Button, InputNumber, Skeleton } from "antd";
import { create as createConfetti } from "canvas-confetti";
import { Crown, Sparkles, Trophy } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { useCan } from "@/entities/session";
import { api } from "@/shared/api/client";
import { queryClient, useAction, useGet } from "@/shared/api/query";
import type { Draw, EligibleSummary, MiniParticipant, Winner } from "@/shared/api/types";
import { displayName, fmtNum } from "@/shared/lib/format";
import { Avatar, ErrorState, Panel } from "@/shared/ui";
import { Results } from "./Results";
import { Roulette } from "./Roulette";

// The default instance starts a blob: worker, which the CSP forbids.
const confetti = createConfetti(undefined, { resize: true, useWorker: false, disableForReducedMotion: true });

function Reveal({ winner, total }: { winner: Winner; total: number }) {
  useEffect(() => {
    const colors = ["#7653fc", "#2fae60", "#e5a11a", "#e05252"];
    void confetti({ particleCount: 150, spread: 95, origin: { y: 0.55 }, colors, zIndex: 9999 });
  }, [winner.participant_id]);
  return (
    <motion.div initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", damping: 16, stiffness: 180 }} className="mx-auto max-w-md rounded-2xl border border-primary-line bg-primary-soft p-7 text-center">
      <p className="m-0 mb-4 inline-flex items-center gap-1.5 rounded-full bg-bg px-3 py-1 text-xs font-bold text-primary">
        <Crown size={14} /> {winner.position}-g'olib{total > 1 ? ` / ${total}` : ""}
      </p>
      <div className="mb-3">
        <Avatar src={winner.avatar_url} name={displayName(winner)} size={108} className="ring-4 ring-bg" />
      </div>
      <p className="m-0 text-[26px] leading-8 font-bold break-words text-heading">{displayName(winner)}</p>
      {winner.username && <p className="m-0 mt-1 text-base text-muted">@{winner.username}</p>}
      <p className="m-0 mt-3 text-muted">
        ID <b className="text-heading">{winner.telegram_id}</b> · <b className="text-green">{winner.valid_referrals}</b> ta haqiqiy taklif
      </p>
    </motion.div>
  );
}

type Show = { draw: Draw; pool: MiniParticipant[]; index: number; phase: "spin" | "reveal" };

export function DrawStage({ contestId }: { contestId: number }) {
  const can = useCan();
  const { modal } = App.useApp();
  const { data: s, error, refetch } = useGet<EligibleSummary>(`/contests/${contestId}/eligible`);
  // While the show runs, the stored result is not displayed even though the server already has it.
  const [show, setShow] = useState<Show | null>(null);
  const [wanted, setWanted] = useState<number | null>(null);
  const stored = useGet<Draw>(s?.existing_draw_id && !show ? `/draws/${s.existing_draw_id}` : null);
  const start = useAction(
    async (count: number) => {
      const pool = await api.get<MiniParticipant[]>(`/contests/${contestId}/draw-pool`, { limit: 80 }).catch(() => []);
      return { pool, draw: await api.post<Draw>(`/contests/${contestId}/draws`, { winners_count: count }) };
    },
    { refresh: false, onSuccess: ({ pool, draw }) => setShow({ pool, draw, index: 0, phase: "spin" }) },
  );

  if (error && !s) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!s) return <Skeleton active paragraph={{ rows: 8 }} />;
  const count = Math.min(wanted ?? s.winners_count, Math.max(s.eligible_count, 1));

  const finish = () => {
    setShow(null);
    void queryClient.invalidateQueries();
  };
  const ask = () =>
    void modal.confirm({
      title: `${count} ta g'olib aniqlansinmi?`,
      content: "Natija darhol saqlanadi va o'zgartirib bo'lmaydi.",
      okText: "Aniqlash",
      onOk: () => start.mutate(count),
    });

  let body;
  if (show) {
    const winner = show.draw.winners[show.index];
    const last = show.index + 1 >= show.draw.winners.length;
    body =
      show.phase === "spin" ? (
        <>
          <p className="m-0 mb-4 text-center font-semibold text-muted">{show.index + 1}-g'olib aniqlanmoqda…</p>
          <Roulette key={show.index} pool={show.pool} winner={winner} onDone={() => setShow({ ...show, phase: "reveal" })} />
        </>
      ) : (
        <div className="space-y-5 text-center">
          <Reveal winner={winner} total={show.draw.winners.length} />
          <Button type="primary" size="large" onClick={() => (last ? finish() : setShow({ ...show, index: show.index + 1, phase: "spin" }))}>
            {last ? "Yakuniy natijalar" : "Keyingi g'olib →"}
          </Button>
        </div>
      );
  } else if (s.existing_draw_id) {
    body = stored.error ? <ErrorState error={stored.error} onRetry={() => void stored.refetch()} /> : stored.data ? <Results draw={stored.data} /> : <Skeleton active paragraph={{ rows: 5 }} />;
  } else if (s.can_draw && can("winners.draw")) {
    body = (
      <div className="flex flex-col items-center gap-5 py-6 text-center">
        <label className="flex items-center gap-3">
          G'oliblar soni
          <InputNumber min={1} max={s.eligible_count} precision={0} value={count} onChange={(v) => setWanted(v)} disabled={start.isPending} />
        </label>
        <Button type="primary" size="large" className="h-14! px-10! text-base!" icon={<Sparkles size={20} />} loading={start.isPending} onClick={ask}>
          G'olibni aniqlash
        </Button>
        <p className="m-0 max-w-md text-xs text-muted">G'olib serverda kriptografik xavfsiz tasodifiy usulda tanlanadi va darhol saqlanadi. Animatsiya natijaga ta'sir qilmaydi.</p>
      </div>
    );
  } else {
    body = (
      <div className="flex flex-col items-center gap-3 py-8 text-center text-muted">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-subtle">
          <Trophy size={26} strokeWidth={1.5} />
        </span>
        {!can("winners.draw") ? "G'olib aniqlash uchun ruxsatingiz yo'q." : s.status !== "FINISHED" ? "G'olibni aniqlash uchun avval konkursni yakunlang." : "Shartni bajargan ishtirokchilar yo'q."}
      </div>
    );
  }

  return (
    <Panel title={s.existing_draw_id && !show ? "G'oliblar" : "Tanlov"} subtitle={s.contest_title}>
      <div className="mb-5 grid grid-cols-2 gap-2 md:grid-cols-4">
        {[
          ["Ishtirokchilar", s.total_participants],
          ["Da'vogarlar", s.eligible_count],
          ["Min. taklif", s.min_referrals],
          ["G'oliblar", show?.draw.winners_requested ?? stored.data?.winners_requested ?? count],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl bg-subtle px-4 py-2.5">
            <p className="m-0 text-xs text-muted">{label}</p>
            <p className="m-0 text-xl font-bold text-heading tabular-nums">{fmtNum(Number(value))}</p>
          </div>
        ))}
      </div>
      {body}
    </Panel>
  );
}
