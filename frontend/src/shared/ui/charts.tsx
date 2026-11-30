import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DayPoint } from "@/shared/api/types";
import { fmtNum } from "@/shared/lib/format";
import { Progress } from ".";

export const COLORS = { violet: "#7653fc", green: "#2fae60", amber: "#e5a11a", red: "#e05252", gray: "#b4b9c4" };

const axis = { stroke: "var(--color-faint)", fontSize: 11, tickLine: false, axisLine: false } as const;
const tooltip = {
  contentStyle: { background: "var(--color-bg)", border: "1px solid var(--color-border)", borderRadius: 12, fontSize: 12 },
  labelStyle: { color: "var(--color-muted)" },
  itemStyle: { color: "var(--color-content)" },
};
const grid = <CartesianGrid stroke="var(--color-divider)" strokeDasharray="4 4" vertical={false} />;
const shortDate = (d: unknown) => `${String(d).slice(8, 10)}.${String(d).slice(5, 7)}`;

export function TrendChart({ data, color = COLORS.violet, name, height = 260 }: { data: DayPoint[]; color?: string; name: string; height?: number }) {
  const id = `trend-${color.slice(1)}`;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ left: -24, right: 6, top: 8 }}>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.22} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        {grid}
        <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={18} {...axis} />
        <YAxis allowDecimals={false} {...axis} />
        <Tooltip {...tooltip} labelFormatter={shortDate} />
        <Area type="monotone" dataKey="value" name={name} stroke={color} strokeWidth={2} fill={`url(#${id})`} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function Sparkline({ data, color }: { data: DayPoint[]; color: string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 2, bottom: 0, left: 0, right: 0 }} accessibilityLayer={false}>
        <Area type="monotone" dataKey="value" stroke={color} strokeWidth={1.8} fill={color} fillOpacity={0.1} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function BucketChart({ data }: { data: { bucket: string; value: number; eligible_range: boolean }[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} margin={{ left: -24, right: 6, top: 8 }}>
        {grid}
        <XAxis dataKey="bucket" {...axis} />
        <YAxis allowDecimals={false} {...axis} />
        <Tooltip {...tooltip} cursor={{ fill: "var(--color-subtle)" }} />
        <Bar dataKey="value" name="Ishtirokchilar" radius={[8, 8, 0, 0]} maxBarSize={56}>
          {data.map((d) => (
            <Cell key={d.bucket} fill={d.eligible_range ? COLORS.green : COLORS.violet} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ShareChart({ data, label }: { data: { name: string; value: number; color: string }[]; label: string }) {
  const total = data.reduce((a, d) => a + d.value, 0);
  const percent = (v: number) => (total ? Math.round((v / total) * 1000) / 10 : 0);
  const slices = total ? data.filter((d) => d.value > 0) : [{ name: "—", value: 1, color: "var(--color-subtle)" }];
  return (
    <div>
      <div className="relative mx-auto size-44">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={slices} dataKey="value" innerRadius={66} outerRadius={84} paddingAngle={slices.length > 1 ? 3 : 0} cornerRadius={8} stroke="none" startAngle={90} endAngle={-270}>
              {slices.map((d) => (
                <Cell key={d.name} fill={d.color} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold text-heading tabular-nums">{fmtNum(total)}</span>
          <span className="text-xs text-muted">{label}</span>
        </div>
      </div>
      <ul className="m-0 mt-5 list-none space-y-3 p-0">
        {data.map((d) => (
          <li key={d.name}>
            <div className="mb-1.5 flex items-center gap-2">
              <span className="size-2 shrink-0 rounded-full" style={{ background: d.color }} />
              <span className="min-w-0 flex-1 truncate">{d.name}</span>
              <b className="text-heading tabular-nums">{fmtNum(d.value)}</b>
              <span className="w-12 text-right text-xs text-muted tabular-nums">{percent(d.value)}%</span>
            </div>
            <div style={{ color: d.color }}>
              <Progress value={percent(d.value)} tone="bg-current" />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
