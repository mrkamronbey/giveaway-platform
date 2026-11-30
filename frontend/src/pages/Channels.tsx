import { useState, type FormEvent } from "react";
import { ArrowDown, ArrowUp, ExternalLink, Plus, Send, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { Channel } from "../api/types";
import { Badge, Button, Card, EmptyState, Input, Loading, PageHeader } from "../components/ui";
import { useAsync, useAuth, useContest, useToast } from "../context/app";
import { getTelegram } from "../lib/telegram";
import { NeedContest } from "./Dashboard";

function AddChannel({ contestId, onAdded }: { contestId: number; onAdded: () => void }) {
  const toast = useToast();
  const [ref, setRef] = useState("");
  const [busy, setBusy] = useState(false);
  const botLink = useAsync(() => api.get<{ url: string }>(`/contests/${contestId}/channels/bot-link`), [contestId]);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const c = await api.post<Channel>(`/contests/${contestId}/channels/connect`, { ref: ref.trim() });
      toast.success(`${c.title} qo'shildi`);
      setRef("");
      onAdded();
    } catch (err) {
      toast.error(err);
    } finally {
      setBusy(false);
    }
  };
  const openBot = () => {
    const url = botLink.data?.url;
    if (!url) return;
    const tg = getTelegram();
    if (tg?.openTelegramLink) {
      tg.openTelegramLink(url);
      tg.close?.();
    } else window.open(url, "_blank", "noopener");
  };

  return (
    <Card title="Kanal qo'shish" className="mb-6">
      <Button className="w-full sm:w-auto" size="lg" icon={<Send className="h-4 w-4" />} onClick={openBot} disabled={!botLink.data}>
        Botda tanlash (eng oson)
      </Button>
      <p className="mt-2 text-xs text-slate-500">Ro'yxatdan kanalni tanlaysiz yoki postini forward qilasiz. Yopiq kanallar uchun ham ishlaydi.</p>
      <form onSubmit={add} className="mt-4 flex flex-wrap gap-2">
        <Input className="min-w-0 flex-1 basis-52" placeholder="@kanal_nomi yoki https://t.me/kanal_nomi" aria-label="Kanal username yoki havolasi" value={ref} onChange={(e) => setRef(e.target.value)} />
        <Button type="submit" variant="secondary" icon={<Plus className="h-4 w-4" />} loading={busy} disabled={ref.trim().length < 3}>Qo'shish</Button>
      </form>
    </Card>
  );
}

export default function Channels() {
  const { contest } = useContest();
  const { can } = useAuth();
  const toast = useToast();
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
      />
      {writable && <AddChannel key={contest.id} contestId={contest.id} onAdded={reload} />}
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
                    {c.username ? `@${c.username}` : ""} 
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
                    <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5 text-red-500" />} onClick={() => remove(c)} aria-label="O'chirish" />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
