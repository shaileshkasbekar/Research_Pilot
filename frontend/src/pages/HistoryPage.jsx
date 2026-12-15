import { FileText, History, Plus, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { DepthBadge, StatusBadge } from "../components/Badges";
import ErrorAlert from "../components/ErrorAlert";
import { SkeletonList } from "../components/Spinner";
import { EmptyState, PageHeader, Pagination, formatDuration, timeAgo } from "../components/ui";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";

const FILTERS = [
  ["", "All"],
  ["active", "Active"],
  ["awaiting_approval", "Needs approval"],
  ["completed", "Completed"],
  ["failed", "Failed"],
  ["cancelled", "Cancelled"],
];
const PAGE_SIZE = 15;

export default function HistoryPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebounced(query), 300);
    return () => clearTimeout(t);
  }, [query]);

  const load = useCallback(() => {
    const params = { page, page_size: PAGE_SIZE };
    if (status) params.status = status;
    if (debounced.trim()) params.q = debounced.trim();
    researchService.list(params).then(setData).catch((err) => setError(getErrorMessage(err)));
  }, [page, status, debounced]);
  useEffect(load, [load]);
  useEffect(() => setPage(1), [status, debounced]);

  return (
    <>
      <PageHeader
        eyebrow="History"
        icon={History}
        title="Research history"
        description="Every research run you started, newest first."
        actions={<Link to="/research/new" className="btn-primary"><Plus className="h-4 w-4" /> New research</Link>}
      />
      <div className="mb-5 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map(([value, label]) => (
            <button
              key={value || "all"}
              onClick={() => setStatus(value)}
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                status === value ? "bg-slate-900 text-slate-50 shadow" : "bg-surface text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative md:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search topics…" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search topics" />
        </div>
      </div>
      {error && <ErrorAlert message={error} onRetry={load} />}
      {!data && !error && <SkeletonList rows={4} />}
      {data && data.items.length === 0 && (
        <EmptyState icon={Search} title={data.total === 0 && !status && !debounced ? "No research yet" : "Nothing matches these filters"} />
      )}
      {data && data.items.length > 0 && (
        <>
          <ul className="space-y-3">
            {data.items.map((p) => (
              <li key={p.id}>
                <Link to={`/research/${p.id}`} className="card card-hover flex flex-col gap-3 p-5 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-2 font-semibold text-slate-900">{p.topic}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      <StatusBadge status={p.status} />
                      <DepthBadge depth={p.depth} />
                      <span>{timeAgo(p.created_at)}</span>
                      {p.metrics && (
                        <span>
                          · {p.metrics.sources} sources · {p.metrics.claims} claims · {formatDuration(p.metrics.duration_seconds)}
                        </span>
                      )}
                      {p.follow_up_round > 0 && <span>· {p.follow_up_round} follow-up round(s)</span>}
                    </div>
                  </div>
                  {p.report_available && (
                    <span className="flex shrink-0 items-center gap-1.5 text-sm font-semibold text-indigo-600">
                      <FileText className="h-4 w-4" /> Report
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
        </>
      )}
    </>
  );
}
