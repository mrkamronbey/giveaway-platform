import { Button } from "antd";
import { MessageCircle } from "lucide-react";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import { getTelegram } from "@/shared/lib/telegram";

/** Opens the participant's Telegram profile. Without a username the bot sends the admin a profile link. */
export function SendMessage({ id, username, name, block }: { id: number; username: string | null; name: string; block?: boolean }) {
  const byBot = useAction((pid: number) => api.post<{ detail: string }>(`/participants/${pid}/contact`), {
    success: (r) => r.detail,
    refresh: false,
    onSuccess: () => setTimeout(() => getTelegram()?.close?.(), 900), // back to the chat where the link is
  });
  return (
    <Button
      type="primary"
      size={block ? "middle" : "small"}
      block={block}
      loading={byBot.isPending}
      icon={<MessageCircle size={15} />}
      aria-label={`${name}: xabar yozish`}
      onClick={(e) => {
        e.stopPropagation();
        if (!username) return byBot.mutate(id);
        const url = `https://t.me/${username}`;
        const tg = getTelegram();
        if (tg?.openTelegramLink) tg.openTelegramLink(url);
        else window.open(url, "_blank", "noopener");
      }}
    >
      Xabar yozish
    </Button>
  );
}
