import { useState } from "react";
import { api } from "../api/client";
import type { DayPoint, Summary } from "../api/types";
import { BucketChart, DonutChart, TrendChart } from "../components/Charts";
import { Card, Loading, PageHeader, Select, StatCard } from "../components/ui";
import { useAsync, useContest } from "../context/app";
import { fmtNum } from "../lib/format";
import { NeedContest } from "./Dashboard";

export default function Statistics() {
  const { contest } = useContest();
  const [days, setDays] = useState(30);
  const cid = contest?.id;
  const { data, loading } = useAsync(async () => {
    if (!cid) return null;
    const [summary, regs, refs, buckets] = await Promise.all([
      api.get<Summary>(`/contests/${cid}/analytics/summary`),
      api.get<DayPoint[]>(`/contests/${cid}/analytics/registrations`, { days }),
      api.get<DayPoint[]>(`/contests/${cid}/analytics/referrals`, { days }),
      api.get<{ bucket: string; value: number; eligible_range: boolean }[]>(`/contests/${cid}/analytics/eligibility`),
    ]);
    return { summary, regs, refs, buckets };
  }, [cid, days]);

  if (!contest) return <NeedContest />;
  if (loading || !data) return <Loading />;
  const s = data.summary;
  const cumulative = data.regs.reduce<DayPoint[]>((acc, d) => [...acc, { date: d.date, value: (acc.length ? acc[acc.length - 1].value : 0) + d.value }], []);

  return (
    <>
      <PageHeader
        title="Statistika"
        subtitle={contest.title}
        actions={
          <Select className="w-40" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>7 kun</option>
            <option value={14}>14 kun</option>
            <option value={30}>30 kun</option>
            <option value={90}>90 kun</option>
          </Select>
        }
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Botni ishga tushirgan" value={fmtNum(s.started_bot)} />
        <StatCard label="Ro'yxatdan o'tgan" value={fmtNum(s.total_participants)} tone="sky" />
        <StatCard label="Da'vogarlar" value={fmtNum(s.eligible_participants)} tone="green" />
        <StatCard label="Ro'yxat konversiyasi" value={`${s.conversion_rate}%`} tone="violet" />
        <StatCard label="Referal konversiyasi" value={`${s.referral_conversion_rate}%`} hint="haqiqiy / jami" tone="amber" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Kunlik ro'yxatdan o'tishlar">
          <TrendChart data={data.regs} name="Ro'yxatdan o'tganlar" />
        </Card>
        <Card title="Kunlik referal o'sishi">
          <TrendChart data={data.refs} name="Haqiqiy referallar" color="#10b981" />
        </Card>
        <Card title="Jamg'arma: ro'yxatdan o'tganlar">
          <TrendChart data={cumulative} name="Jami" color="#8b5cf6" />
        </Card>
        <Card title="Haqiqiy takliflar bo'yicha taqsimot" actions={<span className="text-xs text-slate-500">yashil = da'vogarlik oralig'i</span>}>
          <BucketChart data={data.buckets} />
        </Card>
        <Card title="Ishtirokchilar voronkasi" className="lg:col-span-2">
          <DonutChart
            data={[
              { name: "Ro'yxatni tugatmagan", value: Math.max(s.started_bot - s.total_participants, 0), color: "#cbd5e1" },
              { name: "Ro'yxatdan o'tgan (da'vogar emas)", value: Math.max(s.total_participants - s.eligible_participants, 0), color: "#a5b4fc" },
              { name: "Da'vogarlar", value: s.eligible_participants, color: "#10b981" },
            ]}
          />
        </Card>
      </div>
    </>
  );
}
