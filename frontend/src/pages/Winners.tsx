import { Segmented } from "antd";
import { BadgeCheck } from "lucide-react";
import { useState } from "react";
import { DrawStage } from "@/features/draw";
import { ParticipantDrawer, ParticipantStatus } from "@/features/participant-details";
import { SendMessage } from "@/features/send-message";
import { useGet } from "@/shared/api/query";
import type { Contest, Page, Participant } from "@/shared/api/types";
import { displayName } from "@/shared/lib/format";
import { useDebounced } from "@/shared/lib/hooks";
import { cx, DataTable, PageBody, Person, SearchInput, stop, Toolbar } from "@/shared/ui";
import { WithContest } from "./NeedContest";

function Leaderboard({ contest }: { contest: Contest }) {
  const [q, setQ] = useState("");
  const [eligible, setEligible] = useState("");
  const [paging, setPaging] = useState({ page: 1, pageSize: 25 });
  const [opened, setOpened] = useState<number | null>(null);
  const dq = useDebounced(q);
  const list = useGet<Page<Participant>>(`/contests/${contest.id}/leaderboard`, { q: dq.trim(), eligible, page: paging.page, page_size: paging.pageSize });
  const first = () => setPaging((p) => ({ ...p, page: 1 }));
  const rank = (p: Participant) => (list.data ? (list.data.page - 1) * list.data.page_size + list.data.items.indexOf(p) + 1 : 0);
  const place = (p: Participant) => <span className={cx("font-bold tabular-nums", rank(p) <= 3 ? "text-primary" : "text-faint")}>{rank(p)}</span>;
  return (
    <section className="mt-5">
      <h2 className="m-0 mb-3 text-[15px] font-bold text-heading">Ishtirokchilar{list.data ? ` (${list.data.total})` : ""}</h2>
      <Toolbar>
        <Segmented value={eligible} onChange={(v) => { setEligible(v); first(); }} options={[{ value: "", label: "Hammasi" }, { value: "true", label: "Da'vogarlar" }, { value: "false", label: "Da'vogar emas" }]} />
        <SearchInput placeholder="ID, @username yoki ism" value={q} onChange={(v) => { setQ(v); first(); }} />
      </Toolbar>
      <DataTable
        rows={list.data?.items}
        loading={list.isLoading}
        fetching={list.isPlaceholderData}
        error={list.error}
        onRetry={() => void list.refetch()}
        empty="Hech kim topilmadi"
        minWidth={760}
        onRow={(p) => setOpened(p.id)}
        paging={{ ...paging, total: list.data?.total ?? 0, onChange: (page, pageSize) => setPaging({ page: pageSize === paging.pageSize ? page : 1, pageSize }) }}
        columns={[
          { title: "#", width: 56, align: "center", render: (_, p) => place(p) },
          { title: "Ishtirokchi", render: (_, p) => <Person name={displayName(p)} sub={p.username ? `@${p.username}` : "username yo'q"} src={p.avatar_url} /> },
          { title: "Telegram ID", width: 130, render: (_, p) => <span className="tabular-nums">{p.telegram_id}</span> },
          { title: "Haqiqiy taklif", width: 120, align: "right", render: (_, p) => <b className="text-green">{p.valid_referrals}</b> },
          { title: "Holat", width: 200, render: (_, p) => <ParticipantStatus p={p} /> },
          { title: "", width: 150, align: "right", render: (_, p) => <span {...stop}><SendMessage id={p.id} username={p.username} name={displayName(p)} /></span> },
        ]}
        card={(p) => (
          <>
            <div className="mb-3 flex items-center gap-3">
              <span className="w-5 text-center">{place(p)}</span>
              <span className="min-w-0 flex-1">
                <Person name={displayName(p)} sub={<>{p.username ? `@${p.username}` : "username yo'q"}<br />ID: {p.telegram_id}</>} src={p.avatar_url} size={44} />
              </span>
              <b className="text-lg text-green tabular-nums">{p.valid_referrals}</b>
              {p.is_eligible && <BadgeCheck size={20} className="text-green" aria-label="Da'vogar" />}
            </div>
            <SendMessage id={p.id} username={p.username} name={displayName(p)} block />
          </>
        )}
      />
      <ParticipantDrawer id={opened} tz={contest.timezone} onClose={() => setOpened(null)} />
    </section>
  );
}

export default function Winners() {
  return (
    <WithContest>
      {(c) => (
        <PageBody key={c.id}>
          <DrawStage contestId={c.id} />
          <Leaderboard contest={c} />
        </PageBody>
      )}
    </WithContest>
  );
}
