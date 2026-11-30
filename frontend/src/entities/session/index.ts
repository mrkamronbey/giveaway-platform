import { create } from "zustand";
import { api, ApiError, getToken, setToken, setUnauthorizedHandler } from "@/shared/api/client";
import { queryClient } from "@/shared/api/query";
import type { Admin, TokenResponse } from "@/shared/api/types";

interface Session {
  admin: Admin | null;
  loading: boolean;
  /** The server could not be reached, so it is unknown whether the token is valid. */
  unavailable: boolean;
  restore: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  loginWithTelegram: (initData: string) => Promise<void>;
  logout: () => void;
}

export const useSession = create<Session>()((set) => {
  const accept = (res: TokenResponse) => {
    setToken(res.access_token);
    set({ admin: res.admin, loading: false, unavailable: false });
  };
  return {
    admin: null,
    loading: true,
    unavailable: false,
    restore: async () => {
      if (!getToken()) return set({ loading: false, unavailable: false });
      set({ loading: true, unavailable: false });
      try {
        set({ admin: await api.get<Admin>("/auth/me"), loading: false });
      } catch (e) {
        if (e instanceof ApiError && e.status < 500 && e.status !== 429) {
          setToken(null);
          set({ loading: false });
        } else set({ loading: false, unavailable: true });
      }
    },
    login: async (username, password) => accept(await api.post<TokenResponse>("/auth/login", { username, password })),
    loginWithTelegram: async (initData) => accept(await api.post<TokenResponse>("/auth/telegram-webapp", { init_data: initData })),
    logout: () => {
      setToken(null);
      queryClient.clear();
      set({ admin: null });
    },
  };
});

setUnauthorizedHandler(() => useSession.getState().logout());

export function useCan(): (permission: string) => boolean {
  const permissions = useSession((s) => s.admin?.permissions);
  return (permission) => !!permissions?.includes(permission);
}
