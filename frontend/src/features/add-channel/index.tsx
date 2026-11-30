import { Button, Input } from "antd";
import { Plus, Send } from "lucide-react";
import { useState } from "react";
import { api } from "@/shared/api/client";
import { useAction, useGet } from "@/shared/api/query";
import type { Channel } from "@/shared/api/types";
import { getTelegram } from "@/shared/lib/telegram";
import { Panel } from "@/shared/ui";

export function AddChannel({ contestId }: { contestId: number }) {
  const [ref, setRef] = useState("");
  const link = useGet<{ url: string }>(`/contests/${contestId}/channels/bot-link`);
  const add = useAction((value: string) => api.post<Channel>(`/contests/${contestId}/channels/connect`, { ref: value }), {
    success: (c) => `${c.title} qo'shildi`,
    onSuccess: () => setRef(""),
  });
  const openBot = () => {
    const url = link.data?.url;
    if (!url) return;
    const tg = getTelegram();
    if (tg?.openTelegramLink) {
      tg.openTelegramLink(url);
      tg.close?.();
    } else window.open(url, "_blank", "noopener");
  };
  return (
    <Panel className="mb-4" title="Kanal qo'shish" subtitle="Nomi, ID va havolasini bot o'zi aniqlaydi">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <Button type="primary" size="large" icon={<Send size={17} />} onClick={openBot} disabled={!link.data}>
          Botda tanlash (eng oson)
        </Button>
        <span className="text-center text-muted">yoki</span>
        <form
          className="flex min-w-0 flex-1 flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (ref.trim().length >= 3) add.mutate(ref.trim());
          }}
        >
          <Input className="min-w-0 flex-[1_1_220px]" size="large" maxLength={200} placeholder="@kanal_nomi yoki t.me havola" aria-label="Kanal username yoki havolasi" value={ref} onChange={(e) => setRef(e.target.value)} />
          <Button size="large" htmlType="submit" icon={<Plus size={17} />} loading={add.isPending} disabled={ref.trim().length < 3}>
            Qo'shish
          </Button>
        </form>
      </div>
    </Panel>
  );
}
