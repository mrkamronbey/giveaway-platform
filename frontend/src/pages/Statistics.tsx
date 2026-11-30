import { Segmented } from "antd";
import { useState } from "react";
import { useGet } from "@/shared/api/query";
import type { Contest, DayPoint, Summary } from "@/shared/api/types";
import { fmtNum } from "@/shared/lib/format";
import { ErrorState, Loading, PageActions, PageBody, Panel, StatCard } from "@/shared/ui";
import { BucketChart, COLORS, ShareChart, TrendChart } from "@/shared/ui/charts";
import { WithContest } from "./NeedContest";

function Content({ contest }: { contest: Contest }) {
  const base = `/contests/${contest.id}/analytics`;
  const [days, setDays] = useState(30);
  const summary = useGet<Summary>(`${base}/summary`);
  const regs = useGet<DayPoint[]>(`${base}/registrations`, { days });
  const refs = useGet<DayPoint[]>(`${base}/referrals`, { days });
  const buckets = useGet<{ bucket: string; value: number; eligible_range: boolean }[]>(`${base}/eligibility`);
  const s = summary.data;
  if (!s) return summary.error ? <ErrorState error={summary.error} onRetry={() => void summary.refetch()} /> : <Loading />;
  let sum = 0;
  const cumulative = (regs.data ?? []).map((d) => ({ date: d.date, value: (sum += d.value) }));
  return (
    <PageBody>
      <PageActions>
        <Segmented value={days} onChange={setDays} options={[7, 14, 30, 90].map((d) => ({ value: d, label: `${d} kun` }))} />
      </PageActions>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard label="Botni ishga tushirgan" value={fmtNum(s.started_bot)} />
        <StatCard label="Ro'yxatdan o'tgan" value={fmtNum(s.total_participants)} />
        <StatCard label="Da'vogarlar" value={fmtNum(s.eligible_participants)} />
        <StatCard label="Ro'yxat konversiyasi" value={`${s.conversion_rate}%`} />
        <StatCard label="Referal konversiyasi" value={`${s.referral_conversion_rate}%`} />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Kunlik ro'yxatdan o'tishlar"><TrendChart data={regs.data ?? []} name="Ro'yxatdan o'tganlar" /></Panel>
        <Panel title="Kunlik haqiqiy referallar"><TrendChart data={refs.data ?? []} name="Referallar" color={COLORS.green} /></Panel>
        <Panel title="Jamg'arma" subtitle="Tanlangan davrda ro'yxatdan o'tganlar"><TrendChart data={cumulative} name="Jami" color={COLORS.amber} /></Panel>
        <Panel title="Takliflar taqsimoti" subtitle="Yashil ustunlar: shart bajarilgan oraliq"><BucketChart data={buckets.data ?? []} /></Panel>
        <Panel className="lg:col-span-2" title="Voronka" subtitle="Start bosganlar qaysi bosqichda">
          <ShareChart
            label="start"
            data={[
              { name: "Ro'yxatni tugatmagan", value: Math.max(s.started_bot - s.total_participants, 0), color: COLORS.gray },
              { name: "Ro'yxatdan o'tgan", value: Math.max(s.total_participants - s.eligible_participants, 0), color: COLORS.violet },
              { name: "Da'vogar", value: s.eligible_participants, color: COLORS.green },
            ]}
          />
        </Panel>
      </div>
    </PageBody>
  );
}

export default function Statistics() {
  return <WithContest>{(c) => <Content key={c.id} contest={c} />}</WithContest>;
}
