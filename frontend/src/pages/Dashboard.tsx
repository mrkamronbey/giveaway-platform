import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, CheckCircle2, Percent, Share2, Trophy, UserCheck, Users, XCircle } from "lucide-react";
import { api, streamUrl } from "../api/client";
import type { DayPoint, Participant, Page, Summary } from "../api/types";
import { DonutChart, TrendChart } from "../components/Charts";
import { Avatar, Badge, Button, Card, EmptyState, Loading, PageHeader, StatCard } from "../components/ui";
import { useAsync, useContest } from "../context/app";
import { contestStatusLabel, contestStatusTone, displayName, fmtDate, fmtNum } from "../lib/format";

export function NeedContest() {
  return (
    <EmptyState
      title="Konkurs tanlanmagan"
      text="Avval konkurs yarating yoki yuqoridagi ro'yxatdan tanlang."
      action={
        <Link to="/contests">
          <Button>Konkurslar</Button>
        </Link>
      }
    />
  );
}

export default function Dashboard() {
  const { contest } = useContest();
  const [live, setLive] = useState<Summary | null>(null);
  const cid = contest?.id;

  const { data, loading } = useAsync(async () => {
    if (!cid) return null;
    const [summary, regs, refs, top] = await Promise.all([
      api.get<Summary>(`/contests/${cid}/analytics/summary`),
      api.get<DayPoint[]>(`/contests/${cid}/analytics/registrations`, { days: 14 }),
      api.get<DayPoint[]>(`/contests/${cid}/analytics/referrals`, { days: 14 }),
      api.get<Page<Participant>>(`/contests/${cid}/leaderboard`, { page_size: 6 }),
    ]);
    return { summary, regs, refs, top };
  }, [cid]);

  // Live updates via Server-Sent Events
  useEffect(() => {
    if (!cid || typeof EventSource === "undefined") return;
    setLive(null);
    const es = new EventSource(streamUrl(`/contests/${cid}/analytics/stream`));
    es.addEventListener("summary", (e) => {
      try {
        setLive(JSON.parse((e as MessageEvent).data));
      } catch {
        /* ignore */
      }
    });
    es.onerror = () => es.close();
    return () => es.close();
  }, [cid]);

  if (!contest) return <NeedContest />;
  if (loading || !data) return <Loading />;
  const s = live ?? data.summary;

  return (
    <>
      <PageHeader
        title={contest.title}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <Badge tone={contestStatusTone[contest.status]} dot>
              {contestStatusLabel[contest.status]}
            </Badge>
            <span>
              {fmtDate(contest.start_at, contest.timezone)} → {fmtDate(contest.end_at, contest.timezone)}
            </span>
            {live && (
              <span className="inline-flex items-center gap-1 text-emerald-600">
                <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> jonli
              </span>
            )}
          </span>
        }
        actions={
          <Link to="/winners">
            <Button icon={<Trophy className="h-4 w-4" />}>G'olib aniqlash</Button>
          </Link>
        }
      />

      {s.progress_percent !== null && (
        <div className="mb-6 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-soft dark:border-slate-800 dark:bg-slate-900/60">
          <div className="mb-2 flex justify-between text-xs font-medium text-slate-500">
            <span>Konkurs jarayoni</span>
            <span className="tabular-nums">{s.progress_percent}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-violet-500 transition-all" style={{ width: `${s.progress_percent}%` }} />
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Ishtirokchilar" value={fmtNum(s.total_participants)} hint={`${fmtNum(s.started_bot)} ta botni ishga tushirgan`} icon={<Users className="h-5 w-5" />} />
        <StatCard label="Haqiqiy ishtirokchilar" value={fmtNum(s.valid_participants)} hint="ro'yxatdan o'tgan va obuna" icon={<UserCheck className="h-5 w-5" />} tone="sky" />
        <StatCard label="Da'vogarlar" value={fmtNum(s.eligible_participants)} hint={`kamida ${s.min_referrals} ta taklif`} icon={<Trophy className="h-5 w-5" />} tone="green" />
        <StatCard label="Konversiya" value={`${s.conversion_rate}%`} hint="start → ro'yxatdan o'tish" icon={<Percent className="h-5 w-5" />} tone="violet" />
        <StatCard label="Jami referallar" value={fmtNum(s.total_referrals)} icon={<Share2 className="h-5 w-5" />} tone="sky" />
        <StatCard label="Faol referallar" value={fmtNum(s.active_referrals)} icon={<CheckCircle2 className="h-5 w-5" />} tone="green" />
        <StatCard label="Bekor referallar" value={fmtNum(s.invalid_referrals)} icon={<XCircle className="h-5 w-5" />} tone="red" />
        <StatCard label="Kutilayotgan" value={fmtNum(s.pending_referrals)} hint="ro'yxatdan o'tmagan" icon={<Activity className="h-5 w-5" />} tone="amber" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Kunlik ro'yxatdan o'tishlar (14 kun)" className="lg:col-span-2">
          <TrendChart data={data.regs} name="Ro'yxatdan o'tganlar" />
        </Card>
        <Card title="Referallar holati">
          <DonutChart
            data={[
              { name: "Haqiqiy", value: s.active_referrals, color: "#10b981" },
              { name: "Kutilmoqda", value: s.pending_referrals, color: "#a5b4fc" },
              { name: "Bekor", value: s.invalid_referrals, color: "#f59e0b" },
            ]}
          />
        </Card>
        <Card title="Kunlik haqiqiy referallar (14 kun)" className="lg:col-span-2">
          <TrendChart data={data.refs} name="Referallar" color="#10b981" />
        </Card>
        <Card title="Top taklif qiluvchilar" actions={<Link className="text-xs font-medium text-brand-600" to="/winners">Barchasi</Link>}>
          {data.top.items.length === 0 ? (
            <p className="text-sm text-slate-500">Hali ma'lumot yo'q</p>
          ) : (
            <ul className="space-y-3">
              {data.top.items.map((p, i) => (
                <li key={p.id} className="flex items-center gap-3">
                  <span className="w-5 text-center text-xs font-bold text-slate-400">{i + 1}</span>
                  <Avatar src={p.avatar_url} name={displayName(p)} size={32} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{displayName(p)}</p>
                    <p className="truncate text-xs text-slate-500">{p.username ? `@${p.username}` : p.telegram_id}</p>
                  </div>
                  <Badge tone={p.is_eligible ? "green" : "gray"}>{p.valid_referrals}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
