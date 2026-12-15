import { Activity, ArrowRight, CheckCircle2, Clock, FileSearch, FileText, Globe2, LayoutDashboard, Plus, Timer } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { StatusBadge, VERIFICATION } from "../components/Badges";
import { ChartCard, DailyBars, HBars, Meter, StackedBar } from "../components/charts";
import ErrorAlert from "../components/ErrorAlert";
import { SkeletonList } from "../components/Spinner";
import { EmptyState, PageHeader, StatTile, formatDuration, timeAgo } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { getErrorMessage } from "../services/api";
import { statsService } from "../services/researchService";

const STATUS_ORDER = ["supported", "partially_supported", "contradicted", "unverified"];
const STATUS_COLOR = { supported: "#10b981", partially_supported: "#a3e635", contradicted: "#f43f5e", unverified: "#94a3b8" };
const CRED = [
  ["high", "High", "var(--seq-high)"],
  ["medium", "Medium", "var(--seq-mid)"],
  ["low", "Low", "var(--seq-low)"],
];
const TYPES = [
  ["primary", "Primary", "var(--series-1)"],
  ["secondary", "Secondary", "var(--series-2)"],
  ["unknown", "Not determined", "var(--series-3)"],
];

export default function DashboardPage() {
  const { user } = useAuth();
  const [days, setDays] = useState(14);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    statsService.dashboard(days).then(setStats).catch((err) => setError(getErrorMessage(err)));
  }, [days]);
  useEffect(load, [load]);

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <>
      <PageHeader
        eyebrow="Dashboard"
        icon={LayoutDashboard}
        title={`${greeting}, ${user?.full_name?.split(" ")[0] || "researcher"}`}
        description="Every number here is computed from your own research runs."
        actions={<Link to="/research/new" className="btn-primary"><Plus className="h-4 w-4" /> New research</Link>}
      />
      {error && <ErrorAlert message={error} onRetry={load} />}
      {!stats && !error && <SkeletonList rows={3} />}
      {stats && stats.projects.total === 0 && (
        <EmptyState
          icon={FileSearch}
          title="No research yet"
          action={<Link to="/research/new" className="btn-primary"><Plus className="h-4 w-4" /> Start your first research</Link>}
        >
          Statistics, charts and your recent activity will appear here after your first run.
        </EmptyState>
      )}
      {stats && stats.projects.total > 0 && <Dashboard stats={stats} days={days} setDays={setDays} />}
    </>
  );
}

function Dashboard({ stats, days, setDays }) {
  const p = stats.projects;
  const claimTotal = STATUS_ORDER.reduce((s, k) => s + (stats.claims.by_status[k] || 0), 0);
  const activity = stats.activity;
  const credItems = CRED.map(([k, label, color]) => ({ label, value: stats.sources.by_credibility[k] || 0, color }));
  const typeItems = TYPES.map(([k, label, color]) => ({ label, value: stats.sources.by_type[k] || 0, color }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Research runs" value={p.total} hint={`${p.completed} completed · ${p.failed} failed · ${p.cancelled} cancelled`} icon={FileText} />
        <StatTile
          label="Active now"
          value={p.active + p.awaiting_approval}
          hint={p.awaiting_approval ? `${p.awaiting_approval} waiting for plan approval` : "Queued or running"}
          icon={Activity}
          tone="text-sky-600 bg-sky-50"
        />
        <StatTile
          label="Average duration"
          value={formatDuration(stats.duration.average_seconds)}
          hint={stats.duration.samples ? `Over ${stats.duration.samples} completed runs` : "No completed runs yet"}
          icon={Timer}
          tone="text-amber-600 bg-amber-50"
        />
        <StatTile
          label="Sources read"
          value={stats.sources.total}
          hint={`${stats.claims.total} claims extracted · ${stats.reports.total} report versions`}
          icon={Globe2}
          tone="text-emerald-600 bg-emerald-50"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <ChartCard
          className="xl:col-span-2"
          title="Research activity"
          subtitle={`Runs started per day, last ${days} days`}
          table={{ columns: ["Date", "Started", "Completed", "Failed"], rows: activity.map((d) => [d.date, d.started, d.completed, d.failed]) }}
          empty={activity.every((d) => d.started === 0) ? `No runs in the last ${days} days.` : null}
        >
          <div className="mb-3 flex justify-end gap-1">
            {[7, 14, 30].map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${days === d ? "bg-slate-900 text-slate-50" : "text-slate-500 hover:bg-slate-100"}`}
              >
                {d}d
              </button>
            ))}
          </div>
          <DailyBars
            data={activity}
            detail={(d) => (
              <p className="text-slate-500 tabular-nums">{d.completed} completed · {d.failed} failed</p>
            )}
          />
        </ChartCard>

        <ChartCard
          title="Claim verification"
          subtitle={`${claimTotal} claims checked across all runs`}
          empty={claimTotal === 0 ? "No verified claims yet." : null}
          table={{ columns: ["Status", "Claims"], rows: STATUS_ORDER.map((k) => [VERIFICATION[k].label, stats.claims.by_status[k] || 0]) }}
        >
          <div className="flex items-center gap-5">
            <Meter value={stats.claims.average_support_rate} label="avg. support" />
            <p className="text-xs text-slate-500">
              Average share of claims per completed run that another source corroborated (fully or partly).
            </p>
          </div>
          <div className="mt-5">
            <StackedBar
              segments={STATUS_ORDER.map((k) => ({
                key: k,
                label: VERIFICATION[k].label.toLowerCase(),
                value: stats.claims.by_status[k] || 0,
                color: STATUS_COLOR[k],
                icon: VERIFICATION[k].icon,
              }))}
            />
          </div>
        </ChartCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <ChartCard
          title="Source credibility"
          subtitle="Multi-factor evaluation label"
          empty={stats.sources.total === 0 ? "No sources yet." : null}
          table={{ columns: ["Label", "Sources"], rows: credItems.map((i) => [i.label, i.value]) }}
        >
          <HBars items={credItems} />
        </ChartCard>
        <ChartCard
          title="Primary vs secondary"
          subtitle="Source type detected from publisher and text"
          empty={stats.sources.total === 0 ? "No sources yet." : null}
          table={{ columns: ["Type", "Sources"], rows: typeItems.map((i) => [i.label, i.value]) }}
        >
          <HBars items={typeItems} />
        </ChartCard>
        <ChartCard
          title="Most used domains"
          subtitle="Across all your research"
          empty={stats.sources.top_domains.length === 0 ? "No sources yet." : null}
          table={{ columns: ["Domain", "Sources"], rows: stats.sources.top_domains.map((d) => [d.domain, d.count]) }}
        >
          <HBars items={stats.sources.top_domains.map((d) => ({ label: d.domain, value: d.count }))} />
        </ChartCard>
      </div>

      <section className="card p-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">Recent research</h3>
          <Link to="/history" className="flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline">
            View all <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        <ul className="divide-y divide-slate-100">
          {stats.recent.map((r) => (
            <li key={r.id}>
              <Link to={`/research/${r.id}`} className="flex items-center gap-4 rounded-xl px-2 py-3 transition hover:bg-slate-50">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
                  {r.status === "completed" ? <CheckCircle2 className="h-4 w-4" /> : <Clock className="h-4 w-4" />}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{r.topic}</p>
                  <p className="text-xs text-slate-500 capitalize">{r.depth} · {timeAgo(r.created_at)}</p>
                </div>
                <StatusBadge status={r.status} />
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
