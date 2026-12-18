import { Table2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

/**
 * Small, dependency-free chart kit (SVG + CSS). Every chart receives real data
 * from the API; when there is none it renders an explicit empty state.
 * Accessibility: every chart card can switch to a table view, and single-series
 * charts carry direct labels or tooltips so values are never colour-only.
 */

export function ChartCard({ title, subtitle, table, children, className = "", empty }) {
  const [showTable, setShowTable] = useState(false);
  return (
    <section className={`card viz flex flex-col p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
        </div>
        {table && !empty && (
          <button
            onClick={() => setShowTable((s) => !s)}
            className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            aria-pressed={showTable}
          >
            <Table2 className="h-3.5 w-3.5" /> {showTable ? "Chart" : "Table"}
          </button>
        )}
      </div>
      {empty ? (
        <div className="grid flex-1 place-items-center py-8 text-center text-sm text-slate-400">{empty}</div>
      ) : showTable ? (
        <DataTable {...table} />
      ) : (
        children
      )}
    </section>
  );
}

export function DataTable({ columns, rows }) {
  return (
    <div className="max-h-64 overflow-auto rounded-xl ring-1 ring-slate-200">
      <table className="min-w-full text-xs">
        <thead className="sticky top-0 bg-slate-50">
          <tr>{columns.map((c) => <th key={c} className="px-3 py-2 text-left font-semibold text-slate-500">{c}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j} className="px-3 py-1.5 text-slate-700 tabular-nums">{v}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const niceMax = (v) => {
  if (v <= 4) return 4;
  const pow = 10 ** Math.floor(Math.log10(v));
  return Math.ceil(v / pow) * pow;
};

/** Vertical bar chart for a day series. One series -> no legend; hover shows the exact values. */
/** Rendered width of an element, so SVG charts draw at real pixels (text never scales). */
function useWidth(fallback = 600) {
  const ref = useRef(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(240, Math.round(entry.contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

export function DailyBars({ data, valueKey = "started", detail, height = 170, unit = "started", format = (v) => v, label = "Research runs per day" }) {
  const [hover, setHover] = useState(null);
  const [boxRef, W] = useWidth();
  const max = niceMax(Math.max(...data.map((d) => d[valueKey]), 0));
  const H = height;
  const pad = { l: Math.max(28, String(format(max)).length * 6.5 + 12), r: 6, t: 10, b: 22 };
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const slot = iw / data.length;
  const bw = Math.max(3, Math.min(28, slot - 4));
  const ticks = [0, max / 2, max];
  const labelEvery = Math.ceil(data.length / Math.max(2, Math.min(10, Math.floor(iw / 70))));
  const fmt = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });

  return (
    <div className="relative" ref={boxRef}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block max-w-full" role="img" aria-label={label}>
        {ticks.map((t) => {
          const y = pad.t + ih - (t / max) * ih;
          return (
            <g key={t}>
              <line x1={pad.l} x2={W - pad.r} y1={y} y2={y} stroke={t === 0 ? "var(--axis)" : "var(--grid)"} strokeWidth="1" />
              <text x={pad.l - 6} y={y + 3} textAnchor="end" className="fill-slate-400 text-[10px] tabular-nums">{format(t)}</text>
            </g>
          );
        })}
        {data.map((d, i) => {
          const v = d[valueKey];
          const h = (v / max) * ih;
          const x = pad.l + i * slot + (slot - bw) / 2;
          const y = pad.t + ih - h;
          return (
            <g key={d.date} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={pad.l + i * slot} y={pad.t} width={slot} height={ih} fill="transparent" />
              {v > 0 && (
                <g fill="var(--series-1)" opacity={hover == null || hover === i ? 1 : 0.45}>
                  {/* rounded data-end at the top, square at the baseline */}
                  <rect x={x} y={y} width={bw} height={h} rx={Math.min(4, h / 2, bw / 2)} />
                  {h > 4 && <rect x={x} y={y + h - 4} width={bw} height={4} />}
                </g>
              )}
              {i % labelEvery === 0 && (
                <text x={pad.l + i * slot + slot / 2} y={H - 6} textAnchor="middle" className="fill-slate-400 text-[10px]">{fmt(d.date)}</text>
              )}
            </g>
          );
        })}
      </svg>
      {hover != null && (
        <div
          className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 rounded-lg border border-slate-200 bg-surface px-3 py-2 text-xs shadow-xl"
          style={{ left: `${((pad.l + hover * slot + slot / 2) / W) * 100}%` }}
        >
          <p className="font-semibold text-slate-900">{fmt(data[hover].date)}</p>
          <p className="text-slate-600 tabular-nums">{format(data[hover][valueKey])} {unit}</p>
          {detail?.(data[hover])}
        </div>
      )}
    </div>
  );
}

/** Horizontal bars with direct labels (label left, value right). */
export function HBars({ items, color = "var(--series-1)", format = (v) => v }) {
  const max = Math.max(...items.map((i) => i.value), 1);
  return (
    <ul className="space-y-2.5">
      {items.map((it) => (
        <li key={it.label} className="group" title={`${it.label}: ${format(it.value)}`}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-xs">
            <span className="truncate font-medium text-slate-700">{it.label}</span>
            <span className="shrink-0 font-semibold text-slate-900 tabular-nums">{format(it.value)}</span>
          </div>
          <div className="h-2 rounded-full bg-slate-100">
            <div
              className="h-2 rounded-full transition-all duration-700 group-hover:brightness-110"
              style={{ width: `${(it.value / max) * 100}%`, background: it.color || color }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** One stacked bar with 2px gaps between segments, plus a labelled legend with counts. */
export function StackedBar({ segments, height = "h-3" }) {
  const total = segments.reduce((s, x) => s + x.value, 0) || 1;
  const shown = segments.filter((s) => s.value > 0);
  return (
    <div>
      <div className={`flex ${height} gap-[2px] overflow-hidden rounded-full bg-slate-100`}>
        {shown.map((s) => (
          <div
            key={s.key}
            className={`${s.className || ""} transition-all duration-700 first:rounded-l-full last:rounded-r-full`}
            style={{ width: `${(s.value / total) * 100}%`, background: s.color }}
            title={`${s.label}: ${s.value} (${Math.round((s.value / total) * 100)}%)`}
          />
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs">
        {segments.map((s) => {
          const Icon = s.icon;
          return (
            <span key={s.key} className="flex items-center gap-1.5 text-slate-600">
              {Icon ? <Icon className="h-3.5 w-3.5 text-slate-400" /> : null}
              <span className={`h-2.5 w-2.5 rounded-full ${s.className || ""}`} style={{ background: s.color }} />
              <span className="font-semibold text-slate-900 tabular-nums">{s.value}</span> {s.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** Radial meter for a single 0..1 value (a stat tile, not a chart). */
export function Meter({ value, label, size = 88 }) {
  const r = size / 2 - 7;
  const c = 2 * Math.PI * r;
  const pct = value == null ? 0 : Math.max(0, Math.min(1, value));
  const id = useMemo(() => `m${Math.random().toString(36).slice(2)}`, []);
  return (
    <div className="viz relative grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id={id}>
            <stop offset="0%" stopColor="#6366f1" />
            <stop offset="100%" stopColor="#d946ef" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth="7" stroke="var(--grid)" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          strokeWidth="7"
          strokeLinecap="round"
          stroke={`url(#${id})`}
          strokeDasharray={c}
          strokeDashoffset={c * (1 - pct)}
          className="transition-all duration-1000"
        />
      </svg>
      <div className="absolute text-center">
        <p className="font-display text-lg font-extrabold text-slate-900">{value == null ? "–" : `${Math.round(pct * 100)}%`}</p>
        {label && <p className="text-[10px] text-slate-500">{label}</p>}
      </div>
    </div>
  );
}
