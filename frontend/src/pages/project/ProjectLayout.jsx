import { ArrowLeft, Ban, FileText, Network, ScrollText, ShieldCheck, Telescope, Trash2 } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { DepthBadge, StatusBadge } from "../../components/Badges";
import ErrorAlert from "../../components/ErrorAlert";
import Spinner from "../../components/Spinner";
import { useResearchStream } from "../../hooks/useResearchStream";
import { getErrorMessage } from "../../services/api";
import { researchService } from "../../services/researchService";

export const ACTIVE = ["queued", "planning", "running"];
const ProjectContext = createContext(null);

// eslint-disable-next-line react-refresh/only-export-components
export function useProject() {
  return useContext(ProjectContext);
}

/**
 * Shared frame for one research project: header, actions, tab navigation.
 * Loads the project once, then keeps it fresh from the live stream: each time
 * the stage or the counts change on the server, the detail is re-fetched.
 */
export default function ProjectLayout() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const refreshing = useRef(false);

  const load = useCallback(async () => {
    if (refreshing.current) return;
    refreshing.current = true;
    try {
      setProject(await researchService.get(id));
      setError("");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      refreshing.current = false;
    }
  }, [id]);

  useEffect(() => {
    setProject(null);
    load();
  }, [load]);

  const active = Boolean(project && ACTIVE.includes(project.status));
  const { progress, logs, mode } = useResearchStream(id, active, project?.logs || [], load);

  const act = useCallback(
    async (fn) => {
      setBusy(true);
      setError("");
      try {
        await fn();
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  const value = useMemo(
    () => ({ project, setProject, reload: load, progress, logs: active ? logs : project?.logs || [], liveMode: mode, active, act, busy }),
    [project, load, progress, logs, mode, active, act, busy],
  );

  if (!project) {
    return error ? <ErrorAlert message={error} onRetry={load} /> : <Spinner label="Loading research…" />;
  }

  const verified = project.claims.filter((c) => c.verification).length;
  const tabs = [
    { to: "", label: "Workspace", icon: Telescope, end: true },
    { to: "claims", label: "Claim verification", icon: ShieldCheck, count: verified },
    { to: "evidence", label: "Evidence explorer", icon: ScrollText, count: project.sources.length },
    { to: "graph", label: "Knowledge graph", icon: Network },
  ];

  return (
    <ProjectContext.Provider value={value}>
      <div className="animate-fade-up">
        <Link to="/history" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-indigo-600">
          <ArrowLeft className="h-4 w-4" /> All research
        </Link>
        <div className="mt-3 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h1 className="text-2xl leading-tight font-extrabold sm:text-3xl">{project.topic}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-500">
              <StatusBadge status={project.status} />
              <DepthBadge depth={project.depth} />
              {project.follow_up_round > 0 && (
                <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-medium text-violet-700 ring-1 ring-violet-200 ring-inset">
                  {project.follow_up_round} follow-up round{project.follow_up_round > 1 ? "s" : ""}
                </span>
              )}
              <span>· Started {new Date(project.created_at).toLocaleString()}</span>
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            {project.report_available && (
              <Link to={`/research/${id}/report`} className="btn-primary">
                <FileText className="h-4 w-4" /> Open report
              </Link>
            )}
            {(active || project.status === "awaiting_approval") && (
              <button className="btn-danger" disabled={busy} onClick={() => act(async () => setProject(await researchService.cancel(id)))}>
                <Ban className="h-4 w-4" /> Cancel run
              </button>
            )}
            {!active && (
              <button
                className="btn-ghost text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                disabled={busy}
                title="Delete research"
                aria-label="Delete research"
                onClick={() =>
                  window.confirm("Delete this research, its sources and all report versions permanently?") &&
                  act(async () => {
                    await researchService.remove(id);
                    navigate("/history");
                  })
                }
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      <nav className="mt-6 mb-6 flex gap-1 overflow-x-auto border-b border-slate-200 scrollbar-thin" aria-label="Project sections">
        {tabs.map(({ to, label, icon: Icon, count, end }) => (
          <NavLink
            key={label}
            to={to}
            end={end}
            className={({ isActive }) =>
              `-mb-px flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold whitespace-nowrap transition ${
                isActive ? "border-indigo-500 text-indigo-700" : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800"
              }`
            }
          >
            <Icon className="h-4 w-4" />
            {label}
            {count != null && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600 tabular-nums">{count}</span>}
          </NavLink>
        ))}
      </nav>

      {error && <div className="mb-4"><ErrorAlert message={error} /></div>}
      <Outlet />
    </ProjectContext.Provider>
  );
}
