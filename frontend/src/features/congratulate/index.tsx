import { Button } from "antd";
import { Check, PartyPopper } from "lucide-react";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import type { Winner } from "@/shared/api/types";
import { displayName } from "@/shared/lib/format";
import { usePreferences } from "@/shared/lib/preferences";
import { getTelegram, openTelegram } from "@/shared/lib/telegram";

/**
 * Opens the winner's chat with the congratulation already typed; the admin presses send.
 * Without a username the chat is found by phone number. People can forbid that, so then
 * (and when the number is hidden from this admin) the bot sends a profile link with the text.
 */
export function useCongratulate(drawId: number, winner: Winner) {
  const done = usePreferences((s) => s.congratulated[drawId]?.includes(winner.participant_id) ?? false);
  const phone = /^\+\d{7,15}$/.test(winner.phone ?? "") ? winner.phone : null;
  const target = winner.username ?? phone;
  const mark = () => {
    const { congratulated, set } = usePreferences.getState();
    set({ congratulated: { ...congratulated, [drawId]: [...new Set([...(congratulated[drawId] ?? []), winner.participant_id])] } });
  };
  const bot = useAction(() => api.post<{ detail: string }>(`/participants/${winner.participant_id}/contact`, { text: winner.congrats_text }), {
    success: (r) => r.detail,
    refresh: false,
    onSuccess: () => {
      mark();
      setTimeout(() => getTelegram()?.close?.(), 900); // back to the chat where the link is
    },
  });
  const byBot = () => bot.mutate(undefined);
  const open = () => {
    if (!target) return byBot();
    mark();
    openTelegram(`${target}?text=${encodeURIComponent(winner.congrats_text)}`);
  };
  return { open, byBot, done, pending: bot.isPending, unsure: done && !winner.username && phone !== null };
}

export function CongratulateButton({ drawId, winner }: { drawId: number; winner: Winner }) {
  const { open, byBot, done, pending, unsure } = useCongratulate(drawId, winner);
  return (
    <>
      <Button type={done ? "default" : "primary"} block loading={pending} icon={done ? <Check size={16} /> : <PartyPopper size={16} />} aria-label={`${displayName(winner)}: tabriklash`} onClick={open}>
        {done ? "Yana tabriklash" : "Tabriklash"}
      </Button>
      {unsure && (
        <Button type="link" size="small" block className="mt-1" onClick={byBot}>
          Chat ochilmadimi? Bot orqali
        </Button>
      )}
    </>
  );
}
