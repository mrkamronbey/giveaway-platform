import { Drawer, Splitter } from "antd";
import { useEffect, useRef, useState } from "react";
import { Outlet, useLocation } from "react-router";
import { useNarrow, usePhone } from "@/shared/lib/hooks";
import { usePreferences } from "@/shared/lib/preferences";
import { Header } from "./Header";
import { RAIL_WIDTH, Sidebar } from "./Sidebar";

const MIN = 232;
const MAX = 380;
const COLLAPSE_AT = 160;
const clamp = (w: number) => Math.min(Math.max(w, MIN), MAX);

function Content({ onMenu }: { onMenu?: () => void }) {
  const { pathname } = useLocation();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.scrollTo(0, 0);
  }, [pathname]);
  return (
    <main className="flex h-full min-w-0 flex-col overflow-hidden rounded-[18px] bg-bg shadow-[0_1px_3px_rgb(15_23_42/6%)] md:rounded-[22px]">
      <Header onMenu={onMenu} />
      <div ref={box} className="min-h-0 flex-1 overflow-auto overscroll-contain">
        <Outlet />
      </div>
    </main>
  );
}

/**
 * The sidebar sits on the shell background; the page lives in one rounded card with its own header.
 * Desktop: resizable sidebar. Tablet: icon rail. Phone: drawer.
 */
export function MainLayout() {
  const { siderCollapsed, siderWidth, set } = usePreferences();
  const phone = usePhone();
  const narrow = useNarrow();
  const [open, setOpen] = useState(false);
  const [drag, setDrag] = useState<number | null>(null);

  if (phone) {
    return (
      <div className="app-height box-border p-1.5">
        <Content onMenu={() => setOpen(true)} />
        <Drawer open={open} onClose={() => setOpen(false)} placement="left" size={288} closable={false} styles={{ body: { padding: 8, background: "var(--color-shell)" } }}>
          <Sidebar collapsed={false} onToggle={() => setOpen(false)} onNavigate={() => setOpen(false)} />
        </Drawer>
      </div>
    );
  }

  const collapsed = narrow || (drag !== null ? drag < COLLAPSE_AT : siderCollapsed);
  const width = drag ?? (collapsed ? RAIL_WIDTH : clamp(siderWidth));
  return (
    <div className="app-height box-border p-2">
      <Splitter
        className="main-splitter h-full"
        onResize={([w]) => setDrag(w)}
        onResizeEnd={([w]) => {
          setDrag(null);
          if (w < COLLAPSE_AT) set({ siderCollapsed: true });
          else set({ siderCollapsed: false, siderWidth: clamp(w) });
        }}
      >
        <Splitter.Panel size={width} min={RAIL_WIDTH} max={MAX} resizable={!narrow}>
          <Sidebar collapsed={collapsed} locked={narrow} onToggle={() => set({ siderCollapsed: !siderCollapsed })} />
        </Splitter.Panel>
        <Splitter.Panel>
          <div className="h-full pl-2">
            <Content />
          </div>
        </Splitter.Panel>
      </Splitter>
    </div>
  );
}
