import { App, Button, Input, Segmented, Skeleton, Tooltip } from "antd";
import { ArrowLeft, RotateCcw, Save } from "lucide-react";
import { useState } from "react";
import { useContests } from "@/entities/contest";
import { useCan } from "@/entities/session";
import { api } from "@/shared/api/client";
import { useAction, useGet } from "@/shared/api/query";
import type { MessageItem } from "@/shared/api/types";
import { useDebounced, usePhone } from "@/shared/lib/hooks";
import { Badge, cx, EmptyState, ErrorState, PageBody, Panel, SearchInput } from "@/shared/ui";

type Scope = "contest" | "global";
const overridden = (m: MessageItem, scope: Scope) => (scope === "contest" ? m.contest_text !== null : m.global_text !== null);
const current = (m: MessageItem, scope: Scope) => (scope === "contest" ? m.effective_text : (m.global_text ?? m.default_text));

function Editor({ item, scope, contestId, onBack }: { item: MessageItem; scope: Scope; contestId: number | null; onBack?: () => void }) {
  const writable = useCan()("messages.write");
  const { modal } = App.useApp();
  const saved = current(item, scope);
  const [text, setText] = useState(saved);
  const debounced = useDebounced(text, 300);
  const vars = useGet<Record<string, string>>("/messages/variables");
  // POST, but read-only: the server renders the text with sample data.
  const preview = useGet<{ rendered: string; unknown_variables: string[] }>(debounced ? "/messages/preview" : null, { text: debounced }, {
    queryFn: () => api.post<{ rendered: string; unknown_variables: string[] }>("/messages/preview", { text: debounced }),
    staleTime: Infinity,
  });
  const save = useAction(() => api.put<{ unknown_variables: string[] }>("/messages", { contest_id: contestId, key: item.key, language: "uz", text }), {
    success: (r) => (r.unknown_variables.length ? `Saqlandi. Noma'lum o'zgaruvchilar: ${r.unknown_variables.join(", ")}` : "Saqlandi"),
  });
  const overrideId = scope === "contest" ? item.contest_id_override : item.global_id;
  const reset = useAction(() => api.del(`/messages/${overrideId}`), {
    success: "Standart matnga qaytarildi",
    onSuccess: () => setText(scope === "contest" ? (item.global_text ?? item.default_text) : item.default_text),
  });
  return (
    <div className="min-w-0 space-y-4">
      {onBack && <Button icon={<ArrowLeft size={16} />} onClick={onBack}>Barcha xabarlar</Button>}
      <Panel
        title={item.title}
        subtitle={<code>{item.key}</code>}
        extra={
          writable && (
            <div className="flex flex-wrap gap-2">
              {overridden(item, scope) && (
                <Button icon={<RotateCcw size={15} />} loading={reset.isPending} onClick={() => void modal.confirm({ title: "Standart matnga qaytarilsinmi?", okText: "Qaytarish", onOk: () => reset.mutateAsync(undefined).catch(() => undefined) })}>
                  Standart
                </Button>
              )}
              <Button type="primary" icon={<Save size={15} />} loading={save.isPending} disabled={text === saved || !text.trim()} onClick={() => save.mutate(undefined)}>
                Saqlash
              </Button>
            </div>
          )
        }
      >
        <Input.TextArea aria-label="Xabar matni" value={text} onChange={(e) => setText(e.target.value)} disabled={!writable} maxLength={4000} autoSize={{ minRows: 9, maxRows: 22 }} className="font-mono! text-[13px]!" />
        <p className="m-0 mt-2 text-xs text-muted">HTML teglar: &lt;b&gt;, &lt;i&gt;, &lt;u&gt;, &lt;a href&gt;, &lt;code&gt;. O'zgaruvchi qo'shish uchun bosing:</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {Object.entries(vars.data ?? {}).map(([k, hint]) => (
            <Tooltip key={k} title={hint}>
              <button type="button" disabled={!writable} onClick={() => setText((t) => `${t}{${k}}`)} className="rounded-md border-0 bg-subtle px-2 py-1 font-mono text-[11px] text-content transition-colors hover:bg-primary-soft hover:text-primary">
                {`{${k}}`}
              </button>
            </Tooltip>
          ))}
        </div>
      </Panel>
      <Panel title="Ko'rinishi" subtitle="Namuna ma'lumotlar bilan">
        <div className="max-w-md rounded-2xl rounded-bl-sm bg-primary-soft p-4 text-heading">
          <div className="break-words whitespace-pre-wrap">{preview.data?.rendered.replace(/<[^>]+>/g, "")}</div>
        </div>
        {!!preview.data?.unknown_variables.length && <p className="m-0 mt-3 text-xs text-amber">Noma'lum o'zgaruvchilar: {preview.data.unknown_variables.join(", ")}</p>}
      </Panel>
    </div>
  );
}

export default function Messages() {
  const { contest, loading } = useContests();
  const phone = usePhone();
  const [chosen, setChosen] = useState<Scope>("contest");
  const [key, setKey] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const scope: Scope = contest ? chosen : "global";
  const contestId = scope === "contest" ? contest!.id : null;
  const list = useGet<MessageItem[]>(loading ? null : "/messages", { contest_id: contestId });
  const needle = q.trim().toLowerCase();
  const items = (list.data ?? []).filter((m) => `${m.title} ${m.key}`.toLowerCase().includes(needle));
  const item = list.isPlaceholderData ? undefined : list.data?.find((m) => m.key === key);

  const picker = (
    <Panel className="lg:sticky lg:top-[15px]" flush>
      <div className="space-y-3 px-[18px] pb-3">
        <Segmented<Scope> block value={scope} onChange={setChosen} options={[{ value: "contest", label: "Konkurs", disabled: !contest }, { value: "global", label: "Global" }]} />
        <SearchInput className="max-w-none! w-full" placeholder="Xabar qidirish" value={q} onChange={setQ} />
      </div>
      {list.error && !list.data ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : !list.data ? (
        <div className="p-4"><Skeleton active /></div>
      ) : (
        <ul className="m-0 list-none overflow-y-auto p-2 pt-0 md:max-h-[calc(100dvh-290px)]">
          {items.map((m) => (
            <li key={m.key}>
              <button type="button" onClick={() => setKey(m.key)} aria-current={m.key === key} className={cx("flex w-full items-center justify-between gap-2 rounded-[10px] border-0 px-3 py-2.5 text-left", m.key === key ? "bg-primary-soft font-semibold text-primary" : "bg-transparent text-content hover:bg-subtle")}>
                <span className="min-w-0 truncate">{m.title}</span>
                {overridden(m, scope) && <Badge tone="violet">o'zgartirilgan</Badge>}
              </button>
            </li>
          ))}
          {items.length === 0 && <EmptyState title="Topilmadi" />}
        </ul>
      )}
    </Panel>
  );
  const editor = item && <Editor key={`${scope}:${contestId}:${item.key}`} item={item} scope={scope} contestId={contestId} onBack={phone ? () => setKey(null) : undefined} />;

  if (phone) return <PageBody>{editor ?? picker}</PageBody>;
  return (
    <PageBody>
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
        {picker}
        {editor ?? (
          <Panel>
            <EmptyState title="Xabar tanlanmagan" text="Tahrirlash uchun ro'yxatdan xabarni tanlang. Konkursga xos matn global matndan ustun turadi." />
          </Panel>
        )}
      </div>
    </PageBody>
  );
}
