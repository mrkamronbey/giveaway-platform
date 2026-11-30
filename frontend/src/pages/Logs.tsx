import { Select } from "antd";
import { useState } from "react";
import { useGet } from "@/shared/api/query";
import type { ActivityLog, Page } from "@/shared/api/types";
import { fmtDate, type Tone } from "@/shared/lib/format";
import { Badge, DataTable, PageBody, Toolbar } from "@/shared/ui";

const GROUPS = [["", "Barcha amallar"], ["contest", "Konkurslar"], ["channel", "Kanallar"], ["message", "Xabarlar"], ["participant", "Ishtirokchilar"], ["draw", "G'olib aniqlash"], ["admin", "Adminlar"], ["auth", "Kirishlar"], ["settings", "Sozlamalar"]];
const tone = (a: string): Tone => (/failed|denied|blocked|removed/.test(a) ? "red" : a.startsWith("draw") ? "violet" : a.startsWith("auth") ? "blue" : a.startsWith("contest") ? "green" : "gray");

export default function Logs() {
  const [action, setAction] = useState("");
  const [paging, setPaging] = useState({ page: 1, pageSize: 50 });
  const list = useGet<Page<ActivityLog>>("/logs", { action, page: paging.page, page_size: paging.pageSize });
  const details = (l: ActivityLog) => (l.details ? JSON.stringify(l.details) : "—");
  const object = (l: ActivityLog) => (l.entity_type ? `${l.entity_type} #${l.entity_id}` : "—");
  return (
    <PageBody fill>
      <Toolbar>
        <Select className="min-w-56" aria-label="Amal turi" value={action} onChange={(v) => { setAction(v); setPaging((p) => ({ ...p, page: 1 })); }} options={GROUPS.map(([value, label]) => ({ value, label }))} />
      </Toolbar>
      <DataTable
        rows={list.data?.items}
        loading={list.isLoading}
        fetching={list.isPlaceholderData}
        error={list.error}
        onRetry={() => void list.refetch()}
        empty="Yozuvlar yo'q"
        paging={{ ...paging, total: list.data?.total ?? 0, onChange: (page, pageSize) => setPaging({ page: pageSize === paging.pageSize ? page : 1, pageSize }) }}
        columns={[
          { title: "Vaqt", width: 150, render: (_, l) => <span className="text-xs text-muted">{fmtDate(l.created_at)}</span> },
          { title: "Admin", width: 130, render: (_, l) => l.admin_username ?? <span className="text-muted">tizim</span> },
          { title: "Amal", width: 190, render: (_, l) => <Badge tone={tone(l.action)}>{l.action}</Badge> },
          { title: "Obyekt", width: 140, render: (_, l) => <span className="text-xs">{object(l)}</span> },
          { title: "Tafsilotlar", render: (_, l) => <span className="line-clamp-2 max-w-md font-mono text-[11px] break-all text-muted" title={details(l)}>{details(l)}</span> },
          { title: "IP", width: 130, render: (_, l) => <span className="text-xs text-muted">{l.ip_address ?? "—"}</span> },
        ]}
        card={(l) => (
          <>
            <div className="flex items-center justify-between gap-2"><Badge tone={tone(l.action)}>{l.action}</Badge><span className="text-xs text-muted">{fmtDate(l.created_at)}</span></div>
            <p className="m-0 mt-2 text-xs">{l.admin_username ?? "tizim"} · {object(l)}</p>
            {l.details && <p className="m-0 mt-1 line-clamp-3 font-mono text-[11px] break-all text-muted">{details(l)}</p>}
          </>
        )}
      />
    </PageBody>
  );
}
