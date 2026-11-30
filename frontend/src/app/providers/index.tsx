import { StyleProvider } from "@ant-design/cssinjs";
import { QueryClientProvider } from "@tanstack/react-query";
import { App as AntdApp, ConfigProvider } from "antd";
import uz from "antd/locale/uz_UZ";
import dayjs from "dayjs";
import "dayjs/locale/uz-latn";
import { useLayoutEffect, useMemo, type ReactNode } from "react";
import { queryClient } from "@/shared/api/query";
import { createTheme } from "@/shared/config/theme";
import { useTheme } from "@/shared/lib/preferences";
import { getTelegram } from "@/shared/lib/telegram";

dayjs.locale("uz-latn");

export function Providers({ children }: { children: ReactNode }) {
  const mode = useTheme();
  const theme = useMemo(() => createTheme(mode), [mode]);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = mode;
    const shell = mode === "dark" ? "#0f1015" : "#f3f4f6";
    const tg = getTelegram();
    tg?.setHeaderColor?.(shell);
    tg?.setBackgroundColor?.(shell);
  }, [mode]);
  return (
    <QueryClientProvider client={queryClient}>
      <StyleProvider layer>
        <ConfigProvider theme={theme} locale={uz}>
          <AntdApp className="h-full">{children}</AntdApp>
        </ConfigProvider>
      </StyleProvider>
    </QueryClientProvider>
  );
}
