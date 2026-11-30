import { QueryClient, useMutation, useQuery, useQueryClient, type UseQueryOptions } from "@tanstack/react-query";
import { App } from "antd";
import { api, ApiError, type Query } from "./client";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    },
  },
});

type Options<T> = Omit<UseQueryOptions<T, Error>, "queryKey">;

/** GET as a query. While filters or the page change, the previous rows of the same list stay visible. */
export function useGet<T>(path: string | null, query?: Query, options?: Options<T>) {
  return useQuery<T, Error>({
    queryKey: [path, query ?? null],
    queryFn: () => api.get<T>(path!, query),
    enabled: path !== null,
    placeholderData: (previous, previousQuery) => (previousQuery?.queryKey[0] === path ? (previous as never) : undefined),
    ...options,
  });
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Write action: shows the result and refreshes everything on screen. */
export function useAction<V, R = unknown>(
  run: (input: V) => Promise<R>,
  options: { success?: string | ((result: R, input: V) => string); onSuccess?: (result: R, input: V) => void; refresh?: boolean } = {},
) {
  const client = useQueryClient();
  const { message } = App.useApp();
  return useMutation<R, Error, V>({
    mutationFn: run,
    onSuccess: (result, input) => {
      const text = typeof options.success === "function" ? options.success(result, input) : options.success;
      if (text) void message.success(text);
      if (options.refresh !== false) void client.invalidateQueries();
      options.onSuccess?.(result, input);
    },
    onError: (e) => void message.error(errorText(e), 5),
  });
}
