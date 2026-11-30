import { Button, Result } from "antd";
import { lazy, Suspense, type ComponentType, type ReactNode } from "react";
import { createBrowserRouter, Link, Navigate, useRouteError } from "react-router";
import { MainLayout } from "@/app/layouts/MainLayout";
import { useCan, useSession } from "@/entities/session";
import { errorText } from "@/shared/api/query";
import { getTelegram } from "@/shared/lib/telegram";
import { ErrorState, Loading } from "@/shared/ui";
import { findMenu } from "./menu";

const page = (load: () => Promise<{ default: ComponentType }>) => {
  const Page = lazy(load);
  return (
    <Suspense fallback={<Loading />}>
      <Page />
    </Suspense>
  );
};

function Protected({ children }: { children: ReactNode }) {
  const { admin, loading, unavailable, restore } = useSession();
  if (loading) return <Loading />;
  if (unavailable) return <ErrorState error="Server bilan aloqa yo'q" onRetry={() => void restore()} />;
  if (!admin) return <Navigate to={getTelegram() ? "/webapp" : "/login"} replace />;
  return children;
}

function Guard({ path, children }: { path: string; children: ReactNode }) {
  const can = useCan();
  const perm = findMenu(path)?.item.perm;
  if (perm && !can(perm)) return <Result status="403" title="Ruxsat yo'q" subTitle="Bu bo'lim uchun huquqingiz yetarli emas." />;
  return children;
}

function RouteError() {
  return <Result status="error" title="Sahifada xatolik" subTitle={errorText(useRouteError())} extra={<Button type="primary" onClick={() => window.location.assign("/")}>Bosh sahifa</Button>} />;
}

const pages: [path: string, load: () => Promise<{ default: ComponentType }>][] = [
  ["/", () => import("@/pages/Dashboard")],
  ["/statistics", () => import("@/pages/Statistics")],
  ["/contests", () => import("@/pages/Contests")],
  ["/channels", () => import("@/pages/Channels")],
  ["/messages", () => import("@/pages/Messages")],
  ["/winners", () => import("@/pages/Winners")],
  ["/participants", () => import("@/pages/Participants")],
  ["/referrals", () => import("@/pages/Referrals")],
  ["/admins", () => import("@/pages/Admins")],
  ["/logs", () => import("@/pages/Logs")],
  ["/settings", () => import("@/pages/Settings")],
];

export const router = createBrowserRouter([
  { path: "/login", element: page(() => import("@/pages/Login")), errorElement: <RouteError /> },
  { path: "/webapp/*", element: page(() => import("@/pages/WebApp")), errorElement: <RouteError /> },
  {
    element: (
      <Protected>
        <MainLayout />
      </Protected>
    ),
    errorElement: <RouteError />,
    children: [
      ...pages.map(([path, load]) => ({ path, element: <Guard path={path}>{page(load)}</Guard>, errorElement: <RouteError /> })),
      { path: "*", element: <Result status="404" title="Sahifa topilmadi" extra={<Link to="/"><Button type="primary">Bosh sahifa</Button></Link>} /> },
    ],
  },
]);
