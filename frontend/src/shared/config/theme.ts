import { theme as antd, type ThemeConfig } from "antd";
import type { Theme } from "@/shared/lib/preferences";

const palette = {
  light: { primary: "#7653fc", bg: "#ffffff", shell: "#f3f4f6", subtle: "#f1f2f5", border: "#dfe1e6", text: "#3f434a", heading: "#0d0b14", muted: "#6e7480", head: "#f3f4f6" },
  dark: { primary: "#8b6dff", bg: "#17181f", shell: "#0f1015", subtle: "#20222b", border: "#2c2f3a", text: "#cfd2da", heading: "#f4f4f7", muted: "#969ca9", head: "#1d1f27" },
};

export function createTheme(mode: Theme): ThemeConfig {
  const c = palette[mode];
  return {
    algorithm: mode === "dark" ? antd.darkAlgorithm : antd.defaultAlgorithm,
    token: {
      fontFamily: "'Manrope Variable', system-ui, sans-serif",
      colorPrimary: c.primary,
      colorInfo: c.primary,
      colorSuccess: "#2fae60",
      colorWarning: "#e5a11a",
      colorError: "#e05252",
      borderRadius: 10,
      controlHeight: 36,
      colorBgContainer: c.bg,
      colorBgElevated: c.bg,
      colorBgLayout: c.shell,
      colorText: c.text,
      colorTextHeading: c.heading,
      colorTextSecondary: c.muted,
      colorBorder: c.border,
      colorBorderSecondary: c.border,
    },
    components: {
      Button: { fontWeight: 600, primaryShadow: "none", defaultShadow: "none", dangerShadow: "none" },
      Segmented: { trackPadding: 0, trackBg: c.subtle, itemSelectedBg: c.primary, itemSelectedColor: "#ffffff" },
      Table: { headerBg: c.head, headerColor: c.muted, headerSplitColor: "transparent", rowHoverBg: c.subtle, cellPaddingBlock: 10, cellPaddingInline: 14 },
      Modal: { titleFontSize: 17 },
      Splitter: { splitBarSize: 2, splitTriggerSize: 8 },
    },
  };
}
