import { create } from "zustand";
import { persist } from "zustand/middleware";
import { getTelegram } from "./telegram";

export type Theme = "light" | "dark";

interface Preferences {
  /** null = follow Telegram (light in an ordinary browser). */
  theme: Theme | null;
  siderCollapsed: boolean;
  siderWidth: number;
  contestId: number | null;
  /** Sounds of the winner draw. */
  sound: boolean;
  /** Draw id → winners whose chat was opened with the congratulation on this device. */
  congratulated: Record<number, number[]>;
  /** A show in progress: if the page is closed or reloaded, it goes on from the same place. */
  show: { contestId: number; replay: boolean; index: number; phase: "ready" | "reveal" | "list"; at: number } | null;
  set: (patch: Partial<Omit<Preferences, "set">>) => void;
}

export const usePreferences = create<Preferences>()(
  persist(
    (set) => ({ theme: null, siderCollapsed: false, siderWidth: 296, contestId: null, sound: true, congratulated: {}, show: null, set: (patch) => set(patch) }),
    { name: "preferences" },
  ),
);

export function useTheme(): Theme {
  const saved = usePreferences((s) => s.theme);
  return saved ?? getTelegram()?.colorScheme ?? "light";
}
