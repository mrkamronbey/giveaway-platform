import { useState } from "react";
import { ArrowDown, ArrowUp, ExternalLink, Pencil, Plus, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { Channel } from "../api/types";
import { Badge, Button, Card, EmptyState, Field, Input, Loading, Modal, PageHeader, Toggle } from "../components/ui";
import { useAsync, useAuth, useContest, useToast } from "../context/app";
import { NeedContest } from "./Dashboard";

type Form = { title: string; chat_id: string; username: string; invite_url: string; is_active: boolean };

function ChannelForm({ contestId, initial, onClose, onSaved }: { contestId: number; initial: Channel | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [f, setF] = useState<Form>({
    title: initial?.title ?? "",
    chat_id: initial?.chat_id?.toString() ?? "",
    username: initial?.username ?? "",
    invite_url: initial?.invite_url ?? "",
    is_active: initial?.is_active ?? true,
  });
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      const body = {
        title: f.title,
        chat_id: f.chat_id.trim() ? Number(f.chat_id) : null,
        username: f.username.trim() || null,
        invite_url: f.invite_url.trim() || null,
        is_active: f.is_active,
      };
      if (initial) await api.patch(`/channels/${initial.id}`, body);
      else await api.post(`/contests/${contestId}/channels`, body);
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
      title={initial ? "Kanalni tahrirlash" : "Kanal qo'shish"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button loading={saving} onClick={save} disabled={!f.title.trim()}>Saqlash</Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Kanal nomi (tugmada ko'rinadi)">
          <Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="Rasmiy kanal" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Username" hint="Ochiq kanal: @kanal_nomi">
            <Input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} placeholder="@my_channel" />
          </Field>
          <Field label="Chat ID" hint="Yopiq kanal: -100…">
            <Input value={f.chat_id} onChange={(e) => setF({ ...f, chat_id: e.target.value.replace(/[^\d-]/g, "") })} placeholder="-1001234567890" />
          </Field>
        </div>
        <Field label="Obuna havolasi" hint="Bo'sh qoldirilsa https://t.me/username ishlatiladi. Yopiq kanal uchun taklif havolasini kiriting.">
          <Input value={f.invite_url} onChange={(e) => setF({ ...f, invite_url: e.target.value })} placeholder="https://t.me/+AbCdEf…" />
        </Field>
        <Toggle checked={f.is_active} onChange={(v) => setF({ ...f, is_active: v })} label="Faol" description="O'chirilgan kanal tekshirilmaydi" />
        <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
          Muhim: botni kanalga <b>administrator</b> qilib qo'shing — aks holda obunani ishonchli tekshirib bo'lmaydi.
        </p>
      </div>
    </Modal>
  );
}

export default function Channels() {
  const { contest } = useContest();
  const { can } = useAuth();
  const toast = useToast();
  const [editing, setEditing] = useState<Channel | null | "new">(null);
  const cid = contest?.id;
  const { data, loading, reload } = useAsync(() => (cid ? api.get<Channel[]>(`/contests/${cid}/channels`) : Promise.resolve(null)), [cid]);
  if (!contest) return <NeedContest />;
  const writable = can("channels.write");

  const move = async (idx: number, dir: -1 | 1) => {
    if (!data) return;
    const ids = data.map((c) => c.id);
    const j = idx + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[idx], ids[j]] = [ids[j], ids[idx]];
    try {
      await api.post(`/contests/${contest.id}/channels/reorder`, { ids });
      reload();
    } catch (e) {
      toast.error(e);
    }
  };
  const remove = async (c: Channel) => {
    if (!window.confirm(`"${c.title}" o'chirilsinmi?`)) return;
    try {
      await api.del(`/channels/${c.id}`);
      toast.success("O'chirildi");
      reload();
    } catch (e) {
      toast.error(e);
    }
  };
  const verify = async (c: Channel) => {
    try {
      const r = await api.post<{ ok: boolean; error?: string }>(`/channels/${c.id}/verify`);
      if (r.ok) toast.success("Bot kanalda administrator ✓");
      else toast.error(r.error ?? "Bot administrator emas");
      reload();
    } catch (e) {
      toast.error(e);
    }
  };
  const toggleActive = async (c: Channel) => {
    try {
      await api.patch(`/channels/${c.id}`, { is_active: !c.is_active });
      reload();
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <PageHeader
        title="Majburiy kanallar"
        subtitle={`${contest.title} — ishtirokchilar shu kanallarga obuna bo'lishi shart`}
        actions={writable && <Button icon={<Plus className="h-4 w-4" />} onClick={() => setEditing("new")}>Kanal qo'shish</Button>}
      />
      <Card>
        {loading ? (
          <Loading />
        ) : !data || data.length === 0 ? (
          <EmptyState title="Kanal qo'shilmagan" text="Kanal bo'lmasa, obuna bosqichi o'tkazib yuboriladi." />
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.map((c, i) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
                {writable && (
                  <div className="flex flex-col">
                    <button className="rounded p-0.5 hover:bg-slate-100 disabled:opacity-30 dark:hover:bg-slate-800" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Yuqoriga"><ArrowUp className="h-3.5 w-3.5" /></button>
                    <button className="rounded p-0.5 hover:bg-slate-100 disabled:opacity-30 dark:hover:bg-slate-800" disabled={i === data.length - 1} onClick={() => move(i, 1)} aria-label="Pastga"><ArrowDown className="h-3.5 w-3.5" /></button>
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{c.title}</p>
                  <p className="truncate text-xs text-slate-500">
                    {c.username ? `@${c.username}` : ""} {c.chat_id ? `· ${c.chat_id}` : ""} ·{" "}
                    <a href={c.invite_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-brand-600">
                      havola <ExternalLink className="h-3 w-3" />
                    </a>
                  </p>
                </div>
                {c.bot_is_admin === true && <Badge tone="green"><ShieldCheck className="h-3 w-3" /> Bot admin</Badge>}
                {c.bot_is_admin === false && <Badge tone="red"><ShieldAlert className="h-3 w-3" /> Bot admin emas</Badge>}
                <Badge tone={c.is_active ? "green" : "gray"}>{c.is_active ? "Faol" : "O'chirilgan"}</Badge>
                {writable && (
                  <div className="flex gap-1">
                    <Button size="sm" variant="secondary" onClick={() => verify(c)}>Tekshirish</Button>
                    <Button size="sm" variant="secondary" onClick={() => toggleActive(c)}>{c.is_active ? "O'chirish" : "Yoqish"}</Button>
                    <Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(c)} aria-label="Tahrirlash" />
                    <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5 text-red-500" />} onClick={() => remove(c)} aria-label="O'chirish" />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {editing && (
        <ChannelForm
          contestId={contest.id}
          initial={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            reload();
          }}
        />
      )}
    </>
  );
}
