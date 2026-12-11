import { ArrowUpRight, Clock3, FileText, FolderSearch, Layers, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { DepthBadge, StatusBadge } from "./Badges";

function timeAgo(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 604800) return `${Math.floor(s / 86400)} d ago`;
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
}

const FILTERS = [
  ["all", "All"],
  ["active", "In progress"],
  ["completed", "Completed"],
  ["failed", "Failed"],
];
const ACTIVE = ["queued", "planning", "running", "awaiting_approval"];

export default function ResearchHistory({ projects }) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");

  const visible = useMemo(
    () =>
      projects.filter((p) => {
        if (query && !p.topic.toLowerCase().includes(query.toLowerCase())) return false;
        if (filter === "active") return ACTIVE.includes(p.status);
        if (filter === "failed") return ["failed", "cancelled"].includes(p.status);
        if (filter === "completed") return p.status === "completed";
        return true;
      }),
    [projects, query, filter],
  );

  if (!projects.length) {
    return (
      <div className="card flex flex-col items-center px-6 py-14 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-500">
          <FolderSearch className="h-7 w-7" />
        </span>
        <h3 className="mt-4 font-bold">No research yet</h3>
        <p className="mt-1 max-w-sm text-sm text-slate-500">Start your first research above. Your reports will be collected here.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
          {FILTERS.map(([key, label]) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${filter === key ? "bg-surface text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative sm:w-72">
          <Search className="absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search your research…" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>

      {visible.length === 0 ? (
        <p className="card px-6 py-10 text-center text-sm text-slate-500">No research matches your filters.</p>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {visible.map((p, i) => (
            <li key={p.id} className="animate-fade-up" style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}>
              <Link to={p.report_available ? `/research/${p.id}/report` : `/research/${p.id}`} className="card card-hover group flex h-full flex-col p-5">
                <div className="flex items-start justify-between gap-3">
                  <StatusBadge status={p.status} />
                  <ArrowUpRight className="h-5 w-5 text-slate-300 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-indigo-500" />
                </div>
                <h3 className="mt-3 line-clamp-2 font-display font-bold text-slate-900 group-hover:text-indigo-700">{p.topic}</h3>
                <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 pt-4 text-xs text-slate-500">
                  <DepthBadge depth={p.depth} />
                  <span className="flex items-center gap-1"><Clock3 className="h-3.5 w-3.5" /> {timeAgo(p.created_at)}</span>
                  {p.metrics?.sources != null && <span className="flex items-center gap-1"><Layers className="h-3.5 w-3.5" /> {p.metrics.sources} sources</span>}
                  {p.report_available && <span className="flex items-center gap-1 font-medium text-indigo-600"><FileText className="h-3.5 w-3.5" /> Report ready</span>}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
