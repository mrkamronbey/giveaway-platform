import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, AlertTriangle, X } from "lucide-react";
import { api, getToken, setToken, setUnauthorizedHandler } from "../api/client";
import type { Admin, Contest, Page, TokenResponse } from "../api/types";

/* ------------------------------------------------------------------ theme */

type Theme = "light" | "dark";
const ThemeCtx = createContext<{ theme: Theme; toggle: () => void }>({ theme: "light", toggle: () => {} });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.classList.contains("dark") ? "dark" : "light"));
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("theme", theme);
    } catch {
      /* ignore */
    }
  }, [theme]);
  const toggle = useCallback(() => setTheme((t) => (t === "dark" ? "light" : "dark")), []);
  return <ThemeCtx.Provider value={{ theme, toggle }}>{children}</ThemeCtx.Provider>;
}
export const useTheme = () => useContext(ThemeCtx);

/* ------------------------------------------------------------------ toast */

interface ToastItem {
  id: number;
  kind: "success" | "error";
  text: string;
}
const ToastCtx = createContext<{ success: (t: string) => void; error: (t: unknown) => void }>({ success: () => {}, error: () => {} });

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const push = useCallback((kind: ToastItem["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setItems((s) => [...s, { id, kind, text }]);
    setTimeout(() => setItems((s) => s.filter((i) => i.id !== id)), 4500);
  }, []);
  const value = useMemo(
    () => ({
      success: (t: string) => push("success", t),
      error: (e: unknown) => push("error", e instanceof Error ? e.message : String(e)),
    }),
    [push],
  );
  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2">
        <AnimatePresence>
          {items.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, x: 40 }}
              className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3 text-sm shadow-soft backdrop-blur ${
                t.kind === "success"
                  ? "border-emerald-200 bg-emerald-50/95 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/90 dark:text-emerald-100"
                  : "border-red-200 bg-red-50/95 text-red-900 dark:border-red-800 dark:bg-red-950/90 dark:text-red-100"
              }`}
            >
              {t.kind === "success" ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />}
              <span className="flex-1">{t.text}</span>
              <button onClick={() => setItems((s) => s.filter((i) => i.id !== t.id))} aria-label="Yopish">
                <X className="h-4 w-4 opacity-60" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

/* ------------------------------------------------------------------- auth */

interface AuthState {
  admin: Admin | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  loginWithTelegram: (initData: string) => Promise<void>;
  logout: () => void;
  can: (perm: string) => boolean;
}
const AuthCtx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [admin, setAdmin] = useState<Admin | null>(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setToken(null);
    setAdmin(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    if (!getToken()) {
      setLoading(false);
      return;
    }
    api
      .get<Admin>("/auth/me")
      .then(setAdmin)
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, [logout]);

  const apply = (res: TokenResponse) => {
    setToken(res.access_token);
    setAdmin(res.admin);
  };

  const value: AuthState = {
    admin,
    loading,
    logout,
    login: async (username, password) => apply(await api.post<TokenResponse>("/auth/login", { username, password })),
    loginWithTelegram: async (initData) => apply(await api.post<TokenResponse>("/auth/telegram-webapp", { init_data: initData })),
    can: (perm) => !!admin && admin.permissions.includes(perm),
  };
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("AuthProvider missing");
  return ctx;
}

/* -------------------------------------------------------- selected contest */

interface ContestState {
  contests: Contest[];
  contest: Contest | null;
  select: (id: number) => void;
  reload: () => Promise<void>;
  loading: boolean;
}
const ContestCtx = createContext<ContestState | null>(null);

export function ContestProvider({ children }: { children: ReactNode }) {
  const { admin } = useAuth();
  const [contests, setContests] = useState<Contest[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(() => {
    try {
      const v = localStorage.getItem("contest_id");
      return v ? Number(v) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(false);

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<Page<Contest>>("/contests", { page_size: 200 });
      setContests(res.items);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (admin) void reload().catch(() => undefined);
  }, [admin, reload]);

  const contest = useMemo(() => {
    if (!contests.length) return null;
    const preferred = contests.find((c) => c.id === selectedId);
    if (preferred) return preferred;
    return contests.find((c) => c.status === "ACTIVE") ?? contests[0];
  }, [contests, selectedId]);

  const select = useCallback((id: number) => {
    setSelectedId(id);
    try {
      localStorage.setItem("contest_id", String(id));
    } catch {
      /* ignore */
    }
  }, []);

  return <ContestCtx.Provider value={{ contests, contest, select, reload, loading }}>{children}</ContestCtx.Provider>;
}

export function useContest(): ContestState {
  const ctx = useContext(ContestCtx);
  if (!ctx) throw new Error("ContestProvider missing");
  return ctx;
}

/* ------------------------------------------------------------- data hook */

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): { data: T | null; loading: boolean; error: string | null; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    fn()
      .then((d) => alive && setData(d))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, loading, error, reload: () => setTick((t) => t + 1) };
}
