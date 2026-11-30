import { App, Button, Drawer, Input, Skeleton } from "antd";
import { Ban, Copy, ShieldCheck } from "lucide-react";
import { useCan } from "@/entities/session";
import { SendMessage } from "@/features/send-message";
import { api } from "@/shared/api/client";
import { useAction, useGet } from "@/shared/api/query";
import type { MiniParticipant, Participant, ReferralStatus } from "@/shared/api/types";
import { displayName, fmtDate, participantStatusLabel, referralStatusLabel, referralStatusTone } from "@/shared/lib/format";
import { Avatar, Badge, ErrorState, Person } from "@/shared/ui";

interface Detail {
  participant: Participant;
  invited_by: (MiniParticipant & { referral_status: ReferralStatus }) | null;
  invited: (MiniParticipant & { referral_id: number; status: ReferralStatus; created_at: string })[];
}

export function ParticipantStatus({ p }: { p: Participant }) {
  const [label, tone] = participantStatusLabel[p.status] ?? [p.status, "gray" as const];
  return (
    <span className="inline-flex flex-wrap gap-1">
      <Badge tone={tone} dot>{label}</Badge>
      {p.is_eligible && <Badge tone="violet">Da'vogar</Badge>}
    </span>
  );
}

function Body({ id, tz }: { id: number; tz: string }) {
  const can = useCan();
  const { message, modal } = App.useApp();
  const { data, error, refetch } = useGet<Detail>(`/participants/${id}`);
  const block = useAction((v: { blocked: boolean; reason: string | null }) => api.post(`/participants/${id}/block`, v), {
    success: (_, v) => (v.blocked ? "Bloklandi" : "Blokdan chiqarildi"),
  });
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <Skeleton active avatar paragraph={{ rows: 10 }} />;
  const p = data.participant;
  const name = displayName(p);

  const toggleBlock = () => {
    if (p.is_blocked) return block.mutate({ blocked: false, reason: null });
    let reason = "Qoidabuzarlik";
    void modal.confirm({
      title: `${name} bloklansinmi?`,
      content: <Input defaultValue={reason} maxLength={255} aria-label="Bloklash sababi" placeholder="Sababi" onChange={(e) => (reason = e.target.value)} />,
      okText: "Bloklash",
      okButtonProps: { danger: true },
      onOk: () => block.mutateAsync({ blocked: true, reason: reason.trim() || null }).catch(() => undefined),
    });
  };

  const facts: [string, React.ReactNode][] = [
    ["Telegram ismi", [p.first_name, p.last_name].filter(Boolean).join(" ") || "—"],
    ["Telefon", p.phone ?? "—"],
    ["Ro'yxatdan o'tgan", fmtDate(p.registered_at, tz)],
    ["Obuna", p.is_subscribed ? "Ha" : "Yo'q"],
    ["Oxirgi tekshiruv", fmtDate(p.subscription_checked_at, tz)],
    ["Blok sababi", p.blocked_reason ?? "—"],
  ];
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-4">
        <Avatar src={p.avatar_url} name={name} size={64} />
        <div className="min-w-0 flex-1">
          <p className="m-0 text-lg font-bold break-words text-heading">{name}</p>
          <p className="m-0 mb-1.5 text-muted">
            {p.username ? `@${p.username} · ` : ""}ID {p.telegram_id}
          </p>
          <ParticipantStatus p={p} />
        </div>
      </div>
      <div className="flex gap-2">
        <div className="flex-1">
          <SendMessage id={p.id} username={p.username} name={name} block />
        </div>
        {can("participants.write") && (
          <Button danger={!p.is_blocked} loading={block.isPending} icon={p.is_blocked ? <ShieldCheck size={16} /> : <Ban size={16} />} onClick={toggleBlock}>
            {p.is_blocked ? "Blokdan chiqarish" : "Bloklash"}
          </Button>
        )}
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        {[["Jami", p.total_invited], ["Haqiqiy", p.valid_referrals], ["Bekor", p.invalid_referrals]].map(([label, value]) => (
          <div key={label} className="rounded-xl bg-subtle py-2.5">
            <p className="m-0 text-xl font-bold text-heading tabular-nums">{value}</p>
            <p className="m-0 text-xs text-muted">{label}</p>
          </div>
        ))}
      </div>
      <dl className="m-0 divide-y divide-divider">
        {facts.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{k}</dt>
            <dd className="m-0 text-right font-semibold break-words text-heading">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="flex items-center gap-2 rounded-xl bg-subtle py-1.5 pr-1.5 pl-3">
        <code className="min-w-0 flex-1 truncate text-xs">{p.referral_link}</code>
        <Button
          size="small"
          type="text"
          aria-label="Havoladan nusxa olish"
          icon={<Copy size={15} />}
          onClick={() => void navigator.clipboard.writeText(p.referral_link).then(() => message.success("Nusxalandi"), () => message.error("Nusxalab bo'lmadi"))}
        />
      </div>
      {data.invited_by && (
        <div>
          <p className="m-0 mb-2 font-bold text-heading">Taklif qilgan</p>
          <div className="flex items-center justify-between gap-3">
            <Person name={displayName(data.invited_by)} sub={data.invited_by.username ? `@${data.invited_by.username}` : data.invited_by.telegram_id} src={data.invited_by.avatar_url} />
            <Badge tone={referralStatusTone[data.invited_by.referral_status]}>{referralStatusLabel[data.invited_by.referral_status]}</Badge>
          </div>
        </div>
      )}
      <div>
        <p className="m-0 mb-1 font-bold text-heading">Taklif qilgan do'stlari ({data.invited.length})</p>
        {data.invited.length === 0 && <p className="m-0 text-muted">Hali yo'q</p>}
        <ul className="m-0 list-none divide-y divide-divider p-0">
          {data.invited.map((i) => (
            <li key={i.referral_id} className="flex items-center justify-between gap-3 py-2">
              <Person name={displayName(i)} sub={fmtDate(i.created_at, tz)} src={i.avatar_url} size={32} />
              <Badge tone={referralStatusTone[i.status]}>{referralStatusLabel[i.status]}</Badge>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export function ParticipantDrawer({ id, tz, onClose }: { id: number | null; tz: string; onClose: () => void }) {
  return (
    <Drawer open={id !== null} onClose={onClose} size={460} title="Ishtirokchi" destroyOnHidden styles={{ wrapper: { maxWidth: "100vw" } }}>
      {id !== null && <Body key={id} id={id} tz={tz} />}
    </Drawer>
  );
}
