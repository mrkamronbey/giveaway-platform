import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { AuthProvider, ContestProvider, ThemeProvider, ToastProvider, useAuth } from "./context/app";
import { getTelegram } from "./lib/telegram";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Contests = lazy(() => import("./pages/Contests"));
const Participants = lazy(() => import("./pages/Participants"));
const Referrals = lazy(() => import("./pages/Referrals"));
const Channels = lazy(() => import("./pages/Channels"));
const Winners = lazy(() => import("./pages/Winners"));
const Messages = lazy(() => import("./pages/Messages"));
const Statistics = lazy(() => import("./pages/Statistics"));
const Admins = lazy(() => import("./pages/Admins"));
const Settings = lazy(() => import("./pages/Settings"));
const Logs = lazy(() => import("./pages/Logs"));
const WebApp = lazy(() => import("./webapp/WebApp"));

function Protected({ children }: { children: ReactNode }) {
  const { admin, loading } = useAuth();
  if (loading) return <Loading />;
  if (!admin) return <Navigate to={getTelegram() ? "/webapp" : "/login"} replace />;
  return <>{children}</>;
}

function Guard({ perm, children }: { perm?: string; children: ReactNode }) {
  const { can } = useAuth();
  if (perm && !can(perm)) return <p className="py-20 text-center text-sm text-slate-500">Bu bo'lim uchun ruxsatingiz yo'q.</p>;
  return <>{children}</>;
}

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <ContestProvider>
            <BrowserRouter>
              <Suspense fallback={<Loading />}>
                <Routes>
                  <Route path="/login" element={<Login />} />
                  <Route path="/webapp/*" element={<WebApp />} />
                  <Route
                    element={
                      <Protected>
                        <Layout />
                      </Protected>
                    }
                  >
                    <Route index element={<Guard perm="stats.read"><Dashboard /></Guard>} />
                    <Route path="contests" element={<Guard perm="contests.read"><Contests /></Guard>} />
                    <Route path="participants" element={<Guard perm="participants.read"><Participants /></Guard>} />
                    <Route path="referrals" element={<Guard perm="referrals.read"><Referrals /></Guard>} />
                    <Route path="channels" element={<Guard perm="contests.read"><Channels /></Guard>} />
                    <Route path="winners" element={<Guard perm="winners.read"><Winners /></Guard>} />
                    <Route path="messages" element={<Guard perm="contests.read"><Messages /></Guard>} />
                    <Route path="statistics" element={<Guard perm="stats.read"><Statistics /></Guard>} />
                    <Route path="admins" element={<Guard perm="admins.manage"><Admins /></Guard>} />
                    <Route path="settings" element={<Settings />} />
                    <Route path="logs" element={<Guard perm="logs.read"><Logs /></Guard>} />
                    <Route path="*" element={<Navigate to="/" replace />} />
                  </Route>
                </Routes>
              </Suspense>
            </BrowserRouter>
          </ContestProvider>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
