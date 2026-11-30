import { useState } from "react";
import { Ban, Copy, Download, FileSpreadsheet, Search, ShieldCheck } from "lucide-react";
import { api, download } from "../api/client";
import type { MiniParticipant, Page, Participant, ReferralStatus } from "../api/types";
import MessageButton from "../components/MessageButton";
import { Avatar, Badge, Button, Card, EmptyState, ErrorBox, Input, Loading, Modal, PageHeader, Pagination, Select, Table, Td, Th, useDebounced } from "../components/ui";
import { useAsync, useAuth, useContest, useToast } from "../context/app";
import { displayName, fmtDate, participantStatusLabel, referralStatusLabel, referralStatusTone } from "../lib/format";
import { NeedContest } from "./Dashboard";

interface Detail {
  participant: Participant;
  invited_by: (MiniParticipant & { referral_status: ReferralStatus }) | null;
  invited: (MiniParticipant & { referral_id: number; status: ReferralStatus; created_at: string })[];
}

function ParticipantDetail({ id, tz, onClose, onChanged }: { id: number; tz: string; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const { data, loading, reload } = useAsync(() => api.get<Detail>(`/participants/${id}`), [id]);
  const [busy, setBusy] = useState(false);

  const toggleBlock = async () => {
    if (!data) return;
    const blocked = !data.participant.is_blocked;
    const reason = blocked ? window.prompt("Bloklash sababi:", "Qoidabuzarlik") : null;
    if (blocked && reason === null) return;
    setBusy(true);
    try {
      await api.post(`/participants/${id}/block`, { blocked, reason });
      toast.success(blocked ? "Bloklandi" : "Blokdan chiqarildi");
      reload();
      onChanged();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(false);
    }
  };

  const p = data?.participant;
  return (
    <Modal open onClose={onClose} title="Ishtirokchi" size="lg">
      {loading || !p ? (
        <Loading />
      ) : (
        <div className="space-y-5">
          <div className="flex items-center gap-4">
            <Avatar src={p.avatar_url} name={displayName(p)} size={64} />
            <div className="min-w-0 flex-1">
              <p className="text-lg font-semibold">{displayName(p)}</p>
              <p className="text-sm text-slate-500">
                {p.username ? `@${p.username} · ` : ""}ID {p.telegram_id}
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                <Badge tone={participantStatusLabel[p.status]?.[1] ?? "gray"}>{participantStatusLabel[p.status]?.[0] ?? p.status}</Badge>
                {p.is_eligible && <Badge tone="green">Da'vogar</Badge>}
              </div>
            </div>
            <MessageButton id={p.id} username={p.username} name={displayName(p)} />
            {can("participants.write") && (
              <Button variant={p.is_blocked ? "secondary" : "danger"} size="sm" loading={busy} onClick={toggleBlock} icon={p.is_blocked ? <ShieldCheck className="h-4 w-4" /> : <Ban className="h-4 w-4" />}>
                {p.is_blocked ? "Blokdan chiqarish" : "Bloklash"}
              </Button>
            )}
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            {[
              ["Telegram ismi", [p.first_name, p.last_name].filter(Boolean).join(" ") || "—"],
              ["Telefon", p.phone ?? "—"],
              ["Ro'yxatdan o'tgan", fmtDate(p.registered_at, tz)],
              ["Jami taklif", p.total_invited],
              ["Haqiqiy", p.valid_referrals],
              ["Bekor", p.invalid_referrals],
              ["Obuna", p.is_subscribed ? "Ha" : "Yo'q"],
              ["Oxirgi tekshiruv", fmtDate(p.subscription_checked_at, tz)],
              ["Blok sababi", p.blocked_reason ?? "—"],
            ].map(([k, v]) => (
              <div key={String(k)} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/50">
                <dt className="text-xs text-slate-500">{k}</dt>
                <dd className="mt-0.5 font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 text-sm dark:border-slate-700">
            <code className="flex-1 truncate">{p.referral_link}</code>
            <Button size="sm" variant="ghost" icon={<Copy className="h-4 w-4" />} onClick={() => navigator.clipboard.writeText(p.referral_link).then(() => toast.success("Nusxalandi"))} />
          </div>
          {data.invited_by && (
            <p className="text-sm">
              Taklif qilgan: <b>{displayName(data.invited_by)}</b> <Badge tone={referralStatusTone[data.invited_by.referral_status]}>{referralStatusLabel[data.invited_by.referral_status]}</Badge>
            </p>
          )}
          <div>
            <p className="mb-2 text-sm font-semibold">Taklif qilgan do'stlari ({data.invited.length})</p>
            {data.invited.length === 0 ? (
              <p className="text-sm text-slate-500">Hali yo'q</p>
            ) : (
              <ul className="max-h-64 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-100 dark:divide-slate-800 dark:border-slate-800">
                {data.invited.map((i) => (
                  <li key={i.referral_id} className="flex items-center gap-3 px-3 py-2">
                    <Avatar src={i.avatar_url} name={displayName(i)} size={28} />
                    <span className="flex-1 truncate text-sm">{displayName(i)}</span>
                    <span className="text-xs text-slate-500">{fmtDate(i.created_at, tz)}</span>
                    <Badge tone={referralStatusTone[i.status]}>{referralStatusLabel[i.status]}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}

export default function Participants() {
  const { contest } = useContest();
  const { can } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [eligible, setEligible] = useState("");
  const [registered, setRegistered] = useState("true");
  const [subscribed, setSubscribed] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState("registered_at");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<number | null>(null);
  const dq = useDebounced(q);
  const cid = contest?.id;

  const filters = { q: dq, eligible, registered, subscribed, date_from: dateFrom, date_to: dateTo };
  const { data, loading, error, reload } = useAsync(
    () => (cid ? api.get<Page<Participant>>(`/contests/${cid}/participants`, { ...filters, sort, page, page_size: 25 }) : Promise.resolve(null)),
    [cid, dq, eligible, registered, subscribed, dateFrom, dateTo, sort, page],
  );

  if (!contest) return <NeedContest />;

  const exportAs = async (format: "csv" | "xlsx") => {
    try {
      await download(`/contests/${contest.id}/participants/export`, { ...filters, format }, `participants.${format}`);
    } catch (e) {
      toast.error(e);
    }
  };
  const resetPage = <T,>(fn: (v: T) => void) => (v: T) => {
    fn(v);
    setPage(1);
  };

  return (
    <>
      <PageHeader
        title="Ishtirokchilar"
        subtitle={contest.title}
        actions={
          can("export") && (
            <>
              <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={() => exportAs("csv")}>
                CSV
              </Button>
              <Button variant="secondary" icon={<FileSpreadsheet className="h-4 w-4" />} onClick={() => exportAs("xlsx")}>
                Excel
              </Button>
            </>
          )
        }
      />
      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <Input className="pl-9" placeholder="ID, @username, ism yoki telefon" value={q} onChange={(e) => resetPage(setQ)(e.target.value)} />
          </div>
          <Select value={eligible} onChange={(e) => resetPage(setEligible)(e.target.value)}>
            <option value="">Barcha holatlar</option>
            <option value="true">Da'vogarlar</option>
            <option value="false">Da'vogar emas</option>
          </Select>
          <Select value={registered} onChange={(e) => resetPage(setRegistered)(e.target.value)}>
            <option value="">Hammasi</option>
            <option value="true">Ro'yxatdan o'tgan</option>
            <option value="false">Tugatmagan</option>
          </Select>
          <Select value={subscribed} onChange={(e) => resetPage(setSubscribed)(e.target.value)}>
            <option value="">Obuna: hammasi</option>
            <option value="true">Obuna bo'lgan</option>
            <option value="false">Obuna emas</option>
          </Select>
          <Input type="date" value={dateFrom} onChange={(e) => resetPage(setDateFrom)(e.target.value)} title="Sanadan" />
          <Input type="date" value={dateTo} onChange={(e) => resetPage(setDateTo)(e.target.value)} title="Sanagacha" />
        </div>
        <div className="mb-3 flex items-center gap-2 text-sm text-slate-500">
          Saralash:
          <Select className="h-8 w-auto text-xs" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="registered_at">Ro'yxatdan o'tish sanasi</option>
            <option value="valid_referrals">Haqiqiy takliflar</option>
            <option value="total_invited">Jami takliflar</option>
            <option value="full_name">Ism</option>
          </Select>
        </div>
        <ErrorBox error={error} />
        {loading && !data ? (
          <Loading />
        ) : !data || data.items.length === 0 ? (
          <EmptyState title="Ishtirokchi topilmadi" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Ishtirokchi</Th>
                  <Th>{""}</Th>
                  <Th>Telegram ID</Th>
                  <Th>Telefon</Th>
                  <Th>Ro'yxatdan o'tgan</Th>
                  <Th className="text-center">Jami</Th>
                  <Th className="text-center">Haqiqiy</Th>
                  <Th className="text-center">Bekor</Th>
                  <Th>Holat</Th>
                </tr>
              </thead>
              <tbody className={loading ? "opacity-50" : ""}>
                {data.items.map((p) => (
                  <tr key={p.id} onClick={() => setSelected(p.id)} className="cursor-pointer hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <Td>
                      <div className="flex items-center gap-3">
                        <Avatar src={p.avatar_url} name={displayName(p)} />
                        <div className="min-w-0">
                          <p className="max-w-[220px] truncate font-medium">{displayName(p)}</p>
                          <p className="text-xs text-slate-500">
                            {p.username ? `@${p.username}` : [p.first_name, p.last_name].filter(Boolean).join(" ")}
                          </p>
                        </div>
                      </div>
                    </Td>
                    <Td><MessageButton id={p.id} username={p.username} name={displayName(p)} className="whitespace-nowrap" /></Td>
                    <Td className="tabular-nums text-slate-500">{p.telegram_id}</Td>
                    <Td className="tabular-nums">{p.phone ?? "—"}</Td>
                    <Td className="text-xs text-slate-500">{fmtDate(p.registered_at, contest.timezone)}</Td>
                    <Td className="text-center tabular-nums">{p.total_invited}</Td>
                    <Td className="text-center font-semibold tabular-nums text-emerald-600">{p.valid_referrals}</Td>
                    <Td className="text-center tabular-nums text-amber-600">{p.invalid_referrals}</Td>
                    <Td>
                      <div className="flex gap-1">
                        <Badge tone={participantStatusLabel[p.status]?.[1] ?? "gray"}>{participantStatusLabel[p.status]?.[0] ?? p.status}</Badge>
                        {p.is_eligible && <Badge tone="green">✓ Da'vogar</Badge>}
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={25} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>
      {selected && <ParticipantDetail id={selected} tz={contest.timezone} onClose={() => setSelected(null)} onChanged={reload} />}
    </>
  );
}
