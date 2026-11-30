import { useEffect, useMemo, useState } from "react";
import { RotateCcw, Save, Search } from "lucide-react";
import { api } from "../api/client";
import type { MessageItem } from "../api/types";
import { Badge, Button, Card, Input, Loading, PageHeader, Textarea } from "../components/ui";
import { useAsync, useAuth, useContest, useToast } from "../context/app";

type Scope = "contest" | "global";

export default function Messages() {
  const { contest } = useContest();
  const { can } = useAuth();
  const toast = useToast();
  const [scope, setScope] = useState<Scope>(contest ? "contest" : "global");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<{ rendered: string; unknown_variables: string[] } | null>(null);
  const [saving, setSaving] = useState(false);
  const [filter, setFilter] = useState("");
  const contestId = scope === "contest" ? contest?.id ?? null : null;

  const list = useAsync(() => api.get<MessageItem[]>("/messages", { contest_id: contestId }), [contestId]);
  const vars = useAsync(() => api.get<Record<string, string>>("/messages/variables"), []);
  const items = useMemo(
    () => (list.data ?? []).filter((m) => !filter || m.title.toLowerCase().includes(filter.toLowerCase()) || m.key.includes(filter.toLowerCase())),
    [list.data, filter],
  );
  const selected = list.data?.find((m) => m.key === selectedKey) ?? null;

  useEffect(() => {
    if (!selected) return;
    setText(scope === "contest" ? selected.contest_text ?? selected.global_text ?? selected.default_text : selected.global_text ?? selected.default_text);
  }, [selected, scope]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (!text) return setPreview(null);
      api.post<{ rendered: string; unknown_variables: string[] }>("/messages/preview", { text }).then(setPreview).catch(() => undefined);
    }, 300);
    return () => clearTimeout(t);
  }, [text]);

  const save = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      const r = await api.put<{ unknown_variables: string[] }>("/messages", { contest_id: contestId, key: selected.key, language: "uz", text });
      toast.success(r.unknown_variables.length ? `Saqlandi. Noma'lum o'zgaruvchilar: ${r.unknown_variables.join(", ")}` : "Saqlandi");
      list.reload();
    } catch (e) {
      toast.error(e);
    } finally {
      setSaving(false);
    }
  };
  const reset = async () => {
    if (!selected) return;
    const id = scope === "contest" ? selected.contest_id_override : selected.global_id;
    if (!id) return;
    try {
      await api.del(`/messages/${id}`);
      toast.success("Standart matnga qaytarildi");
      list.reload();
    } catch (e) {
      toast.error(e);
    }
  };

  const overridden = (m: MessageItem) => (scope === "contest" ? m.contest_text !== null : m.global_text !== null);
  const writable = can("messages.write");

  return (
    <>
      <PageHeader
        title="Bot xabarlari"
        subtitle="Barcha bot matnlari shu yerda tahrirlanadi. Konkursga xos matn global matndan ustun turadi."
        actions={
          <div className="inline-flex min-w-0 max-w-full rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
            {(["contest", "global"] as Scope[]).map((s) => (
              <button
                key={s}
                disabled={s === "contest" && !contest}
                onClick={() => setScope(s)}
                className={`min-w-0 truncate rounded-md px-3 py-1.5 text-sm font-medium transition ${scope === s ? "bg-brand-600 text-white" : "text-slate-600 dark:text-slate-300"}`}
              >
                {s === "contest" ? `Konkurs: ${contest?.title ?? "—"}` : "Global (barcha konkurslar)"}
              </button>
            ))}
          </div>
        }
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[320px_1fr]">
        <Card className="lg:sticky lg:top-20 lg:self-start">
          <div className="relative mb-3">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <Input className="pl-9" placeholder="Qidirish" value={filter} onChange={(e) => setFilter(e.target.value)} />
          </div>
          {list.loading && !list.data ? (
            <Loading />
          ) : (
            <ul className="-mx-2 max-h-[65vh] space-y-0.5 overflow-y-auto">
              {items.map((m) => (
                <li key={m.key}>
                  <button
                    onClick={() => setSelectedKey(m.key)}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm transition ${
                      selectedKey === m.key ? "bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300" : "hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    }`}
                  >
                    <span className="truncate">{m.title}</span>
                    {overridden(m) && <Badge tone="violet">o'zgartirilgan</Badge>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {selected ? (
          <div className="min-w-0 space-y-6">
            <Card
              title={selected.title}
              actions={
                writable && (
                  <>
                    {overridden(selected) && (
                      <Button size="sm" variant="secondary" icon={<RotateCcw className="h-3.5 w-3.5" />} onClick={reset}>
                        Standartga qaytarish
                      </Button>
                    )}
                    <Button size="sm" icon={<Save className="h-3.5 w-3.5" />} loading={saving} onClick={save}>
                      Saqlash
                    </Button>
                  </>
                )
              }
            >
              <p className="mb-2 font-mono text-xs text-slate-400">{selected.key}</p>
              <Textarea rows={10} value={text} onChange={(e) => setText(e.target.value)} disabled={!writable} className="font-mono text-[13px]" />
              <p className="mt-2 text-xs text-slate-500">Telegram HTML teglari qo'llab-quvvatlanadi: &lt;b&gt;, &lt;i&gt;, &lt;u&gt;, &lt;a href&gt;, &lt;code&gt;.</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {Object.entries(vars.data ?? {}).map(([k, desc]) => (
                  <button key={k} title={desc} onClick={() => setText((t) => `${t}{${k}}`)} className="rounded-md bg-slate-100 px-2 py-1 font-mono text-[11px] text-slate-600 hover:bg-brand-100 hover:text-brand-700 dark:bg-slate-800 dark:text-slate-300">
                    {`{${k}}`}
                  </button>
                ))}
              </div>
            </Card>
            <Card title="Ko'rinishi (namuna ma'lumotlar bilan)">
              <div className="max-w-md rounded-2xl rounded-bl-sm bg-sky-50 p-4 text-sm shadow-sm dark:bg-sky-950/40">
                <div className="whitespace-pre-wrap break-words">{preview?.rendered.replace(/<[^>]+>/g, "") ?? ""}</div>
              </div>
              {preview && preview.unknown_variables.length > 0 && (
                <p className="mt-3 text-xs text-amber-600">Noma'lum o'zgaruvchilar: {preview.unknown_variables.join(", ")}</p>
              )}
            </Card>
          </div>
        ) : (
          <Card>
            <p className="py-10 text-center text-sm text-slate-500">Tahrirlash uchun chapdan xabarni tanlang</p>
          </Card>
        )}
      </div>
    </>
  );
}
