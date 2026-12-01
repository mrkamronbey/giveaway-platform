import { App, Button, Modal, Skeleton } from "antd";
import { CheckCircle2, Download, FileText, Fingerprint, Play, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";
import { useCan } from "@/entities/session";
import { CongratulateButton } from "@/features/congratulate";
import { api, download } from "@/shared/api/client";
import { errorText, useAction, useGet } from "@/shared/api/query";
import type { Draw, Winner } from "@/shared/api/types";
import { displayName, fmtDate } from "@/shared/lib/format";
import { Avatar, Badge, cx, ErrorState } from "@/shared/ui";

const place = (n: number) => (n === 1 ? "bg-[#ffd666] text-[#614700]" : n === 2 ? "bg-[#dfe3ea] text-[#3f434a]" : n === 3 ? "bg-[#f3b27a] text-[#5c3100]" : "bg-subtle text-muted");

function Audit({ draw }: { draw: Draw }) {
  const { data, error, refetch } = useGet<{ valid: boolean }>(`/draws/${draw.id}/verify`);
  return (
    <div className="space-y-3">
      <p className="m-0">G'oliblar serverda kriptografik urug' va HMAC-SHA256 asosida tanlangan. Urug' va da'vogarlar ro'yxati saqlangan, natijani istalgan vaqtda qayta hisoblash mumkin.</p>
      <dl className="m-0 space-y-2 rounded-xl bg-subtle p-3 font-mono text-xs break-all">
        {[["Algoritm", draw.algorithm], ["Snapshot SHA-256", draw.snapshot_hash], ["Seed", draw.seed ?? "Natija tasdiqlangach ko'rinadi"]].map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted">{k}</dt>
            <dd className="m-0">{v}</dd>
          </div>
        ))}
      </dl>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <Skeleton active paragraph={{ rows: 1 }} />
      ) : (
        <p className={cx("m-0 rounded-xl p-3 font-semibold", data.valid ? "bg-green-soft text-green" : "bg-red-soft text-red")}>
          {data.valid ? "✓ Natija qayta hisoblandi va to'liq mos keldi" : "✗ Natija mos kelmadi!"}
        </p>
      )}
    </div>
  );
}

function Notified({ drawId, winner }: { drawId: number; winner: Winner }) {
  const can = useCan();
  const again = useAction(() => api.post<Draw>(`/draws/${drawId}/winners/${winner.participant_id}/notify`), { success: "Xabar navbatga qo'yildi" });
  if (winner.notify_status === "NONE") return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {winner.notify_status === "SENT" && <Badge tone="green">Bot xabar yubordi</Badge>}
      {winner.notify_status === "PENDING" && <Badge tone="amber" dot>Bot xabar yubormoqda</Badge>}
      {winner.notify_status === "FAILED" && (
        <>
          <Badge tone="red">Bot xabari yetib bormadi</Badge>
          {can("winners.draw") && <Button size="small" loading={again.isPending} onClick={() => again.mutate(undefined)}>Qayta yuborish</Button>}
        </>
      )}
      {winner.notify_error && <span className="text-xs break-words text-muted">{winner.notify_error}</span>}
    </div>
  );
}

export function Results({ draw, limit, opening, onReplay, onContinue }: { draw: Draw; limit: number; opening: boolean; onReplay: () => void; onContinue: () => void }) {
  const can = useCan();
  const { modal, message } = App.useApp();
  const [audit, setAudit] = useState(false);
  const more = draw.winners.length < limit;
  const confirm = useAction(() => api.post<Draw>(`/draws/${draw.id}/confirm`), { success: "Natija tasdiqlandi" });
  const save = (format: "csv" | "pdf") => void download(`/draws/${draw.id}/export`, { format }, `winners.${format}`).catch((e: unknown) => message.error(errorText(e)));
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {draw.status === "CONFIRMED" ? (
          <Badge tone="green"><CheckCircle2 size={13} /> Tasdiqlangan</Badge>
        ) : (
          <Badge tone="amber" dot>Tasdiqlanmagan</Badge>
        )}
        <span className="flex-1" />
        {can("winners.draw") && more && (
          <Button type="primary" icon={<Sparkles size={16} />} loading={opening} onClick={onContinue}>
            {draw.winners.length + 1}-g'olibni aniqlash
          </Button>
        )}
        {can("winners.draw") && draw.status !== "CONFIRMED" && (
          <Button type={more ? "default" : "primary"} icon={<ShieldCheck size={16} />} onClick={() => void modal.confirm({ title: "Natija yakuniy tasdiqlansinmi?", content: more ? `${limit} tadan ${draw.winners.length} ta g'olib aniqlangan. Tasdiqlansa, qolganini aniqlab bo'lmaydi.` : undefined, okText: "Tasdiqlash", onOk: () => confirm.mutateAsync(undefined).catch(() => undefined) })}>
            Tasdiqlash
          </Button>
        )}
        {can("export") && (
          <>
            <Button icon={<Download size={16} />} onClick={() => save("csv")}>CSV</Button>
            <Button icon={<FileText size={16} />} onClick={() => save("pdf")}>PDF</Button>
          </>
        )}
        <Button icon={<Play size={16} />} loading={opening} onClick={onReplay}>Qayta ko'rsatish</Button>
        <Button icon={<Fingerprint size={16} />} onClick={() => setAudit(true)}>Audit</Button>
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-3">
        {draw.winners.map((w) => (
          <div key={w.participant_id} className="rounded-2xl border border-border p-3.5">
            <div className="flex items-center gap-3">
              <span className={cx("flex size-8 shrink-0 items-center justify-center rounded-full font-bold", place(w.position))}>{w.position}</span>
              <Avatar src={w.avatar_url} name={displayName(w)} size={44} />
              <div className="min-w-0 flex-1">
                <p className="m-0 font-bold break-words text-heading">{displayName(w)}</p>
                <p className="m-0 truncate text-xs text-muted">{w.username ? `@${w.username} · ` : ""}ID {w.telegram_id}</p>
                {w.phone && <p className="m-0 text-xs text-muted">{w.phone}</p>}
              </div>
              <Badge tone="green">{w.valid_referrals} taklif</Badge>
            </div>
            <Notified drawId={draw.id} winner={w} />
            <div className="mt-3">
              <CongratulateButton drawId={draw.id} winner={w} />
            </div>
          </div>
        ))}
      </div>
      {draw.skipped.length > 0 && (
        <div className="mt-4 rounded-2xl bg-subtle p-3.5">
          <p className="m-0 font-semibold text-heading">O'tkazib yuborilganlar: {draw.skipped.length}</p>
          <p className="m-0 text-xs text-muted">Navbati kelganda bloklangan yoki majburiy kanaldan chiqqan edi.</p>
          <ul className="m-0 mt-2 list-none space-y-1 p-0 text-sm">
            {draw.skipped.map((s) => (
              <li key={s.participant_id} className="break-words">
                {s.full_name ?? `#${s.participant_id}`} {s.username ? `(@${s.username})` : s.telegram_id ? `(ID ${s.telegram_id})` : ""}: {s.reason === "blocked" ? "bloklangan" : "kanaldan chiqqan"}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="m-0 mt-4 text-xs text-muted">
        Tanlov #{draw.id} · {fmtDate(draw.drawn_at)} · da'vogarlar: {draw.eligible_count} · boshlagan: {draw.initiated_by ?? "—"}
      </p>
      <Modal open={audit} onCancel={() => setAudit(false)} footer={null} centered destroyOnHidden title="Tasodifiy tanlov auditi">
        <Audit draw={draw} />
      </Modal>
    </div>
  );
}
