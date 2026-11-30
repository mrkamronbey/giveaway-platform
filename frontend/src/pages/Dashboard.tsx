import { Button } from "antd";
import { Activity, CheckCircle2, Percent, Share2, Trophy, UserCheck, Users, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { stream } from "@/shared/api/client";
import { useGet } from "@/shared/api/query";
import type { Contest, DayPoint, Page, Participant, Summary } from "@/shared/api/types";
import { contestStatusLabel, contestStatusTone, displayName, fmtDate, fmtNum } from "@/shared/lib/format";
import { Badge, EmptyState, ErrorState, Loading, PageActions, PageBody, Panel, Person, Progress, StatCard } from "@/shared/ui";
import { COLORS, ShareChart, Sparkline, TrendChart } from "@/shared/ui/charts";
import { WithContest } from "./NeedContest";

function Content({ contest }: { contest: Contest }) {
  const base = `/contests/${contest.id}`;
  const [live, setLive] = useState<Summary | null>(null);
  const summary = useGet<Summary>(`${base}/analytics/summary`);
  const regs = useGet<DayPoint[]>(`${base}/analytics/registrations`, { days: 14 });
  const refs = useGet<DayPoint[]>(`${base}/analytics/referrals`, { days: 14 });
  const top = useGet<Page<Participant>>(`${base}/leaderboard`, { page_size: 6 });

  useEffect(
    () =>
      stream(`${base}/analytics/stream`, (event, data) => {
        if (event !== "summary") return;
        try {
          setLive(JSON.parse(data) as Summary);
        } catch {
          /* ignore a broken frame */
        }
      }),
    [base],
  );

  const s = live ?? summary.data;
  if (!s) return summary.error ? <ErrorState error={summary.error} onRetry={() => void summary.refetch()} /> : <Loading />;
  const icon = { size: 18, strokeWidth: 1.75 };
  return (
    <PageBody>
      <PageActions>
        <Link to="/winners">
          <Button type="primary" icon={<Trophy size={16} />}>G'olib aniqlash</Button>
        </Link>
      </PageActions>
      <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <Badge tone={contestStatusTone[contest.status]} dot>{contestStatusLabel[contest.status]}</Badge>
        <b className="text-heading">{contest.title}</b>
        <span className="text-muted">{fmtDate(contest.start_at, contest.timezone)} – {fmtDate(contest.end_at, contest.timezone)}</span>
        {live && (
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-green">
            <span className="size-2 animate-pulse rounded-full bg-current" /> jonli
          </span>
        )}
        {s.progress_percent !== null && (
          <span className="flex min-w-40 flex-1 items-center gap-3">
            <span className="flex-1"><Progress value={s.progress_percent} /></span>
            <span className="text-xs font-semibold text-muted tabular-nums">{s.progress_percent}%</span>
          </span>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Ishtirokchilar" value={fmtNum(s.total_participants)} hint={`${fmtNum(s.started_bot)} ta start`} icon={<Users {...icon} />} chart={regs.data && <Sparkline data={regs.data} color={COLORS.violet} />} />
        <StatCard label="Faol va obuna" value={fmtNum(s.valid_participants)} hint="haqiqiy ishtirokchi" icon={<UserCheck {...icon} />} tone="blue" />
        <StatCard label="Da'vogarlar" value={fmtNum(s.eligible_participants)} hint={`kamida ${s.min_referrals} taklif`} icon={<Trophy {...icon} />} tone="green" />
        <StatCard label="Konversiya" value={`${s.conversion_rate}%`} hint="start → ro'yxat" icon={<Percent {...icon} />} tone="amber" />
        <StatCard label="Jami referallar" value={fmtNum(s.total_referrals)} icon={<Share2 {...icon} />} chart={refs.data && <Sparkline data={refs.data} color={COLORS.green} />} />
        <StatCard label="Haqiqiy" value={fmtNum(s.active_referrals)} icon={<CheckCircle2 {...icon} />} tone="green" />
        <StatCard label="Bekor" value={fmtNum(s.invalid_referrals)} icon={<XCircle {...icon} />} tone="red" />
        <StatCard label="Kutilmoqda" value={fmtNum(s.pending_referrals)} icon={<Activity {...icon} />} tone="amber" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Ro'yxatdan o'tishlar" subtitle="Kunlar bo'yicha, oxirgi 14 kun">
          <TrendChart data={regs.data ?? []} name="Ro'yxatdan o'tganlar" />
        </Panel>
        <Panel title="Referallar holati" subtitle="Holat bo'yicha ulushi">
          <ShareChart
            label="jami"
            data={[
              { name: "Haqiqiy", value: s.active_referrals, color: COLORS.green },
              { name: "Kutilmoqda", value: s.pending_referrals, color: COLORS.violet },
              { name: "Bekor", value: s.invalid_referrals, color: COLORS.red },
            ]}
          />
        </Panel>
        <Panel className="lg:col-span-2" title="Haqiqiy referallar" subtitle="Kunlar bo'yicha, oxirgi 14 kun">
          <TrendChart data={refs.data ?? []} name="Referallar" color={COLORS.green} />
        </Panel>
        <Panel title="Top taklif qiluvchilar" extra={<Link to="/winners" className="font-semibold text-primary no-underline">Barchasi</Link>}>
          {top.data?.items.length === 0 && <EmptyState title="Hali ma'lumot yo'q" />}
          <ul className="m-0 list-none space-y-3 p-0">
            {top.data?.items.map((p, i) => (
              <li key={p.id} className="flex items-center justify-between gap-3">
                <span className="w-4 text-center text-xs font-bold text-faint">{i + 1}</span>
                <span className="min-w-0 flex-1"><Person name={displayName(p)} sub={p.username ? `@${p.username}` : p.telegram_id} src={p.avatar_url} size={32} /></span>
                <Badge tone={p.is_eligible ? "green" : "gray"}>{p.valid_referrals}</Badge>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </PageBody>
  );
}

export default function Dashboard() {
  return <WithContest>{(c) => <Content key={c.id} contest={c} />}</WithContest>;
}
