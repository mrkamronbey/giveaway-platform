import { useState } from "react";
import { api } from "../api/client";
import type { ActivityLog, Page } from "../api/types";
import { Badge, Card, EmptyState, Loading, PageHeader, Pagination, Select, Table, Td, Th } from "../components/ui";
import { useAsync } from "../context/app";
import { fmtDate } from "../lib/format";

const PREFIXES = [
  ["", "Barcha amallar"],
  ["contest", "Konkurslar"],
  ["channel", "Kanallar"],
  ["message", "Xabarlar"],
  ["participant", "Ishtirokchilar"],
  ["draw", "G'olib aniqlash"],
  ["admin", "Adminlar"],
  ["auth", "Kirishlar"],
  ["settings", "Sozlamalar"],
];

const tone = (a: string) =>
  a.startsWith("draw") ? "violet" : a.includes("failed") || a.includes("denied") || a.includes("blocked") ? "red" : a.startsWith("auth") ? "blue" : a.startsWith("contest") ? "green" : "gray";

export default function Logs() {
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const { data, loading } = useAsync(() => api.get<Page<ActivityLog>>("/logs", { action, page, page_size: 50 }), [action, page]);
  return (
    <>
      <PageHeader title="Faoliyat jurnali" subtitle="Muhim admin amallari va avtomatik o'zgarishlar" />
      <Card>
        <Select className="mb-4 w-60" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
          {PREFIXES.map(([v, l]) => (
            <option key={v} value={v}>{l}</option>
          ))}
        </Select>
        {loading && !data ? (
          <Loading />
        ) : !data || data.items.length === 0 ? (
          <EmptyState title="Yozuvlar yo'q" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Vaqt</Th>
                  <Th>Admin</Th>
                  <Th>Amal</Th>
                  <Th>Obyekt</Th>
                  <Th>Tafsilotlar</Th>
                  <Th>IP</Th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((l) => (
                  <tr key={l.id}>
                    <Td className="text-xs text-slate-500">{fmtDate(l.created_at)}</Td>
                    <Td>{l.admin_username ?? <span className="text-slate-400">tizim</span>}</Td>
                    <Td><Badge tone={tone(l.action)}>{l.action}</Badge></Td>
                    <Td className="text-xs">{l.entity_type ? `${l.entity_type} #${l.entity_id}` : "—"}</Td>
                    <Td className="max-w-[360px] truncate font-mono text-[11px] text-slate-500" >
                      <span title={l.details ? JSON.stringify(l.details) : ""}>{l.details ? JSON.stringify(l.details) : "—"}</span>
                    </Td>
                    <Td className="text-xs text-slate-500">{l.ip_address ?? "—"}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
