import { App, Button, Skeleton, Switch, Tooltip } from "antd";
import { ArrowDown, ArrowUp, ExternalLink, Megaphone, RefreshCw, Trash2 } from "lucide-react";
import { useCan } from "@/entities/session";
import { AddChannel } from "@/features/add-channel";
import { api } from "@/shared/api/client";
import { useAction, useGet } from "@/shared/api/query";
import type { Channel, Contest } from "@/shared/api/types";
import { Badge, EmptyState, ErrorState, PageBody, Panel } from "@/shared/ui";
import { WithContest } from "./NeedContest";

function Content({ contest }: { contest: Contest }) {
  const writable = useCan()("channels.write");
  const { modal, message } = App.useApp();
  const { data, error, refetch } = useGet<Channel[]>(`/contests/${contest.id}/channels`);
  const reorder = useAction((ids: number[]) => api.post(`/contests/${contest.id}/channels/reorder`, { ids }));
  const remove = useAction((id: number) => api.del(`/channels/${id}`), { success: "Olib tashlandi" });
  const toggle = useAction((v: { id: number; is_active: boolean }) => api.patch(`/channels/${v.id}`, { is_active: v.is_active }));
  const verify = useAction((id: number) => api.post<{ ok: boolean; error?: string }>(`/channels/${id}/verify`), {
    onSuccess: (r) => void (r.ok ? message.success("Bot kanalda administrator") : message.error(r.error ?? "Bot administrator emas")),
  });
  const move = (i: number, step: number) => {
    const ids = data!.map((c) => c.id);
    [ids[i], ids[i + step]] = [ids[i + step], ids[i]];
    reorder.mutate(ids);
  };
  return (
    <PageBody>
      {writable && <AddChannel contestId={contest.id} />}
      <Panel title={`Kanallar${data ? ` (${data.length})` : ""}`} subtitle="Ishtirokchilar shu kanallarga obuna bo'lishi shart">
        {error && !data ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : !data ? (
          <Skeleton active />
        ) : data.length === 0 ? (
          <EmptyState title="Kanal qo'shilmagan" text="Kanal bo'lmasa, obuna bosqichi o'tkazib yuboriladi." />
        ) : (
          <ul className="m-0 list-none divide-y divide-divider p-0">
            {data.map((c, i) => (
              <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft text-primary"><Megaphone size={18} strokeWidth={1.75} /></span>
                <div className="min-w-0 flex-[1_1_180px]">
                  <p className="m-0 truncate font-semibold text-heading">{c.title}</p>
                  <a href={c.invite_url} target="_blank" rel="noreferrer" className="inline-flex max-w-full items-center gap-1 truncate text-xs text-primary no-underline">
                    {c.username ? `@${c.username}` : "taklif havolasi"} <ExternalLink size={11} />
                  </a>
                </div>
                {c.bot_is_admin !== null && <Badge tone={c.bot_is_admin ? "green" : "red"} dot>{c.bot_is_admin ? "Bot admin" : "Bot admin emas"}</Badge>}
                {writable ? (
                  <div className="flex items-center gap-1">
                    <Tooltip title={c.is_active ? "Yoqilgan" : "O'chirilgan: tekshirilmaydi"}>
                      <Switch size="small" aria-label={`${c.title}: faol`} checked={c.is_active} loading={toggle.isPending && toggle.variables?.id === c.id} onChange={(v) => toggle.mutate({ id: c.id, is_active: v })} />
                    </Tooltip>
                    <Button type="text" aria-label="Yuqoriga" icon={<ArrowUp size={16} />} disabled={i === 0 || reorder.isPending} onClick={() => move(i, -1)} />
                    <Button type="text" aria-label="Pastga" icon={<ArrowDown size={16} />} disabled={i === data.length - 1 || reorder.isPending} onClick={() => move(i, 1)} />
                    <Tooltip title="Bot huquqini tekshirish">
                      <Button type="text" aria-label="Tekshirish" icon={<RefreshCw size={16} />} loading={verify.isPending && verify.variables === c.id} onClick={() => verify.mutate(c.id)} />
                    </Tooltip>
                    <Button
                      type="text"
                      danger
                      aria-label="Olib tashlash"
                      icon={<Trash2 size={16} />}
                      onClick={() => void modal.confirm({ title: `${c.title} olib tashlansinmi?`, okText: "Olib tashlash", okButtonProps: { danger: true }, onOk: () => remove.mutateAsync(c.id).catch(() => undefined) })}
                    />
                  </div>
                ) : (
                  <Badge tone={c.is_active ? "green" : "gray"}>{c.is_active ? "Faol" : "O'chirilgan"}</Badge>
                )}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </PageBody>
  );
}

export default function Channels() {
  return <WithContest>{(c) => <Content key={c.id} contest={c} />}</WithContest>;
}
