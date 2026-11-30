import { Button, Empty, Input, Pagination, Result, Skeleton, Table, type TableProps } from "antd";
import { RefreshCw, Search, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { create } from "zustand";
import { errorText } from "@/shared/api/query";
import { fmtNum, initials, type Tone } from "@/shared/lib/format";
import { useNarrow, usePhone } from "@/shared/lib/hooks";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

/* ------------------------------------------------------------ page frame */

/** The layout header offers a slot; pages put their actions there through a portal. */
export const useHeaderSlot = create<{ node: HTMLElement | null; set: (node: HTMLElement | null) => void }>()((set) => ({
  node: null,
  set: (node) => set({ node }),
}));

/** On phones the header is too narrow, so the actions go above the content instead. */
export function PageActions({ children }: { children: ReactNode }) {
  const slot = useHeaderSlot((s) => s.node);
  const phone = usePhone();
  if (phone) return <div className="mb-3 flex flex-wrap gap-2">{children}</div>;
  return slot ? createPortal(children, slot) : null;
}

/** `fill`: the content takes the remaining height and scrolls inside (tables). */
export function PageBody({ children, fill }: { children: ReactNode; fill?: boolean }) {
  return <div className={cx("p-[15px]", fill && "md:flex md:h-full md:min-h-0 md:flex-col")}>{children}</div>;
}

export function Panel({ title, subtitle, extra, children, className, flush }: { title?: ReactNode; subtitle?: ReactNode; extra?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cx("min-w-0 rounded-2xl border border-border bg-bg", className)}>
      {(title || extra) && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-[18px] pt-[18px]">
          <div className="min-w-0">
            <h2 className="m-0 text-[15px] leading-5 font-bold text-heading">{title}</h2>
            {subtitle && <p className="m-0 mt-1 text-[13px] text-muted">{subtitle}</p>}
          </div>
          {extra}
        </header>
      )}
      <div className={flush ? "pt-3" : "p-[18px]"}>{children}</div>
    </section>
  );
}

const iconTone: Record<Tone, string> = {
  violet: "bg-primary-soft text-primary",
  green: "bg-green-soft text-green",
  amber: "bg-amber-soft text-amber",
  red: "bg-red-soft text-red",
  blue: "bg-blue-soft text-blue",
  gray: "bg-subtle text-muted",
};

export function StatCard({ label, value, hint, icon, tone = "violet", chart }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: Tone; chart?: ReactNode }) {
  const narrow = useNarrow();
  return (
    <div className="flex min-w-0 flex-col rounded-2xl border border-border bg-bg p-3.5 md:p-[18px]">
      <div className="flex items-center gap-2.5">
        {icon && <span className={cx("flex size-9 shrink-0 items-center justify-center rounded-[10px]", iconTone[tone])}>{icon}</span>}
        <span className="min-w-0 text-[13px] leading-4 font-medium text-content">{label}</span>
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="min-w-0">
          <p className="m-0 text-[26px] leading-8 font-bold tracking-tight text-heading tabular-nums">{value}</p>
          {hint && <p className="m-0 mt-0.5 text-xs text-muted">{hint}</p>}
        </div>
        {chart && !narrow && <div className="h-11 w-24 shrink-0">{chart}</div>}
      </div>
    </div>
  );
}

export function Badge({ tone = "gray", children, dot }: { tone?: Tone; children: ReactNode; dot?: boolean }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold whitespace-nowrap", iconTone[tone])}>
      {dot && <span className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

export function Progress({ value, tone = "bg-primary" }: { value: number; tone?: string }) {
  return (
    <div className="h-1.5 overflow-hidden rounded-full bg-subtle">
      <div className={cx("h-full rounded-full transition-[width] duration-500", tone)} style={{ width: `${Math.min(Math.max(value, 0), 100)}%` }} />
    </div>
  );
}

/* ------------------------------------------------------------------ states */

export function Loading() {
  return (
    <div className="p-[15px]" aria-busy="true">
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton.Node key={i} active style={{ width: "100%", height: 120, borderRadius: 16 }} />
        ))}
      </div>
      <Skeleton active paragraph={{ rows: 8 }} />
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <Result
      status="warning"
      title="Ma'lumot yuklanmadi"
      subTitle={errorText(error)}
      extra={onRetry && <Button type="primary" icon={<RefreshCw size={16} />} onClick={onRetry}>Qayta urinish</Button>}
    />
  );
}

