import { useCallback } from "react";
import { useSession } from "@/entities/session";
import { useGet } from "@/shared/api/query";
import type { Contest, Page } from "@/shared/api/types";
import { usePreferences } from "@/shared/lib/preferences";

export function useContests() {
  const admin = useSession((s) => s.admin);
  const selectedId = usePreferences((s) => s.contestId);
  const { data, isLoading, error, refetch } = useGet<Page<Contest>>(admin ? "/contests" : null, { page_size: 200 });
  const contests = data?.items ?? [];
  const contest = contests.find((c) => c.id === selectedId) ?? contests.find((c) => c.status === "ACTIVE") ?? contests[0] ?? null;
  const select = useCallback((id: number) => usePreferences.getState().set({ contestId: id }), []);
  return { contests, contest, select, loading: isLoading, error, refetch };
}
