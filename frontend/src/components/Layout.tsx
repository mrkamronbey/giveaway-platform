import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import clsx from "clsx";
import {
  BarChart3, Gift, LayoutDashboard, LogOut, Megaphone, Menu, MessageSquareText, Moon, ScrollText, Settings, Share2, ShieldCheck, Sun, Trophy, Users, X,
} from "lucide-react";
import { useAuth, useContest, useTheme } from "../context/app";
import { getTelegram } from "../lib/telegram";
import { contestStatusLabel, contestStatusTone } from "../lib/format";
import { Badge } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  perm?: string;
}

const NAV: NavItem[] = [
  { to: "/", label: "Boshqaruv paneli", icon: <LayoutDashboard className="h-4 w-4" />, perm: "stats.read" },
  { to: "/contests", label: "Konkurslar", icon: <Gift className="h-4 w-4" />, perm: "contests.read" },
  { to: "/participants", label: "Ishtirokchilar", icon: <Users className="h-4 w-4" />, perm: "participants.read" },
  { to: "/referrals", label: "Referallar", icon: <Share2 className="h-4 w-4" />, perm: "referrals.read" },
  { to: "/channels", label: "Majburiy kanallar", icon: <Megaphone className="h-4 w-4" />, perm: "contests.read" },
  { to: "/winners", label: "G'olib aniqlash", icon: <Trophy className="h-4 w-4" />, perm: "winners.read" },
  { to: "/messages", label: "Bot xabarlari", icon: <MessageSquareText className="h-4 w-4" />, perm: "contests.read" },
  { to: "/statistics", label: "Statistika", icon: <BarChart3 className="h-4 w-4" />, perm: "stats.read" },
  { to: "/admins", label: "Adminlar", icon: <ShieldCheck className="h-4 w-4" />, perm: "admins.manage" },
  { to: "/settings", label: "Tizim sozlamalari", icon: <Settings className="h-4 w-4" /> },
  { to: "/logs", label: "Faoliyat jurnali", icon: <ScrollText className="h-4 w-4" />, perm: "logs.read" },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can, admin, logout } = useAuth();
  const tg = getTelegram(); // signing out there would just sign back in
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-violet-600 text-white shadow-lg shadow-brand-600/30">
          <Gift className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-bold leading-tight">Giveaway</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">Admin panel</p>
        </div>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              clsx(
                "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
                isActive
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100",
              )
            }
          >
            {n.icon}
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-slate-200 p-3 dark:border-slate-800">
        <div className="flex items-center justify-between rounded-lg px-2 py-2">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{admin?.full_name || admin?.username}</p>
            <p className="text-xs text-slate-500">{admin?.role_title}</p>
          </div>
          <button onClick={() => (tg?.close ? tg.close() : logout())} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-red-600 dark:hover:bg-slate-800" title={tg ? "Yopish" : "Chiqish"} aria-label={tg ? "Yopish" : "Chiqish"}>
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function ContestPicker() {
  const { contests, contest, select } = useContest();
  if (!contests.length) return <span className="text-sm text-slate-500">Konkurs yo'q</span>;
  return (
    <div className="flex min-w-0 items-center gap-2">
      <select
        value={contest?.id ?? ""}
        onChange={(e) => select(Number(e.target.value))}
        className="h-9 min-w-0 max-w-[55vw] truncate rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium dark:border-slate-700 dark:bg-slate-900 sm:max-w-xs"
        aria-label="Konkursni tanlash"
      >
        {contests.map((c) => (
          <option key={c.id} value={c.id}>
            #{c.id} · {c.title}
          </option>
        ))}
      </select>
      {contest && (
        <span className="hidden sm:inline">
          <Badge tone={contestStatusTone[contest.status]} dot>
            {contestStatusLabel[contest.status]}
          </Badge>
        </span>
      )}
    </div>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const location = useLocation();
  useEffect(() => {
    const tg = getTelegram();
    const color = theme === "dark" ? "#020617" : "#ffffff";
    tg?.setHeaderColor?.(color);
    tg?.setBackgroundColor?.(color);
  }, [theme]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80 lg:block">
        <Sidebar />
      </aside>
      <AnimatePresence>
        {open && (
          <>
            <motion.div className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)} />
            <motion.aside
              className="fixed inset-y-0 left-0 z-50 w-72 bg-white shadow-2xl dark:bg-slate-950 lg:hidden"
              initial={{ x: -300 }}
              animate={{ x: 0 }}
              exit={{ x: -300 }}
              transition={{ type: "spring", damping: 30, stiffness: 300 }}
            >
              <button className="absolute right-3 top-5 rounded-lg p-1" onClick={() => setOpen(false)} aria-label="Yopish">
                <X className="h-5 w-5" />
              </button>
              <Sidebar onNavigate={() => setOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>
      <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/70 px-4 backdrop-blur-xl dark:border-slate-800 dark:bg-slate-950/70 sm:px-6">
        <button className="rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" onClick={() => setOpen(true)} aria-label="Menyu">
          <Menu className="h-5 w-5" />
        </button>
        <ContestPicker />
        <div className="ml-auto">
          <button onClick={toggle} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" title="Mavzu">
            {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <motion.div key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
          <Outlet />
        </motion.div>
      </main>
    </div>
  );
}
