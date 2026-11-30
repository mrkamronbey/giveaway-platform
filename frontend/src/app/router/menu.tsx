import { BarChart3, Gift, LayoutDashboard, Megaphone, MessageSquareText, ScrollText, Settings, Share2, ShieldCheck, Trophy, Users, type LucideIcon } from "lucide-react";

export interface MenuItem {
  path: string;
  label: string;
  icon: LucideIcon;
  perm?: string;
}

export const MENU: { title: string; items: MenuItem[] }[] = [
  {
    title: "Ko'rsatkichlar",
    items: [
      { path: "/", label: "Boshqaruv paneli", icon: LayoutDashboard, perm: "stats.read" },
      { path: "/statistics", label: "Statistika", icon: BarChart3, perm: "stats.read" },
    ],
  },
  {
    title: "Konkurs",
    items: [
      { path: "/contests", label: "Konkurslar", icon: Gift, perm: "contests.read" },
      { path: "/channels", label: "Majburiy kanallar", icon: Megaphone, perm: "contests.read" },
      { path: "/messages", label: "Bot xabarlari", icon: MessageSquareText, perm: "contests.read" },
      { path: "/winners", label: "G'olib aniqlash", icon: Trophy, perm: "winners.read" },
    ],
  },
  {
    title: "Odamlar",
    items: [
      { path: "/participants", label: "Ishtirokchilar", icon: Users, perm: "participants.read" },
      { path: "/referrals", label: "Referallar", icon: Share2, perm: "referrals.read" },
    ],
  },
  {
    title: "Tizim",
    items: [
      { path: "/admins", label: "Adminlar", icon: ShieldCheck, perm: "admins.manage" },
      { path: "/logs", label: "Faoliyat jurnali", icon: ScrollText, perm: "logs.read" },
      { path: "/settings", label: "Sozlamalar", icon: Settings },
    ],
  },
];

export const findMenu = (pathname: string) => {
  for (const group of MENU) {
    const item = group.items.find((i) => i.path === pathname);
    if (item) return { group: group.title, item };
  }
  return null;
};
