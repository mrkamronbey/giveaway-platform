import { Button } from "antd";
import { Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/entities/session";
import { AdminForm } from "@/features/admin-form";
import { useGet } from "@/shared/api/query";
import type { Admin, Role } from "@/shared/api/types";
import { fmtDate } from "@/shared/lib/format";
import { Badge, DataTable, PageActions, PageBody, Person } from "@/shared/ui";

export default function Admins() {
  const me = useSession((s) => s.admin);
  const admins = useGet<Admin[]>("/admins");
  const roles = useGet<Role[]>("/admins/roles");
  const [editing, setEditing] = useState<Admin | "new" | null>(null);
  const who = (a: Admin) => <Person name={a.full_name || a.username} sub={`${a.username}${a.id === me?.id ? " · siz" : ""}`} />;
  const role = (a: Admin) => <Badge tone={a.role === "super_admin" ? "violet" : a.role === "admin" ? "blue" : "gray"}>{a.role_title}</Badge>;
  const state = (a: Admin) => <Badge tone={a.is_active ? "green" : "red"} dot>{a.is_active ? "Faol" : "O'chirilgan"}</Badge>;
  const edit = (a: Admin) => <Button type="text" aria-label={`${a.username}: tahrirlash`} icon={<Pencil size={16} />} onClick={() => setEditing(a)} />;
  return (
    <PageBody fill>
      <PageActions>
        <Button type="primary" icon={<Plus size={16} />} onClick={() => setEditing("new")}>Admin qo'shish</Button>
      </PageActions>
      <p className="m-0 mb-3 text-muted">Super Admin: hammasi. Admin: adminlar va tizim sozlamalaridan tashqari. Moderator: faqat ko'rish.</p>
      <DataTable
        rows={admins.data}
        loading={admins.isLoading}
        error={admins.error}
        onRetry={() => void admins.refetch()}
        empty="Admin yo'q"
        minWidth={760}
        columns={[
          { title: "Admin", render: (_, a) => who(a) },
          { title: "Rol", width: 140, render: (_, a) => role(a) },
          { title: "Telegram ID", width: 140, render: (_, a) => a.telegram_id ?? "—" },
          { title: "Oxirgi kirish", width: 160, render: (_, a) => <span className="text-xs text-muted">{fmtDate(a.last_login_at)}</span> },
          { title: "Holat", width: 130, render: (_, a) => state(a) },
          { title: "", width: 60, render: (_, a) => edit(a) },
        ]}
        card={(a) => (
          <>
            <div className="flex items-start justify-between gap-2">{who(a)}{edit(a)}</div>
            <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted">{role(a)}{state(a)}<span>Telegram ID: {a.telegram_id ?? "—"}</span></div>
          </>
        )}
      />
      {editing && roles.data && <AdminForm admin={editing === "new" ? null : editing} roles={roles.data} onClose={() => setEditing(null)} />}
    </PageBody>
  );
}
