import { Button } from "antd";
import { Link } from "react-router";
import { useContests } from "@/entities/contest";
import type { Contest } from "@/shared/api/types";
import { EmptyState, ErrorState, Loading } from "@/shared/ui";
import type { ReactNode } from "react";

/** Renders the page for the selected contest, or the reason there is none. */
export function WithContest({ children }: { children: (contest: Contest) => ReactNode }) {
  const { contest, loading, error, refetch } = useContests();
  if (contest) return children(contest);
  if (loading) return <Loading />;
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
  return (
    <EmptyState
      title="Hali konkurs yo'q"
      text="Avval konkurs yarating."
      action={
        <Link to="/contests">
          <Button type="primary">Konkurslar</Button>
        </Link>
      }
    />
  );
}