export function EmptyState({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-4 py-10 text-center">
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={false} />
      <p className="m-0 font-semibold text-heading">{title}</p>
      {text && <p className="m-0 mt-1 max-w-sm text-muted">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/* ----------------------------------------------------------------- toolbar */

export function SearchInput({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string }) {
  return (
    <Input
      className={cx("min-w-0 flex-[1_1_260px] md:max-w-[400px]", className)}
      prefix={<Search size={16} className="text-faint" />}
      placeholder={placeholder}
      aria-label={placeholder}
      allowClear
      maxLength={100}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function Toolbar({ children, active = 0, onClear }: { children: ReactNode; active?: number; onClear?: () => void }) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      {children}
      {active > 0 && onClear && (
        <Button type="text" icon={<X size={16} />} onClick={onClear}>
          Tozalash
        </Button>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------- table */

interface DataTableProps<T> {
  rows: T[] | undefined;
  columns: TableProps<T>["columns"];
  loading?: boolean;
  fetching?: boolean;
  error?: unknown;
  onRetry?: () => void;
  empty: string;
  minWidth?: number;
  onRow?: (row: T) => void;
  /** Phones get cards instead of a table that has to be scrolled sideways. */
  card: (row: T) => ReactNode;
  paging?: { page: number; pageSize: number; total: number; onChange: (page: number, pageSize: number) => void };
}

export function DataTable<T extends { id: number }>({ rows, columns, loading, fetching, error, onRetry, empty, minWidth = 900, onRow, card, paging }: DataTableProps<T>) {
  const phone = usePhone();
  const pager = paging && paging.total > 0 && (
    <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 px-1 pt-3">
      <span className="text-[13px] text-muted">
        {fmtNum((paging.page - 1) * paging.pageSize + 1)} – {fmtNum(Math.min(paging.page * paging.pageSize, paging.total))} / {fmtNum(paging.total)}
      </span>
      <Pagination
        size={phone ? "small" : undefined}
        current={paging.page}
        pageSize={paging.pageSize}
        total={paging.total}
        showSizeChanger={!phone}
        pageSizeOptions={[10, 25, 50, 100]}
        onChange={paging.onChange}
      />
    </div>
  );
  if (error && !rows) return <ErrorState error={error} onRetry={onRetry} />;
  if (phone) {
    if (loading) return <Skeleton active paragraph={{ rows: 8 }} />;
    if (!rows?.length) return <EmptyState title={empty} />;
    return (
      <>
        <ul className={cx("m-0 list-none space-y-2.5 p-0", fetching && "opacity-60")}>
          {rows.map((r) => (
            <li key={r.id} className="rounded-2xl border border-border bg-bg p-3.5" onClick={onRow && (() => onRow(r))}>
              {card(r)}
            </li>
          ))}
        </ul>
        {pager}
      </>
    );
  }
  return (
    <>
      <div className="data-table min-h-0 flex-auto overflow-auto rounded-2xl border border-border bg-bg">
        <div style={{ minWidth }}>
          <Table<T>
            rowKey="id"
            columns={columns}
            dataSource={rows}
            loading={loading || (fetching && { delay: 250 })}
            pagination={false}
            locale={{ emptyText: <EmptyState title={empty} /> }}
            onRow={
              onRow &&
              ((r) => ({
                onClick: () => onRow(r),
                onKeyDown: (e) => e.key === "Enter" && e.target === e.currentTarget && onRow(r),
                tabIndex: 0,
                className: "cursor-pointer",
              }))
            }
          />
        </div>
      </div>
      {pager}
    </>
  );
}

/** Buttons inside a clickable row must not open the row. */
export const stop = { onClick: (e: { stopPropagation: () => void }) => e.stopPropagation() };

/* ------------------------------------------------------------------ people */

const avatarTone = ["bg-[#7653fc]", "bg-[#1f9d4d]", "bg-[#c97a1a]", "bg-[#2f74d0]", "bg-[#c2477f]"];

export function Avatar({ src, name, size = 36, className }: { src?: string | null; name: string; size?: number; className?: string }) {
  const [failed, setFailed] = useState<string | null>(null);
  const tone = avatarTone[[...name].reduce((a, c) => a + c.charCodeAt(0), 0) % avatarTone.length];
  return (
    <span
      className={cx("relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full font-semibold text-white", tone, className)}
      style={{ width: size, height: size, fontSize: Math.max(10, size * 0.36) }}
    >
      {initials(name) || "?"}
      {src && failed !== src && <img src={src} alt="" loading="lazy" fetchPriority="low" className="absolute inset-0 size-full object-cover" onError={() => setFailed(src)} />}
    </span>
  );
}

export function Person({ name, sub, src, size = 36 }: { name: string; sub?: ReactNode; src?: string | null; size?: number }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <Avatar src={src} name={name} size={size} />
      <div className="min-w-0">
        <p className="m-0 truncate font-semibold text-heading">{name}</p>
        {sub && <p className="m-0 truncate text-xs text-muted">{sub}</p>}
      </div>
    </div>
  );
}
