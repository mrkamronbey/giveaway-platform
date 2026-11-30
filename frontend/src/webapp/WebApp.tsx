/**
 * Telegram Web App entry (/webapp). Opened from the bot's /start message for admins.
 * Authentication: Telegram initData → verified on the backend (HMAC + auth_date)
 * → Telegram user ID must belong to an active admin → JWT. Then the full panel opens.
 */
import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { Loading } from "../components/ui";
import { useAuth, useTheme } from "../context/app";
import { getTelegram } from "../lib/telegram";

export default function WebApp() {
  const { admin, loading, loginWithTelegram } = useAuth();
  const { theme, toggle } = useTheme();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const tg = getTelegram();
    if (!tg) return;
    tg.ready();
    tg.expand();
    if (tg.isVersionAtLeast?.("7.7")) tg.disableVerticalSwipes?.(); // scrolling must not close the panel
    if (tg.colorScheme && tg.colorScheme !== theme) toggle();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (loading || admin) return;
    const tg = getTelegram();
    if (!tg) {
      setError("Bu sahifa faqat Telegram ichida ochiladi: botga /start yuboring.");
      return;
    }
    loginWithTelegram(tg.initData).catch((e: unknown) => setError(e instanceof Error ? e.message : "Kirish rad etildi"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, admin]);

  if (admin) return <Navigate to="/" replace />;
  if (!error) return <Loading />;
  return (
    <div className="flex min-h-screen flex-col items-center justify-center p-6 text-center">
      <ShieldAlert className="mb-3 h-10 w-10 text-red-500" />
      <p className="font-semibold">Kirish mumkin emas</p>
      <p className="mt-1 max-w-xs text-sm text-slate-500">{error}</p>
      <p className="mt-3 max-w-xs text-xs text-slate-500">Oynani yopib, botdagi tugma orqali qayta oching.</p>
    </div>
  );
}
