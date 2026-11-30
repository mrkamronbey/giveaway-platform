/**
 * Telegram Web App entry (/webapp). Opened from the bot's /start message for admins.
 * Authentication: Telegram initData → verified on the backend (HMAC + auth_date)
 * → Telegram user ID must belong to an active admin → JWT.
 */
import { useEffect, useState } from "react";
import { Gift, ShieldAlert } from "lucide-react";
import WinnerSelection from "../components/WinnerSelection";
import { Loading, Select } from "../components/ui";
import { useAuth, useContest, useTheme } from "../context/app";

interface TelegramWebApp {
  initData: string;
  colorScheme?: "light" | "dark";
  ready: () => void;
  expand: () => void;
  setHeaderColor?: (c: string) => void;
}

function getTelegram(): TelegramWebApp | null {
  const w = window as unknown as { Telegram?: { WebApp?: TelegramWebApp } };
  return w.Telegram?.WebApp ?? null;
}

export default function WebApp() {
  const { admin, loading, loginWithTelegram } = useAuth();
  const { contests, contest, select } = useContest();
  const { theme, toggle } = useTheme();
  const [error, setError] = useState<string | null>(null);
  const [authing, setAuthing] = useState(false);

  useEffect(() => {
    const tg = getTelegram();
    tg?.ready();
    tg?.expand();
    tg?.setHeaderColor?.("#020617");
    if (tg?.colorScheme && tg.colorScheme !== theme) toggle();
    if (loading || admin) return;
    if (!tg?.initData) {
      setError("Bu sahifa faqat Telegram ichida ochiladi: botga /start yuboring.");
      return;
    }
    setAuthing(true);
    loginWithTelegram(tg.initData)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Kirish rad etildi"))
      .finally(() => setAuthing(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, admin]);

  if (error && !admin) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center p-6 text-center">
        <ShieldAlert className="mb-3 h-10 w-10 text-red-500" />
        <p className="font-semibold">Kirish mumkin emas</p>
        <p className="mt-1 max-w-xs text-sm text-slate-500">{error}</p>
      </div>
    );
  }
  if (loading || authing || !admin) return <Loading />;

  return (
    <div className="min-h-screen bg-slate-950 px-3 pb-10 pt-4 text-slate-100">
      <div className="mb-4 flex items-center gap-2">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-violet-600">
          <Gift className="h-4 w-4 text-white" />
        </div>
        <Select className="h-9 flex-1 border-white/10 bg-white/5 text-white" value={contest?.id ?? ""} onChange={(e) => select(Number(e.target.value))}>
          {contests.map((c) => (
            <option key={c.id} value={c.id} className="text-slate-900">
              {c.title}
            </option>
          ))}
        </Select>
      </div>
      {contest ? <WinnerSelection contestId={contest.id} compact /> : <p className="text-center text-sm text-slate-400">Konkurslar yo'q</p>}
    </div>
  );
}
