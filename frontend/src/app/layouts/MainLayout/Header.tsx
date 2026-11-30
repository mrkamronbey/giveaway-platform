import { Input, Modal, Select, type InputRef } from "antd";
import { ChevronRight, Menu, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { findMenu, MENU, type MenuItem } from "@/app/router/menu";
import { useContests } from "@/entities/contest";
import { useCan } from "@/entities/session";
import { contestStatusLabel, contestStatusTone } from "@/shared/lib/format";
import { usePhone } from "@/shared/lib/hooks";
import { Badge, cx, useHeaderSlot } from "@/shared/ui";

const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);

function PageSearch() {
  const can = useCan();
  const navigate = useNavigate();
  const input = useRef<InputRef>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const items = MENU.flatMap((g) => g.items.map((i) => ({ ...i, group: g.title }))).filter(
    (i) => (!i.perm || can(i.perm)) && `${i.label} ${i.group}`.toLowerCase().includes(q.trim().toLowerCase()),
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const go = (item: MenuItem | undefined) => {
    if (!item) return;
    setOpen(false);
    void navigate(item.path);
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Sahifa qidirish"
        className="flex h-9 items-center gap-2 rounded-[10px] border border-border bg-subtle px-2.5 text-[13px] text-muted transition-colors hover:bg-hover"
      >
        <Search size={16} className="shrink-0" />
        <span className="hidden w-28 truncate text-left xl:inline">Sahifa qidirish…</span>
        <kbd className="hidden rounded-md border border-border bg-bg px-1.5 font-sans text-[11px] font-semibold xl:inline">{isMac ? "⌘K" : "Ctrl K"}</kbd>
      </button>
      <Modal
        open={open}
        onCancel={() => setOpen(false)}
        footer={null}
        closable={false}
        width={520}
        style={{ top: 90 }}
        afterOpenChange={(visible) => {
          if (visible) input.current?.focus();
          else {
            setQ("");
            setActive(0);
          }
        }}
      >
        <Input
          ref={input}
          size="large"
          variant="borderless"
          prefix={<Search size={18} className="text-faint" />}
          placeholder="Sahifa nomi"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setActive(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + items.length) % Math.max(items.length, 1));
            } else if (e.key === "Enter") go(items[active]);
          }}
        />
        <ul className="m-0 mt-2 max-h-[50vh] list-none overflow-y-auto border-t border-divider p-0 pt-2">
          {items.map((item, i) => (
            <li key={item.path}>
              <button
                type="button"
                onMouseEnter={() => setActive(i)}
                onClick={() => go(item)}
                className={cx("flex w-full items-center gap-3 rounded-[10px] border-0 bg-transparent px-3 py-2.5 text-left text-content", i === active && "bg-subtle!")}
              >
                <item.icon size={18} strokeWidth={1.75} className="text-muted" />
                <span className="flex-1 font-semibold">{item.label}</span>
                <span className="text-xs text-muted">{item.group}</span>
              </button>
            </li>
          ))}
          {items.length === 0 && <li className="py-6 text-center text-muted">Topilmadi</li>}
        </ul>
      </Modal>
    </>
  );
}

function ContestPicker() {
  const { contests, contest, select } = useContests();
  const phone = usePhone();
  if (!contest) return null;
  return (
    <Select
      className="min-w-0"
      style={{ width: phone ? "100%" : 220 }}
      aria-label="Konkursni tanlash"
      value={contest.id}
      onChange={select}
      popupMatchSelectWidth={300}
      options={contests.map((c) => ({ value: c.id, label: c.title, status: c.status }))}
      optionRender={({ data }) => (
        <div className="flex items-center justify-between gap-3">
          <span className="truncate">{data.label}</span>
          <Badge tone={contestStatusTone[data.status]}>{contestStatusLabel[data.status]}</Badge>
        </div>
      )}
    />
  );
}

export function Header({ onMenu }: { onMenu?: () => void }) {
  const { pathname } = useLocation();
  const setSlot = useHeaderSlot((s) => s.set);
  const found = findMenu(pathname);
  return (
    <>
      <header className="flex h-[72px] shrink-0 items-center justify-between gap-3 border-b border-divider px-[15px]">
        {onMenu && (
          <button type="button" aria-label="Menyu" onClick={onMenu} className="flex size-9 shrink-0 items-center justify-center rounded-[10px] border border-border bg-bg p-0 text-content">
            <Menu size={18} />
          </button>
        )}
        <div className="min-w-0 flex-1">
          <nav aria-label="Yo'l" className="flex min-w-0 items-center gap-1 text-xs leading-4 text-muted">
            <span>Giveaway</span>
            {found && (
              <>
                <ChevronRight size={12} className="shrink-0 opacity-60" aria-hidden />
                <span className="truncate">{found.group}</span>
              </>
            )}
          </nav>
          <h1 className="m-0 truncate text-[19px] leading-6 font-bold tracking-tight text-heading">{found?.item.label ?? "Sahifa"}</h1>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <div ref={setSlot} className="flex items-center gap-2 empty:hidden" />
          {!onMenu && <ContestPicker />}
          <PageSearch />
        </div>
      </header>
      {onMenu && (
        <div className="shrink-0 border-b border-divider px-[15px] py-2 empty:hidden">
          <ContestPicker />
        </div>
      )}
    </>
  );
}
