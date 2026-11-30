import { useEffect } from "react";
import { RouterProvider } from "react-router";
import { useSession } from "@/entities/session";
import { getTelegram } from "@/shared/lib/telegram";
import { Providers } from "./providers";
import { router } from "./router";

export function App() {
  const restore = useSession((s) => s.restore);
  useEffect(() => {
    void restore();
    const tg = getTelegram();
    if (!tg) return;
    tg.ready();
    tg.expand();
    if (tg.isVersionAtLeast?.("7.7")) tg.disableVerticalSwipes?.(); // scrolling must not close the panel
  }, [restore]);
  return (
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  );
}
