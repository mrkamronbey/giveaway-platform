import { useState } from "react";
import { ArrowRight, History, Search } from "lucide-react";
import { api } from "../api/client";
import type { MiniParticipant, Page, Referral, ReferralHistory, ReferralStatus } from "../api/types";
import { Avatar, Badge, Button, Card, EmptyState, Input, Loading, Modal, PageHeader, Pagination, Select, StatCard, Table, Td, Th, useDebounced } from "../components/ui";
import { useAsync, useContest } from "../context/app";
import { displayName, fmtDate, fmtNum, referralStatusLabel, referralStatusTone } from "../lib/format";
import { NeedContest } from "./Dashboard";

interface Stats {
  by_status: Record<ReferralStatus, number>;
  total: number;
  top_inviters: (MiniParticipant & { valid_referrals: number })[];
}

function HistoryModal({ id, tz, onClose }: { id: number; tz: string; onClose: () => void }) {
  const { data, loading } = useAsync(() => api.get<ReferralHistory[]>(`/referrals/${id}/history`), [id]);
  return (
    <Modal open onClose={onClose} title={`Referal #${id} tarixi`}>
      {loading || !data ? (
        <Loading />
      ) : (
        <ol className="relative space-y-4 border-l border-slate-200 pl-5 dark:border-slate-700">
          {data.map((h) => (
            <li key={h.id}>
              <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-brand-500 dark:border-slate-900" />
              <div className="flex flex-wrap items-center gap-2 text-sm">
                {h.old_status && <Badge tone={referralStatusTone[h.old_status as ReferralStatus]}>{referralStatusLabel[h.old_status as ReferralStatus]}</Badge>}
                {h.old_status && <ArrowRight className="h-3.5 w-3.5 text-slate-400" />}
                <Badge tone={referralStatusTone[h.new_status as ReferralStatus]}>{referralStatusLabel[h.new_status as ReferralStatus]}</Badge>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {fmtDate(h.created_at, tz)} · {h.reason ?? "—"}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Modal>
  );
}

function Person({ p }: { p: MiniParticipant }) {
  return (
    <div className="flex items-center gap-2">
      <Avatar src={p.avatar_url} name={displayName(p)} size={28} />
      <div className="min-w-0">
        <p className="max-w-[180px] truncate text-sm font-medium">{displayName(p)}</p>
        <p className="text-xs text-slate-500">{p.username ? `@${p.username}` : p.telegram_id}</p>
      </div>
    </div>
  );
}

export default function Referrals() {
  const { contest } = useContest();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [history, setHistory] = useState<number | null>(null);
  const dq = useDebounced(q);
  const cid = contest?.id;

  const stats = useAsync(() => (cid ? api.get<Stats>(`/contests/${cid}/referrals/stats`) : Promise.resolve(null)), [cid]);
  const list = useAsync(
    () => (cid ? api.get<Page<Referral>>(`/contests/${cid}/referrals`, { status, q: dq, page, page_size: 25 }) : Promise.resolve(null)),
    [cid, status, dq, page],
  );

  if (!contest) return <NeedContest />;
  const s = stats.data;

  return (
    <>
      <PageHeader title="Referallar" subtitle="Har bir referal holati o'zgarishi auditda saqlanadi" />
      {s && (
        <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard label="Haqiqiy" value={fmtNum(s.by_status.VALID)} tone="green" />
          <StatCard label="Kutilmoqda" value={fmtNum(s.by_status.PENDING)} tone="sky" />
          <StatCard label="Nofaol (chiqib ketgan)" value={fmtNum(s.by_status.INACTIVE)} tone="amber" />
          <StatCard label="Rad etilgan" value={fmtNum(s.by_status.REJECTED)} tone="red" />
        </div>
      )}
      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <Input className="pl-9" placeholder="Taklif qiluvchi yoki do'st: ID, @username, ism" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          </div>
          <Select className="w-48" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">Barcha holatlar</option>
            {(["VALID", "PENDING", "INACTIVE", "REJECTED"] as ReferralStatus[]).map((st) => (
              <option key={st} value={st}>
                {referralStatusLabel[st]}
              </option>
            ))}
          </Select>
        </div>
        {list.loading && !list.data ? (
          <Loading />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="Referal topilmadi" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Taklif qiluvchi</Th>
                  <Th />
                  <Th>Taklif qilingan do'st</Th>
                  <Th>Holat</Th>
                  <Th>Sana</Th>
                  <Th />
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <Td><Person p={r.inviter} /></Td>
                    <Td><ArrowRight className="h-4 w-4 text-slate-300" /></Td>
                    <Td><Person p={r.invited} /></Td>
                    <Td>
                      <Badge tone={referralStatusTone[r.status]} dot>{referralStatusLabel[r.status]}</Badge>
                      {r.status_reason && <p className="mt-0.5 text-[11px] text-slate-400">{r.status_reason}</p>}
                    </Td>
                    <Td className="text-xs text-slate-500">{fmtDate(r.created_at, contest.timezone)}</Td>
                    <Td>
                      <Button size="sm" variant="ghost" icon={<History className="h-4 w-4" />} onClick={() => setHistory(r.id)} aria-label="Tarix" />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={25} total={list.data.total} onChange={setPage} />
          </>
        )}
      </Card>
      {history && <HistoryModal id={history} tz={contest.timezone} onClose={() => setHistory(null)} />}
    </>
  );
}
