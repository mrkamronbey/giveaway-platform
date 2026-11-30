/**
 * Telegram Web App entry (/webapp), opened from the bot's /start message for admins.
 * initData is verified on the backend and its Telegram ID must belong to an active admin;
 * then the regular panel opens.
 */
import { Button, Result } from "antd";
import { useEffect, useState } from "react";
import { Navigate } from "react-router";
import { useSession } from "@/entities/session";
import { errorText } from "@/shared/api/query";
import { usePreferences } from "@/shared/lib/preferences";
import { getTelegram } from "@/shared/lib/telegram";
import { Loading } from "@/shared/ui";

export default function WebApp() {
  const { admin, loading, loginWithTelegram } = useSession();
  const [error, setError] = useState<string | null>(null);
  const tg = getTelegram();
  const initData = tg?.initData;

  useEffect(() => {
    if (loading || admin || !initData) return;
    loginWithTelegram(initData).catch((e: unknown) => setError(errorText(e)));
  }, [loading, admin, initData, loginWithTelegram]);

  // A draw that was on the screen when the app closed goes on from the same place.
  const show = usePreferences.getState().show;
  if (admin) return <Navigate to={show && Date.now() - show.at < 6 * 3600_000 ? "/winners" : "/"} replace />;
  if (!initData) return <Result status="403" title="Kirish mumkin emas" subTitle="Bu sahifa faqat Telegram ichida ochiladi: botga /start yuboring." />;
  if (!error) return <Loading />;
  return (
    <Result
      status="403"
      title="Kirish mumkin emas"
      subTitle={<>{error}<br />Oynani yopib, botdagi tugma orqali qayta oching.</>}
      extra={tg?.close && <Button type="primary" onClick={() => tg.close?.()}>Yopish</Button>}
    />
  );
}
