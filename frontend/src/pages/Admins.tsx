import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { api } from "../api/client";
import type { Admin, Role } from "../api/types";
import { Badge, Button, Card, Field, Input, Loading, Modal, PageHeader, Select, Table, Td, Th, Toggle } from "../components/ui";
import { useAsync, useAuth, useToast } from "../context/app";
import { fmtDate } from "../lib/format";

function AdminForm({ initial, roles, onClose, onSaved }: { initial: Admin | null; roles: Role[]; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [username, setUsername] = useState(initial?.username ?? "");
  const [fullName, setFullName] = useState(initial?.full_name ?? "");
  const [telegramId, setTelegramId] = useState(initial?.telegram_id?.toString() ?? "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<string>(initial?.role ?? "admin");
  const [active, setActive] = useState(initial?.is_active ?? true);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      const tg = telegramId.trim() ? Number(telegramId) : null;
      if (initial) {
        await api.patch(`/admins/${initial.id}`, { full_name: fullName || null, telegram_id: tg, role, is_active: active, ...(password ? { password } : {}) });
      } else {
        await api.post("/admins", { username, full_name: fullName || null, telegram_id: tg, role, password: password || null });
      }
      toast.success("Saqlandi");
      onSaved();
    } catch (e) {
      toast.error(e);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={initial ? `Admin: ${initial.username}` : "Yangi admin"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button loading={saving} onClick={save}>Saqlash</Button>
        </>
      }
    >
      <div className="space-y-4">
        {!initial && (
          <Field label="Login">
            <Input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="admin2" />
          </Field>
        )}
        <Field label="To'liq ism">
          <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </Field>
        <Field label="Telegram ID" hint="Web App orqali kirish uchun. @userinfobot orqali bilib olish mumkin.">
          <Input value={telegramId} onChange={(e) => setTelegramId(e.target.value.replace(/\D/g, ""))} placeholder="123456789" />
        </Field>
        <Field label={initial ? "Yangi parol (ixtiyoriy)" : "Parol"} hint="Kamida 10 belgi, harf va raqam">
          <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Field label="Rol">
          <Select value={role} onChange={(e) => setRole(e.target.value)}>
            {roles.map((r) => (
              <option key={r.name} value={r.name}>{r.title}</option>
            ))}
          </Select>
        </Field>
        {initial && <Toggle checked={active} onChange={setActive} label="Faol" />}
      </div>
    </Modal>
  );
}

export default function Admins() {
  const { admin: me } = useAuth();
  const admins = useAsync(() => api.get<Admin[]>("/admins"), []);
  const roles = useAsync(() => api.get<Role[]>("/admins/roles"), []);
  const [editing, setEditing] = useState<Admin | null | "new">(null);

  return (
    <>
      <PageHeader title="Adminlar" subtitle="Rollar: Super Admin — hammasi; Admin — adminlar va tizim sozlamalaridan tashqari; Moderator — faqat ko'rish" actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setEditing("new")}>Admin qo'shish</Button>} />
      <Card>
        {admins.loading || !admins.data ? (
          <Loading />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Login</Th>
                <Th>Rol</Th>
                <Th>Telegram ID</Th>
                <Th>Oxirgi kirish</Th>
                <Th>Holat</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {admins.data.map((a) => (
                <tr key={a.id}>
                  <Td>
                    <p className="font-medium">{a.username} {a.id === me?.id && <span className="text-xs text-slate-400">(siz)</span>}</p>
                    <p className="text-xs text-slate-500">{a.full_name}</p>
                  </Td>
                  <Td><Badge tone={a.role === "super_admin" ? "violet" : a.role === "admin" ? "blue" : "gray"}>{a.role_title}</Badge></Td>
                  <Td className="tabular-nums">{a.telegram_id ?? "—"}</Td>
                  <Td className="text-xs text-slate-500">{fmtDate(a.last_login_at)}</Td>
                  <Td><Badge tone={a.is_active ? "green" : "red"}>{a.is_active ? "Faol" : "O'chirilgan"}</Badge></Td>
                  <Td><Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(a)} aria-label="Tahrirlash" /></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {editing && roles.data && (
        <AdminForm
          initial={editing === "new" ? null : editing}
          roles={roles.data}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            admins.reload();
          }}
        />
      )}
    </>
  );
}
