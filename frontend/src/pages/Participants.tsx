import { App, Button, DatePicker, Segmented, Select } from "antd";
import type { Dayjs } from "dayjs";
import { Download, FileSpreadsheet } from "lucide-react";
import { useState } from "react";
import { useCan } from "@/entities/session";
import { ParticipantDrawer, ParticipantStatus } from "@/features/participant-details";
import { SendMessage } from "@/features/send-message";
import { download } from "@/shared/api/client";
import { errorText, useGet } from "@/shared/api/query";
import type { Contest, Page, Participant } from "@/shared/api/types";
import { displayName, fmtDate } from "@/shared/lib/format";
import { useDebounced } from "@/shared/lib/hooks";
import { DataTable, PageActions, PageBody, Person, SearchInput, stop, Toolbar } from "@/shared/ui";
import { WithContest } from "./NeedContest";

const DEFAULTS = { registered: "true", eligible: "", subscribed: "", from: null as Dayjs | null, to: null as Dayjs | null };

function Content({ contest }: { contest: Contest }) {
  const can = useCan();
  const { message } = App.useApp();
  const [q, setQ] = useState("");
  const [f, setF] = useState(DEFAULTS);
  const [sort, setSort] = useState("registered_at");
  const [paging, setPaging] = useState({ page: 1, pageSize: 25 });
  const [opened, setOpened] = useState<number | null>(null);
  const dq = useDebounced(q);
  const day = (d: Dayjs | null) => d?.locale("en").format("YYYY-MM-DD");
  const filters = { q: dq.trim(), registered: f.registered, eligible: f.eligible, subscribed: f.subscribed, date_from: day(f.from), date_to: day(f.to) };
  const list = useGet<Page<Participant>>(`/contests/${contest.id}/participants`, { ...filters, sort, page: paging.page, page_size: paging.pageSize });

  const first = () => setPaging((p) => ({ ...p, page: 1 }));
  const set = (patch: Partial<typeof DEFAULTS>) => {
    setF((s) => ({ ...s, ...patch }));
    first();
  };
  const active = (Object.keys(DEFAULTS) as (keyof typeof DEFAULTS)[]).filter((k) => f[k] !== DEFAULTS[k]).length;
  const save = (format: "csv" | "xlsx") => void download(`/contests/${contest.id}/participants/export`, { ...filters, format }, `participants.${format}`).catch((e: unknown) => message.error(errorText(e)));
  const sub = (p: Participant) => (p.username ? `@${p.username}` : [p.first_name, p.last_name].filter(Boolean).join(" ") || "username yo'q");

  return (
    <PageBody fill>
      {can("export") && (
        <PageActions>
          <Button icon={<Download size={16} />} onClick={() => save("csv")}>CSV</Button>
          <Button icon={<FileSpreadsheet size={16} />} onClick={() => save("xlsx")}>Excel</Button>
        </PageActions>
      )}
      <Toolbar active={active} onClear={() => set(DEFAULTS)}>
        <Segmented value={f.registered} onChange={(v) => set({ registered: v })} options={[{ value: "true", label: "Ro'yxatdan o'tgan" }, { value: "false", label: "Tugatmagan" }, { value: "", label: "Hammasi" }]} />
        <SearchInput placeholder="ID, @username, ism yoki telefon" value={q} onChange={(v) => { setQ(v); first(); }} />
        <Select className="min-w-36 flex-1 md:flex-none" aria-label="Da'vogarlik" value={f.eligible} onChange={(v) => set({ eligible: v })} options={[{ value: "", label: "Shart: hammasi" }, { value: "true", label: "Da'vogarlar" }, { value: "false", label: "Da'vogar emas" }]} />
        <Select className="min-w-36 flex-1 md:flex-none" aria-label="Obuna" value={f.subscribed} onChange={(v) => set({ subscribed: v })} options={[{ value: "", label: "Obuna: hammasi" }, { value: "true", label: "Obuna bo'lgan" }, { value: "false", label: "Obuna emas" }]} />
        <DatePicker className="min-w-36 flex-1 md:flex-none" inputReadOnly placeholder="Sanadan" format="DD.MM.YYYY" value={f.from} onChange={(v) => set({ from: v })} />
        <DatePicker className="min-w-36 flex-1 md:flex-none" inputReadOnly placeholder="Sanagacha" format="DD.MM.YYYY" value={f.to} onChange={(v) => set({ to: v })} />
        <Select className="min-w-44 flex-1 md:flex-none" aria-label="Saralash" value={sort} onChange={(v) => { setSort(v); first(); }} options={[{ value: "registered_at", label: "Yangi ro'yxatdan o'tgan" }, { value: "valid_referrals", label: "Ko'p haqiqiy taklif" }, { value: "total_invited", label: "Ko'p jami taklif" }, { value: "full_name", label: "Ism bo'yicha" }]} />
      </Toolbar>
      <DataTable
        rows={list.data?.items}
        loading={list.isLoading}
        fetching={list.isPlaceholderData}
        error={list.error}
        onRetry={() => void list.refetch()}
        empty="Ishtirokchi topilmadi"
        minWidth={1080}
        onRow={(p) => setOpened(p.id)}
        paging={{ ...paging, total: list.data?.total ?? 0, onChange: (page, pageSize) => setPaging({ page: pageSize === paging.pageSize ? page : 1, pageSize }) }}
        columns={[
          { title: "Ishtirokchi", render: (_, p) => <div className="max-w-64"><Person name={displayName(p)} sub={sub(p)} src={p.avatar_url} /></div> },
          { title: "", width: 150, render: (_, p) => <span {...stop}><SendMessage id={p.id} username={p.username} name={displayName(p)} /></span> },
          { title: "Telegram ID", width: 125, render: (_, p) => <span className="tabular-nums">{p.telegram_id}</span> },
          { title: "Telefon", width: 140, render: (_, p) => <span className="whitespace-nowrap tabular-nums">{p.phone ?? "—"}</span> },
          { title: "Ro'yxatdan o'tgan", width: 150, render: (_, p) => <span className="text-xs text-muted">{fmtDate(p.registered_at, contest.timezone)}</span> },
          { title: "Jami", width: 70, align: "right", dataIndex: "total_invited" },
          { title: "Haqiqiy", width: 80, align: "right", render: (_, p) => <b className="text-green">{p.valid_referrals}</b> },
          { title: "Holat", width: 190, render: (_, p) => <ParticipantStatus p={p} /> },
        ]}
        card={(p) => (
          <>
            <div className="flex items-start justify-between gap-2">
              <Person name={displayName(p)} sub={sub(p)} src={p.avatar_url} size={44} />
              <span className="shrink-0 text-right">
                <b className="text-lg text-green tabular-nums">{p.valid_referrals}</b>
                <span className="block text-[11px] text-muted">taklif</span>
              </span>
            </div>
            <div className="mt-2.5 mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
              <ParticipantStatus p={p} />
              <span>ID: {p.telegram_id}</span>
              {p.phone && <span>{p.phone}</span>}
            </div>
            <SendMessage id={p.id} username={p.username} name={displayName(p)} block />
          </>
        )}
      />
      <ParticipantDrawer id={opened} tz={contest.timezone} onClose={() => setOpened(null)} />
    </PageBody>
  );
}

export default function Participants() {
  return <WithContest>{(c) => <Content key={c.id} contest={c} />}</WithContest>;
}
