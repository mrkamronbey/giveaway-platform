import { Alert, App, Button, Skeleton } from "antd";
import { Sparkles, Trophy } from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useCan } from "@/entities/session";
import { api } from "@/shared/api/client";
import { errorText, queryClient, useGet } from "@/shared/api/query";
import type { Draw, EligibleSummary, MiniParticipant } from "@/shared/api/types";
import { fmtNum } from "@/shared/lib/format";
import { usePreferences } from "@/shared/lib/preferences";
import { unlockSound } from "@/shared/lib/sound";
import { enterFullscreen } from "@/shared/lib/telegram";
import { ErrorState, Panel } from "@/shared/ui";
import { Results } from "./Results";
import type { StageProps } from "./stage";

const load = () => import("./stage");
const Stage = lazy(() => load().then((m) => ({ default: m.Stage })));

export function DrawStage({ contestId }: { contestId: number }) {
  const can = useCan();
  const { message } = App.useApp();
  const { data: s, error, refetch } = useGet<EligibleSummary>(`/contests/${contestId}/eligible`);
  const stored = useGet<Draw>(s?.existing_draw_id ? `/draws/${s.existing_draw_id}` : null, undefined, {
    // The bot's messages leave a little later than the result appears.
    refetchInterval: (q) => (q.state.data?.winners.some((w) => w.notify_status === "PENDING") ? 5000 : false),
  });
  const [show, setShow] = useState<Pick<StageProps, "pool" | "stored" | "replay" | "from"> | null>(null);
  const [opening, setOpening] = useState(false);
  const leave = useRef<() => void>(() => undefined);

  const open = async (replay: boolean, draw?: Draw, from?: StageProps["from"]) => {
    // Full screen and sound are allowed only right after the click.
    leave.current = enterFullscreen();
    unlockSound();
    setOpening(true);
    try {
      const [pool] = await Promise.all([api.get<MiniParticipant[]>(`/contests/${contestId}/draw-pool`, { limit: 80 }), load()]);
      setShow({ pool, stored: draw, replay, from });
    } catch (e) {
      leave.current();
      void message.error(errorText(e), 5);
    } finally {
      setOpening(false);
    }
  };

  // The page was closed or reloaded during a show: go on from the same place.
  const draw = stored.data;
  useEffect(() => {
    const was = usePreferences.getState().show;
    if (!was || !draw || show || opening || was.contestId !== contestId || draw.contest_id !== contestId) return;
    const fits = was.phase === "ready" ? was.index <= draw.winners.length : was.index < draw.winners.length;
    if (!fits || Date.now() - was.at > 6 * 3600_000) usePreferences.getState().set({ show: null });
    else void open(was.replay, draw, { index: was.index, phase: was.phase });
    // Runs once per loaded result; opening the stage itself must not restart it.
  }, [draw?.id, contestId]);

  if (error && !s) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!s) return <Skeleton active paragraph={{ rows: 8 }} />;

  const close = () => {
    leave.current();
    setShow(null);
    void queryClient.invalidateQueries();
  };

  let body;
  if (s.existing_draw_id) {
    body = stored.error ? <ErrorState error={stored.error} onRetry={() => void stored.refetch()} /> : stored.data ? <Results draw={stored.data} limit={s.winners_limit} opening={opening} onReplay={() => void open(true, stored.data)} onContinue={() => void open(false, stored.data)} /> : <Skeleton active paragraph={{ rows: 5 }} />;
  } else if (s.can_draw && can("winners.draw")) {
    body = (
      <div className="flex flex-col items-center gap-4 py-6 text-center">
        <Button type="primary" size="large" className="h-14! px-10! text-base!" icon={<Sparkles size={20} />} loading={opening} onClick={() => void open(false)}>
          Sahnani ochish
        </Button>
        <p className="m-0 max-w-md text-xs text-muted">Butun ekranda ochiladi. G'oliblar bittadan aniqlanadi. Har biri serverda kriptografik xavfsiz tasodifiy usulda tanlanadi, animatsiya natijaga ta'sir qilmaydi.</p>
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
    <Panel title={s.existing_draw_id ? "G'oliblar" : "Tanlov"} subtitle={s.contest_title}>
      <div className="mb-5 grid grid-cols-2 gap-2 md:grid-cols-4">
        {[
          ["Ishtirokchilar", s.total_participants],
          ["Da'vogarlar", s.eligible_count],
          ["Min. taklif", s.min_referrals],
          ["G'oliblar", s.drawn_count < s.winners_limit && s.drawn_count > 0 ? `${s.drawn_count} / ${s.winners_limit}` : s.winners_limit],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl bg-subtle px-4 py-2.5">
            <p className="m-0 text-xs text-muted">{label}</p>
            <p className="m-0 text-xl font-bold text-heading tabular-nums">{typeof value === "number" ? fmtNum(value) : value}</p>
          </div>
        ))}
      </div>
      {!s.prize_contact && can("winners.draw") && (
        <Alert className="mb-4!" type="warning" showIcon title="G'oliblarga xabar yuborilmaydi" description="Sovg'a tugmasi kimning chatini ochishi noma'lum. Sozlamalarda «Sovg'a uchun kontakt» ni to'ldiring yoki Telegram'da username qo'yib, botga /start yuboring." />
      )}
      {body}
      {show && (
        <Suspense>
          <Stage summary={s} {...show} onClose={close} />
        </Suspense>
      )}
    </Panel>
  );
}
