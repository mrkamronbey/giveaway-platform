import { Button, Modal, Segmented, Skeleton, Timeline } from "antd";
import { ArrowRight, History } from "lucide-react";
import { useState } from "react";
import { useGet } from "@/shared/api/query";
import type { Contest, MiniParticipant, Page, Referral, ReferralHistory, ReferralStatus } from "@/shared/api/types";
import { displayName, fmtDate, fmtNum, referralStatusLabel, referralStatusTone } from "@/shared/lib/format";
import { useDebounced } from "@/shared/lib/hooks";
import { Badge, DataTable, ErrorState, PageBody, Person, SearchInput, Toolbar } from "@/shared/ui";
import { WithContest } from "./NeedContest";

const STATUSES: ReferralStatus[] = ["VALID", "PENDING", "INACTIVE", "REJECTED"];
const StatusBadge = ({ s }: { s: ReferralStatus }) => <Badge tone={referralStatusTone[s]} dot>{referralStatusLabel[s]}</Badge>;
const person = (p: MiniParticipant) => <Person name={displayName(p)} sub={p.username ? `@${p.username}` : `ID ${p.telegram_id}`} src={p.avatar_url} size={32} />;

function HistoryList({ id, tz }: { id: number; tz: string }) {
  const { data, error, refetch } = useGet<ReferralHistory[]>(`/referrals/${id}/history`);
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <Skeleton active />;
  return (
    <Timeline
      className="pt-3"
      items={data.map((h) => ({
        key: h.id,
        content: (
          <>
            <span className="inline-flex flex-wrap items-center gap-2">
              {h.old_status && <StatusBadge s={h.old_status as ReferralStatus} />}
              {h.old_status && <ArrowRight size={14} className="text-faint" />}
              <StatusBadge s={h.new_status as ReferralStatus} />
            </span>
            <span className="mt-1 block text-xs text-muted">{fmtDate(h.created_at, tz)} · {h.reason ?? "—"}</span>
          </>
        ),
      }))}
    />
  );
}

function Content({ contest }: { contest: Contest }) {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [paging, setPaging] = useState({ page: 1, pageSize: 25 });
  const [history, setHistory] = useState<number | null>(null);
  const dq = useDebounced(q);
  const stats = useGet<{ by_status: Record<ReferralStatus, number>; total: number }>(`/contests/${contest.id}/referrals/stats`);
  const list = useGet<Page<Referral>>(`/contests/${contest.id}/referrals`, { status, q: dq.trim(), page: paging.page, page_size: paging.pageSize });
  const first = () => setPaging((p) => ({ ...p, page: 1 }));
  const label = (text: string, n: number | undefined) => (n === undefined ? text : `${text} · ${fmtNum(n)}`);
  return (
    <PageBody fill>
      <Toolbar>
        <div className="max-w-full overflow-x-auto [scrollbar-width:none]">
          <Segmented
            value={status}
            onChange={(v) => { setStatus(v); first(); }}
            options={[{ value: "", label: label("Hammasi", stats.data?.total) }, ...STATUSES.map((s) => ({ value: s as string, label: label(referralStatusLabel[s], stats.data?.by_status[s]) }))]}
          />
        </div>
        <SearchInput placeholder="Taklif qiluvchi yoki do'sti" value={q} onChange={(v) => { setQ(v); first(); }} />
      </Toolbar>
      <DataTable
        rows={list.data?.items}
        loading={list.isLoading}
        fetching={list.isPlaceholderData}
        error={list.error}
        onRetry={() => void list.refetch()}
        empty="Referal topilmadi"
        paging={{ ...paging, total: list.data?.total ?? 0, onChange: (page, pageSize) => setPaging({ page: pageSize === paging.pageSize ? page : 1, pageSize }) }}
        columns={[
          { title: "Taklif qiluvchi", render: (_, r) => person(r.inviter) },
          { title: "", width: 40, render: () => <ArrowRight size={16} className="text-faint" /> },
          { title: "Taklif qilingan do'st", render: (_, r) => person(r.invited) },
          { title: "Holat", width: 190, render: (_, r) => <><StatusBadge s={r.status} />{r.status_reason && <span className="mt-0.5 block text-[11px] text-muted">{r.status_reason}</span>}</> },
          { title: "Sana", width: 150, render: (_, r) => <span className="text-xs text-muted">{fmtDate(r.created_at, contest.timezone)}</span> },
          { title: "", width: 60, render: (_, r) => <Button type="text" aria-label="Tarix" icon={<History size={16} />} onClick={() => setHistory(r.id)} /> },
        ]}
        card={(r) => (
          <>
            <p className="m-0 mb-1.5 text-[11px] text-muted">Taklif qiluvchi</p>
            {person(r.inviter)}
            <p className="m-0 mt-3 mb-1.5 text-[11px] text-muted">Do'sti</p>
            {person(r.invited)}
            <div className="mt-3 flex items-center justify-between gap-2">
              <span className="flex flex-wrap items-center gap-2 text-xs text-muted"><StatusBadge s={r.status} />{fmtDate(r.created_at, contest.timezone)}</span>
              <Button type="text" aria-label="Tarix" icon={<History size={16} />} onClick={() => setHistory(r.id)} />
            </div>
          </>
        )}
      />
      <Modal open={history !== null} onCancel={() => setHistory(null)} footer={null} centered destroyOnHidden title={`Referal #${history ?? ""} tarixi`}>
        {history !== null && <HistoryList id={history} tz={contest.timezone} />}
      </Modal>
    </PageBody>
  );
}

export default function Referrals() {
  return <WithContest>{(c) => <Content key={c.id} contest={c} />}</WithContest>;
}
