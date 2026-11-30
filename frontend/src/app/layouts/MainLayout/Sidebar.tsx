import { Dropdown, Tooltip } from "antd";
import { ChevronsUpDown, Gift, LogOut, Moon, PanelLeftClose, PanelLeftOpen, Settings, Sun, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, useNavigate } from "react-router";
import { MENU } from "@/app/router/menu";
import { useCan, useSession } from "@/entities/session";
import { usePreferences, useTheme } from "@/shared/lib/preferences";
import { getTelegram } from "@/shared/lib/telegram";
import { Avatar, cx } from "@/shared/ui";

export const RAIL_WIDTH = 64;

function Nav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const can = useCan();
  const box = useRef<HTMLElement>(null);
  const [edges, setEdges] = useState({ top: false, bottom: false });

  // Fade the edge behind which there is more menu, so the scroll is noticed.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const update = () => setEdges({ top: el.scrollTop > 2, bottom: el.scrollTop + el.clientHeight < el.scrollHeight - 2 });
    update();
    el.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      el.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, []);
  const mask = `linear-gradient(to bottom, ${edges.top ? "transparent" : "#000"}, #000 28px, #000 calc(100% - 28px), ${edges.bottom ? "transparent" : "#000"})`;

  return (
    <nav ref={box} aria-label="Bo'limlar" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 [scrollbar-width:none]" style={{ maskImage: mask }}>
      {MENU.map((group, index) => {
        const items = group.items.filter((i) => !i.perm || can(i.perm));
        if (!items.length) return null;
        return (
          <div key={group.title} className="mb-3">
            {collapsed ? (
              index > 0 && <div className="mx-3 mb-3 border-t border-border" />
            ) : (
              <p className="m-0 mb-1 px-3 text-[11px] font-semibold tracking-wide text-muted uppercase">{group.title}</p>
            )}
            {items.map(({ path, label, icon: Icon }) => (
              <Tooltip key={path} title={collapsed ? label : null} placement="right">
                <NavLink
                  to={path}
                  end
                  onClick={onNavigate}
                  aria-label={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    cx(
                      "mb-[3px] flex h-10 items-center gap-2.5 rounded-[10px] text-sm font-semibold no-underline transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-primary/50",
                      collapsed ? "justify-center" : "px-3",
                      isActive ? "bg-[#7653fc] text-white" : "text-content hover:bg-hover",
                    )
                  }
                >
                  <Icon size={18} strokeWidth={1.75} className="shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
              </Tooltip>
            ))}
          </div>
        );
      })}
    </nav>
  );
}

function UserCard({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const { admin, logout } = useSession();
  const theme = useTheme();
  const navigate = useNavigate();
  const tg = getTelegram(); // signing out there would just sign back in
  if (!admin) return null;
  const name = admin.full_name || admin.username;
  return (
    <Dropdown
      trigger={["click"]}
      placement="topLeft"
      menu={{
        items: [
          { key: "theme", icon: theme === "dark" ? <Sun size={16} /> : <Moon size={16} />, label: theme === "dark" ? "Yorug' mavzu" : "Qorong'i mavzu" },
          { key: "settings", icon: <Settings size={16} />, label: "Sozlamalar" },
          { type: "divider" },
          { key: "exit", danger: true, icon: <LogOut size={16} />, label: tg ? "Yopish" : "Chiqish" },
        ],
        onClick: ({ key }) => {
          if (key === "theme") usePreferences.getState().set({ theme: theme === "dark" ? "light" : "dark" });
          else if (key === "settings") {
            onNavigate?.();
            void navigate("/settings");
          } else if (tg?.close) tg.close();
          else logout();
        },
      }}
    >
      <button
        type="button"
        aria-label="Profil menyusi"
        className={cx("flex w-full items-center gap-3 rounded-xl border-0 bg-transparent p-2 text-left transition-colors hover:bg-hover", collapsed && "justify-center px-0")}
      >
        <Avatar name={name} size={40} />
        {!collapsed && (
          <>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-bold text-heading">{name}</span>
              <span className="block truncate text-xs text-muted">
                {admin.role_title} · v{__APP_VERSION__}
              </span>
            </span>
            <ChevronsUpDown size={16} className="shrink-0 text-muted" />
          </>
        )}
      </button>
    </Dropdown>
  );
}

export function Sidebar({ collapsed, locked, onToggle, onNavigate }: { collapsed: boolean; locked?: boolean; onToggle: () => void; onNavigate?: () => void }) {
  const Toggle = onNavigate ? X : collapsed ? PanelLeftOpen : PanelLeftClose;
  const label = onNavigate ? "Yopish" : collapsed ? "Menyuni yoyish" : "Menyuni yig'ish";
  return (
    <aside className="flex h-full flex-col">
      <div className={cx("group relative flex h-[72px] shrink-0 items-center gap-3", collapsed ? "justify-center" : "pr-2 pl-3")}>
        <span className={cx("flex size-10 shrink-0 items-center justify-center rounded-xl bg-[#7653fc] text-white", collapsed && !locked && "transition-opacity group-focus-within:opacity-0 group-hover:opacity-0")}>
          <Gift size={22} strokeWidth={1.75} />
        </span>
        {!collapsed && (
          <span className="min-w-0 flex-1 leading-tight">
            <span className="block truncate font-bold text-heading">Giveaway</span>
            <span className="block truncate text-xs text-muted">Konkurs boshqaruvi</span>
          </span>
        )}
        {!locked && (
          <button
            type="button"
            aria-label={label}
            title={label}
            onClick={(e) => {
              e.currentTarget.blur();
              onToggle();
            }}
            className={cx(
              "flex size-9 items-center justify-center rounded-[10px] border-0 bg-transparent p-0 text-muted transition hover:bg-hover hover:text-heading",
              collapsed && "absolute opacity-0 group-hover:opacity-100 focus-visible:opacity-100",
            )}
          >
            <Toggle size={20} strokeWidth={1.75} />
          </button>
        )}
      </div>
      <Nav collapsed={collapsed} onNavigate={onNavigate} />
      <div className="mx-1 shrink-0 border-t border-border py-2">
        <UserCard collapsed={collapsed} onNavigate={onNavigate} />
      </div>
    </aside>
  );
}
