import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DayPoint } from "../api/types";
import { useTheme } from "../context/app";

function useAxis() {
  const { theme } = useTheme();
  return {
    stroke: theme === "dark" ? "#64748b" : "#94a3b8",
    grid: theme === "dark" ? "#1e293b" : "#f1f5f9",
    tooltip: {
      contentStyle: {
        background: theme === "dark" ? "#0f172a" : "#fff",
        border: `1px solid ${theme === "dark" ? "#1e293b" : "#e2e8f0"}`,
        borderRadius: 12,
        fontSize: 12,
      },
    },
  };
}

const shortDate = (d: string) => d.slice(8, 10) + "." + d.slice(5, 7);

export function TrendChart({ data, color = "#6366f1", name }: { data: DayPoint[]; color?: string; name: string }) {
  const axis = useAxis();
  const id = `grad-${color.replace("#", "")}`;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ left: -20, right: 8, top: 8 }}>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.35} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={axis.grid} vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} stroke={axis.stroke} fontSize={11} tickLine={false} axisLine={false} minTickGap={16} />
        <YAxis stroke={axis.stroke} fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip {...axis.tooltip} labelFormatter={(l) => shortDate(String(l))} />
        <Area type="monotone" dataKey="value" name={name} stroke={color} strokeWidth={2.5} fill={`url(#${id})`} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function BucketChart({ data }: { data: { bucket: string; value: number; eligible_range: boolean }[] }) {
  const axis = useAxis();
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} margin={{ left: -20, right: 8, top: 8 }}>
        <CartesianGrid stroke={axis.grid} vertical={false} />
        <XAxis dataKey="bucket" stroke={axis.stroke} fontSize={11} tickLine={false} axisLine={false} />
        <YAxis stroke={axis.stroke} fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip {...axis.tooltip} cursor={{ fill: "rgba(99,102,241,.08)" }} />
        <Bar dataKey="value" name="Ishtirokchilar" radius={[8, 8, 0, 0]}>
          {data.map((d) => (
            <Cell key={d.bucket} fill={d.eligible_range ? "#10b981" : "#a5b4fc"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DonutChart({ data }: { data: { name: string; value: number; color: string }[] }) {
  const axis = useAxis();
  const total = data.reduce((a, d) => a + d.value, 0);
  return (
    <div className="flex items-center gap-6">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={total ? data : [{ name: "—", value: 1, color: "#e2e8f0" }]} dataKey="value" innerRadius={52} outerRadius={78} paddingAngle={2} stroke="none">
              {(total ? data : [{ name: "—", value: 1, color: "#e2e8f0" }]).map((d) => (
                <Cell key={d.name} fill={d.color} />
              ))}
            </Pie>
            <Tooltip {...axis.tooltip} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl font-bold tabular-nums">{total.toLocaleString("ru-RU")}</span>
          <span className="text-xs text-slate-500">jami</span>
        </div>
      </div>
      <ul className="space-y-2 text-sm">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: d.color }} />
            <span className="text-slate-600 dark:text-slate-300">{d.name}</span>
            <b className="ml-auto pl-4 tabular-nums">{d.value.toLocaleString("ru-RU")}</b>
          </li>
        ))}
      </ul>
    </div>
  );
}
