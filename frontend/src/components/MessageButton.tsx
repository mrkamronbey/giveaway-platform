import { useState } from "react";
import { MessageCircle } from "lucide-react";
import { api } from "../api/client";
import { useToast } from "../context/app";
import { Button } from "./ui";

interface TelegramLinks {
  initData?: string;
  openTelegramLink?: (url: string) => void;
  close?: () => void;
}

/** Opens the participant's Telegram profile. Without a username the bot sends the admin a profile link. */
export default function MessageButton({ id, username, name, className }: { id: number; username: string | null; name: string; className?: string }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const open = async () => {
    const tg = (window as unknown as { Telegram?: { WebApp?: TelegramLinks } }).Telegram?.WebApp;
    const inTelegram = !!tg?.initData;
    if (username) {
      const url = `https://t.me/${username}`;
      if (inTelegram && tg?.openTelegramLink) tg.openTelegramLink(url);
      else window.open(url, "_blank", "noopener");
      return;
    }
    setBusy(true);
    try {
      const res = await api.post<{ detail: string }>(`/participants/${id}/contact`);
      toast.success(res.detail);
      if (inTelegram) setTimeout(() => tg?.close?.(), 900); // back to the chat where the link is
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Button
      size="sm"
      className={className}
      loading={busy}
      icon={<MessageCircle className="h-4 w-4" />}
      aria-label={`${name}: xabar yozish`}
      onClick={(e) => {
        e.stopPropagation();
        void open();
      }}
    >
      Xabar yozish
    </Button>
  );
}
