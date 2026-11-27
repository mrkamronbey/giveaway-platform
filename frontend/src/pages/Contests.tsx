import { useState, type ReactNode } from "react";
import { Archive, CalendarClock, Image as ImageIcon, Pause, Pencil, Play, Plus, Square, XCircle } from "lucide-react";
import { api } from "../api/client";
import type { Contest } from "../api/types";
import { Badge, Button, Card, EmptyState, Field, Input, Modal, PageHeader, Select, Table, Td, Textarea, Th, Toggle } from "../components/ui";
import { useAuth, useContest, useToast } from "../context/app";
import { contestStatusLabel, contestStatusTone, fmtDate, fmtNum, TIMEZONES, toLocalInput } from "../lib/format";

type FormState = {
  title: string;
  description: string;
  rules_text: string;
  start_at: string;
  end_at: string;
  timezone: string;
  min_referrals: number;
  winners_count: number;
  allow_pre_registration: boolean;
  show_countdown: boolean;
  freeze_on_end: boolean;
  restore_referrals_on_rejoin: boolean;
  require_subscription_for_eligibility: boolean;
  allow_foreign_contact: boolean;
  unique_phone: boolean;
};

const EMPTY: FormState = {
  title: "",
  description: "",
  rules_text: "",
  start_at: "",
  end_at: "",
  timezone: "Asia/Tashkent",
  min_referrals: 10,
  winners_count: 1,
  allow_pre_registration: false,
  show_countdown: true,
  freeze_on_end: true,
  restore_referrals_on_rejoin: true,
  require_subscription_for_eligibility: true,
  allow_foreign_contact: false,
  unique_phone: true,
};

function fromContest(c: Contest): FormState {
  return {
    title: c.title,
    description: c.description ?? "",
    rules_text: c.rules_text ?? "",
    start_at: toLocalInput(c.start_at, c.timezone),
    end_at: toLocalInput(c.end_at, c.timezone),
    timezone: c.timezone,
    min_referrals: c.min_referrals,
    winners_count: c.winners_count,
    allow_pre_registration: c.allow_pre_registration,
    show_countdown: c.show_countdown,
    freeze_on_end: c.freeze_on_end,
    restore_referrals_on_rejoin: c.restore_referrals_on_rejoin,
    require_subscription_for_eligibility: c.require_subscription_for_eligibility,
    allow_foreign_contact: c.allow_foreign_contact,
    unique_phone: c.unique_phone,
  };
}

