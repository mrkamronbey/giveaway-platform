import { App, Button, Dropdown, Tooltip, type MenuProps } from "antd";
import { Archive, CalendarClock, Gift, MoreHorizontal, Pause, Pencil, Play, Plus, Square, XCircle, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { useContests } from "@/entities/contest";
import { useCan } from "@/entities/session";
import { ContestForm } from "@/features/contest-form";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import type { Contest } from "@/shared/api/types";
import { contestStatusLabel, contestStatusTone, fmtDate, fmtNum } from "@/shared/lib/format";
import { Badge, cx, DataTable, PageActions, PageBody, stop } from "@/shared/ui";

const ACTIONS: { action: string; label: string; icon: LucideIcon; from: Contest["status"][]; confirm?: string; danger?: boolean }[] = [
  { action: "start", label: "Boshlash", icon: Play, from: ["DRAFT", "SCHEDULED"] },
  { action: "publish", label: "Rejalashtirish", icon: CalendarClock, from: ["DRAFT"] },
  { action: "resume", label: "Davom ettirish", icon: Play, from: ["PAUSED"] },
  { action: "pause", label: "To'xtatish", icon: Pause, from: ["ACTIVE"] },
  { action: "end", label: "Yakunlash", icon: Square, from: ["ACTIVE", "PAUSED", "SCHEDULED"], confirm: "Yakunlangach qayta boshlab va g'oliblik shartlarini o'zgartirib bo'lmaydi." },
  { action: "cancel", label: "Bekor qilish", icon: XCircle, from: ["DRAFT", "SCHEDULED", "ACTIVE", "PAUSED"], confirm: "Bekor qilingan konkursni tiklab bo'lmaydi.", danger: true },
];

export default function Contests() {
  const { contests, contest: selected, select, loading, error, refetch } = useContests();
  const writable = useCan()("contests.write");
  const { modal } = App.useApp();
  const [editing, setEditing] = useState<Contest | "new" | null>(null);
  const act = useAction((v: { id: number; action: string; label: string }) => api.post(`/contests/${v.id}/actions/${v.action}`), { success: (_, v) => `${v.label}: bajarildi` });
  const archive = useAction((id: number) => api.del(`/contests/${id}`), { success: "Arxivlandi" });

  const runAction = (c: Contest, a: (typeof ACTIONS)[number]) => {
    const input = { id: c.id, action: a.action, label: a.label };
    if (!a.confirm) return act.mutate(input);
    void modal.confirm({ title: `${c.title}: ${a.label.toLowerCase()}?`, content: a.confirm, okText: a.label, cancelText: "Orqaga", okButtonProps: { danger: a.danger }, onOk: () => act.mutateAsync(input).catch(() => undefined) });
  };
  const menu = (c: Contest): MenuProps => {
    const available = ACTIONS.filter((a) => a.from.includes(c.status));
    return {
      items: [
        ...available.map((a) => ({ key: a.action, label: a.label, icon: <a.icon size={15} />, danger: a.danger })),
        ...(["ACTIVE", "PAUSED"].includes(c.status) ? [] : [{ key: "archive", label: "Arxivlash", icon: <Archive size={15} /> }]),
      ],
      onClick: ({ key, domEvent }) => {
        domEvent.stopPropagation();
        const action = available.find((a) => a.action === key);
        if (action) runAction(c, action);
        else void modal.confirm({ title: `${c.title} arxivlansinmi?`, okText: "Arxivlash", onOk: () => archive.mutateAsync(c.id).catch(() => undefined) });
      },
    };
  };
  const tools = (c: Contest) =>
    writable && (
      <span className="inline-flex gap-1" {...stop}>
        <Tooltip title="Tahrirlash">
          <Button type="text" aria-label={`${c.title}: tahrirlash`} icon={<Pencil size={16} />} onClick={() => setEditing(c)} />
        </Tooltip>
        <Dropdown menu={menu(c)} trigger={["click"]}>
          <Button type="text" aria-label={`${c.title}: amallar`} icon={<MoreHorizontal size={18} />} loading={act.isPending && act.variables?.id === c.id} />
        </Dropdown>
      </span>
    );
  const name = (c: Contest) => (
    <div className="flex min-w-0 items-center gap-3">
      {c.banner_url ? (
        <img src={c.banner_url} alt="" className="h-11 w-16 shrink-0 rounded-[10px] object-cover" />
      ) : (
        <span className="flex h-11 w-16 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft text-primary"><Gift size={20} strokeWidth={1.5} /></span>
      )}
      <div className="min-w-0">
        <p className="m-0 font-semibold break-words text-heading">{c.title}</p>
        <p className={cx("m-0 text-xs", c.id === selected?.id ? "font-semibold text-primary" : "text-muted")}>#{c.id}{c.id === selected?.id ? " · tanlangan" : ""}</p>
      </div>
    </div>
  );
  const status = (c: Contest) => <Badge tone={contestStatusTone[c.status]} dot>{contestStatusLabel[c.status]}</Badge>;

  return (
    <PageBody fill>
      {writable && (
        <PageActions>
          <Button type="primary" icon={<Plus size={16} />} onClick={() => setEditing("new")}>Yangi konkurs</Button>
        </PageActions>
      )}
      <DataTable
        rows={loading ? undefined : contests}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        empty="Hali konkurs yo'q"
        onRow={(c) => select(c.id)}
        columns={[
          { title: "Konkurs", render: (_, c) => name(c) },
          { title: "Holat", width: 150, render: (_, c) => status(c) },
          { title: "Muddat", width: 170, render: (_, c) => <span className="text-xs text-muted">{fmtDate(c.start_at, c.timezone)}<br />{fmtDate(c.end_at, c.timezone)}</span> },
          { title: "Ishtirokchi", width: 110, align: "right", render: (_, c) => fmtNum(c.participants_count) },
          { title: "Da'vogar", width: 100, align: "right", render: (_, c) => <b className="text-green">{fmtNum(c.eligible_count)}</b> },
          { title: "Shart / G'olib", width: 120, align: "right", render: (_, c) => `${c.min_referrals} / ${c.winners_count}` },
          { title: "", width: 110, align: "right", render: (_, c) => tools(c) },
        ]}
        card={(c) => (
          <>
            <div className="flex items-start justify-between gap-2">
              {name(c)}
              {tools(c)}
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted">
              {status(c)}
              <span>{fmtNum(c.participants_count)} ishtirokchi · <b className="text-green">{fmtNum(c.eligible_count)}</b> da'vogar</span>
              <span>{fmtDate(c.start_at, c.timezone)} – {fmtDate(c.end_at, c.timezone)}</span>
            </div>
          </>
        )}
      />
      {editing && (
        <ContestForm
          contest={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(c) => {
            setEditing(null);
            select(c.id);
          }}
        />
      )}
    </PageBody>
  );
}
