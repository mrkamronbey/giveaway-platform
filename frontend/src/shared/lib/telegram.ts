/** Telegram Mini App bridge (telegram-web-app.js is loaded in index.html). */
export interface TelegramWebApp {
  initData: string;
  colorScheme?: "light" | "dark";
  ready: () => void;
  expand: () => void;
  close?: () => void;
  openTelegramLink?: (url: string) => void;
  setHeaderColor?: (color: string) => void;
  setBackgroundColor?: (color: string) => void;
  disableVerticalSwipes?: () => void;
  isVersionAtLeast?: (version: string) => boolean;
  isFullscreen?: boolean;
  requestFullscreen?: () => void;
  enableClosingConfirmation?: () => void;
  disableClosingConfirmation?: () => void;
  exitFullscreen?: () => void;
  BackButton?: { show: () => void; hide: () => void; onClick: (f: () => void) => void; offClick: (f: () => void) => void };
  HapticFeedback?: { impactOccurred: (style: "light" | "medium" | "heavy") => void; notificationOccurred: (type: "success") => void; selectionChanged: () => void };
}

/** The Mini App, or null in an ordinary browser (the script loads there too, without initData). */
export function getTelegram(): TelegramWebApp | null {
  const tg = (window as unknown as { Telegram?: { WebApp?: TelegramWebApp } }).Telegram?.WebApp;
  return tg?.initData ? tg : null;
}

/** Opens a t.me link inside Telegram; an ordinary browser gets a small window, so the panel stays in sight. */
export function openTelegram(path: string) {
  const url = `https://t.me/${path}`;
  const tg = getTelegram();
  if (tg?.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank", "noopener,width=520,height=760");
}

/** Must be called from a click. Returns the way back. Where it is unsupported (iPhone browsers) nothing happens. */
export function enterFullscreen(): () => void {
  const tg = getTelegram();
  if (tg) {
    if (!tg.isVersionAtLeast?.("8.0") || tg.isFullscreen) return () => undefined;
    tg.requestFullscreen?.();
    return () => tg.exitFullscreen?.();
  }
  if (document.fullscreenElement) return () => undefined;
  void document.documentElement.requestFullscreen?.().catch(() => undefined);
  return () => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  };
}