function ContestForm({ initial, onClose, onSaved }: { initial: Contest | null; onClose: () => void; onSaved: (c: Contest) => void }) {
  const toast = useToast();
  const [f, setF] = useState<FormState>(initial ? fromContest(initial) : EMPTY);
  const [banner, setBanner] = useState<File | null>(null);
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((s) => ({ ...s, [k]: v }));

  const save = async () => {
    setSaving(true);
    try {
      // Datetimes are sent without offset → backend interprets them in the contest timezone.
      const body = {
        ...f,
        description: f.description || null,
        rules_text: f.rules_text || null,
        start_at: f.start_at ? `${f.start_at}:00` : null,
        end_at: f.end_at ? `${f.end_at}:00` : null,
      };
      let saved = initial ? await api.patch<Contest>(`/contests/${initial.id}`, body) : await api.post<Contest>("/contests", body);
      if (banner) {
        const fd = new FormData();
        fd.append("file", banner);
        saved = await api.post<Contest>(`/contests/${saved.id}/banner`, fd);
      }
      toast.success("Saqlandi");
      onSaved(saved);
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
      size="xl"
      title={initial ? "Konkursni tahrirlash" : "Yangi konkurs"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button onClick={save} loading={saving} disabled={f.title.trim().length < 2}>
            Saqlash
          </Button>
        </>
      }
    >
      <div className="grid gap-5 md:grid-cols-2">
        <div className="space-y-4">
          <Field label="Nomi">
            <Input value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="Yangi yil konkursi" />
          </Field>
          <Field label="Tavsif">
            <Textarea rows={3} value={f.description} onChange={(e) => set("description", e.target.value)} />
          </Field>
          <Field label="Qoidalar matni (/rules)" hint="Bo'sh bo'lsa standart qoidalar xabari ishlatiladi. O'zgaruvchilar: {minimum_referrals}, {contest_title}…">
            <Textarea rows={4} value={f.rules_text} onChange={(e) => set("rules_text", e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Boshlanish">
              <Input type="datetime-local" value={f.start_at} onChange={(e) => set("start_at", e.target.value)} />
            </Field>
            <Field label="Tugash">
              <Input type="datetime-local" value={f.end_at} onChange={(e) => set("end_at", e.target.value)} />
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Vaqt zonasi">
              <Select value={f.timezone} onChange={(e) => set("timezone", e.target.value)}>
                {TIMEZONES.map((tz) => (
                  <option key={tz}>{tz}</option>
                ))}
              </Select>
            </Field>
            <Field label="Min. taklif">
              <Input type="number" min={0} value={f.min_referrals} onChange={(e) => set("min_referrals", Number(e.target.value))} />
            </Field>
            <Field label="G'oliblar soni">
              <Input type="number" min={1} value={f.winners_count} onChange={(e) => set("winners_count", Number(e.target.value))} />
            </Field>
          </div>
          <Field label="Banner rasmi (PNG/JPG/WEBP, ≤5MB)">
            <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-slate-300 p-3 text-sm text-slate-500 hover:border-brand-400 dark:border-slate-700">
              <ImageIcon className="h-5 w-5" />
              <span className="truncate">{banner?.name ?? (initial?.banner_url ? "Joriy banner mavjud — almashtirish uchun tanlang" : "Fayl tanlang")}</span>
              <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(e) => setBanner(e.target.files?.[0] ?? null)} />
            </label>
          </Field>
        </div>
        <div className="space-y-1 rounded-xl bg-slate-50 p-2 dark:bg-slate-800/40">
          <p className="px-2 pb-1 pt-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Qoidalar</p>
          <Toggle checked={f.allow_pre_registration} onChange={(v) => set("allow_pre_registration", v)} label="Oldindan ro'yxatdan o'tish" description="Konkurs boshlanishidan oldin ro'yxatdan o'tishga ruxsat" />
          <Toggle checked={f.show_countdown} onChange={(v) => set("show_countdown", v)} label="Teskari sanoqni ko'rsatish" description="Boshlanmagan konkurs uchun qolgan vaqt" />
          <Toggle checked={f.freeze_on_end} onChange={(v) => set("freeze_on_end", v)} label="Yakunda muzlatish" description="Konkurs tugagach referallar o'zgarmaydi" />
          <Toggle checked={f.restore_referrals_on_rejoin} onChange={(v) => set("restore_referrals_on_rejoin", v)} label="Qayta obunada tiklash" description="Do'st kanalga qaytsa taklif qayta hisoblanadi" />
          <Toggle checked={f.require_subscription_for_eligibility} onChange={(v) => set("require_subscription_for_eligibility", v)} label="Da'vogar ham obuna bo'lishi shart" />
          <Toggle checked={f.unique_phone} onChange={(v) => set("unique_phone", v)} label="Telefon raqami yagona" description="Bitta raqam bilan faqat bitta ishtirokchi" />
          <Toggle checked={f.allow_foreign_contact} onChange={(v) => set("allow_foreign_contact", v)} label="Boshqa odam kontaktiga ruxsat" description="Tavsiya etilmaydi" />
        </div>
      </div>
    </Modal>
  );
}

const ACTIONS: { action: string; label: string; icon: ReactNode; from: Contest["status"][]; variant?: "secondary" | "danger" | "success" }[] = [
  { action: "publish", label: "Rejalashtirish", icon: <CalendarClock className="h-3.5 w-3.5" />, from: ["DRAFT"] },
  { action: "start", label: "Boshlash", icon: <Play className="h-3.5 w-3.5" />, from: ["DRAFT", "SCHEDULED"], variant: "success" },
  { action: "pause", label: "To'xtatish", icon: <Pause className="h-3.5 w-3.5" />, from: ["ACTIVE"] },
  { action: "resume", label: "Davom ettirish", icon: <Play className="h-3.5 w-3.5" />, from: ["PAUSED"], variant: "success" },
  { action: "end", label: "Yakunlash", icon: <Square className="h-3.5 w-3.5" />, from: ["ACTIVE", "PAUSED", "SCHEDULED"] },
  { action: "cancel", label: "Bekor qilish", icon: <XCircle className="h-3.5 w-3.5" />, from: ["DRAFT", "SCHEDULED", "ACTIVE", "PAUSED"], variant: "danger" },
];

export default function Contests() {
  const { contests, reload, select } = useContest();
  const { can } = useAuth();
  const toast = useToast();
  const [editing, setEditing] = useState<Contest | null | "new">(null);
  const [busy, setBusy] = useState<string | null>(null);

  const act = async (c: Contest, action: string, label: string) => {
    if (["end", "cancel"].includes(action) && !window.confirm(`"${c.title}" — ${label}?`)) return;
    setBusy(`${c.id}:${action}`);
    try {
      await api.post(`/contests/${c.id}/actions/${action}`);
      toast.success(`${label}: bajarildi`);
      await reload();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(null);
    }
  };

  const archive = async (c: Contest) => {
    if (!window.confirm(`"${c.title}" arxivlansinmi?`)) return;
    try {
      await api.del(`/contests/${c.id}`);
      toast.success("Arxivlandi");
      await reload();
    } catch (e) {
      toast.error(e);
    }
  };

  const writable = can("contests.write");
  return (
    <>
      <PageHeader
        title="Konkurslar"
        subtitle="Bir nechta konkursni parallel boshqaring. Holatlar vaqt bo'yicha avtomatik o'zgaradi."
        actions={writable && <Button icon={<Plus className="h-4 w-4" />} onClick={() => setEditing("new")}>Yangi konkurs</Button>}
      />
      <Card>
        {contests.length === 0 ? (
          <EmptyState title="Hali konkurs yo'q" text="Birinchi konkursni yarating." />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Konkurs</Th>
                <Th>Holat</Th>
                <Th>Muddat</Th>
                <Th>Ishtirokchi / Da'vogar</Th>
                <Th>Min / G'olib</Th>
                <Th className="text-right">Amallar</Th>
              </tr>
            </thead>
            <tbody>
              {contests.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/30">
                  <Td>
                    <button className="flex items-center gap-3 text-left" onClick={() => select(c.id)}>
                      {c.banner_url ? <img src={c.banner_url} alt="" className="h-10 w-14 rounded-lg object-cover" /> : <div className="h-10 w-14 rounded-lg bg-gradient-to-br from-brand-200 to-violet-200 dark:from-brand-900 dark:to-violet-900" />}
                      <div>
                        <p className="font-medium">{c.title}</p>
                        <p className="text-xs text-slate-500">#{c.id} · {c.timezone}</p>
                      </div>
                    </button>
                  </Td>
                  <Td>
                    <Badge tone={contestStatusTone[c.status]} dot>
                      {contestStatusLabel[c.status]}
                    </Badge>
                  </Td>
                  <Td className="text-xs text-slate-500">
                    <div>{fmtDate(c.start_at, c.timezone)}</div>
                    <div>{fmtDate(c.end_at, c.timezone)}</div>
                  </Td>
                  <Td className="tabular-nums">
                    {fmtNum(c.participants_count)} / <span className="font-semibold text-emerald-600">{fmtNum(c.eligible_count)}</span>
                  </Td>
                  <Td className="tabular-nums">
                    {c.min_referrals} / {c.winners_count}
                  </Td>
                  <Td>
                    <div className="flex flex-wrap justify-end gap-1.5">
                      {writable &&
                        ACTIONS.filter((a) => a.from.includes(c.status)).map((a) => (
                          <Button key={a.action} size="sm" variant={a.variant ?? "secondary"} icon={a.icon} loading={busy === `${c.id}:${a.action}`} onClick={() => act(c, a.action, a.label)}>
                            {a.label}
                          </Button>
                        ))}
                      {writable && (
                        <Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(c)} aria-label="Tahrirlash" />
                      )}
                      {writable && !["ACTIVE", "PAUSED"].includes(c.status) && (
                        <Button size="sm" variant="ghost" icon={<Archive className="h-3.5 w-3.5" />} onClick={() => archive(c)} aria-label="Arxivlash" />
                      )}
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {editing && (
        <ContestForm
          initial={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={async (c) => {
            setEditing(null);
            await reload();
            select(c.id);
          }}
        />
      )}
    </>
  );
}
