import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Ban,
  FileSearch,
  FileText,
  Globe2,
  LayoutGrid,
  Layers,
  ShieldCheck,
  Sparkles,
  Swords,
  Target,
  Timer,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AgentLog from "../components/AgentLog";
import AgentPipeline, { STEPS, activeStepIndex } from "../components/AgentPipeline";
import { DepthBadge, StatusBadge } from "../components/Badges";
import ClaimList from "../components/ClaimList";
import ErrorAlert from "../components/ErrorAlert";
import PlanApproval from "../components/PlanApproval";
import SourceList from "../components/SourceList";
import Spinner from "../components/Spinner";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";

const ACTIVE = ["queued", "planning", "running"];
const POLL_MS = 2500;

function useElapsed(start, end, running) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);
  const s = Math.max(0, Math.round(((end ? new Date(end).getTime() : now) - new Date(start).getTime()) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export default function WorkspacePage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("overview");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setProject(await researchService.get(id));
      setError("");
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const active = project && ACTIVE.includes(project.status);
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [active, load]);

  const elapsed = useElapsed(project?.created_at || Date.now(), project?.completed_at, active);

  const act = async (fn) => {
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (!project) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        {error ? <ErrorAlert message={error} onRetry={load} /> : <Spinner label="Loading research…" />}
      </div>
    );
  }

  const counts = project.claims.reduce((acc, c) => {
    const st = c.verification?.status;
    if (st) acc[st] = (acc[st] || 0) + 1;
    return acc;
  }, {});
  const stepIndex = activeStepIndex(project.current_stage, project.status);
  const currentStep = STEPS[Math.min(stepIndex, STEPS.length - 1)];

  const stats = [
    { label: "Sources", value: project.sources.length, icon: Globe2, tone: "text-sky-600 bg-sky-50" },
    { label: "Claims", value: project.claims.length, icon: FileSearch, tone: "text-violet-600 bg-violet-50" },
    { label: "Corroborated", value: (counts.supported || 0) + (counts.partially_supported || 0), icon: ShieldCheck, tone: "text-emerald-600 bg-emerald-50" },
    { label: "Contradictions", value: counts.contradicted || 0, icon: Swords, tone: "text-rose-600 bg-rose-50" },
    { label: active ? "Elapsed" : "Duration", value: elapsed, icon: Timer, tone: "text-amber-600 bg-amber-50" },
  ];

  const tabs = [
    ["overview", "Overview", LayoutGrid, null],
    ["sources", "Sources", Layers, project.sources.length],
    ["evidence", "Evidence", FileSearch, project.claims.length],
    ["activity", "Agent activity", Activity, null],
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6">
      {/* Header */}
      <div className="animate-fade-up">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-indigo-600">
          <ArrowLeft className="h-4 w-4" /> Dashboard
        </Link>
        <div className="mt-3 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h1 className="text-2xl font-extrabold sm:text-3xl">{project.topic}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-500">
              <StatusBadge status={project.status} />
              <DepthBadge depth={project.depth} />
              <span>· Started {new Date(project.created_at).toLocaleString()}</span>
            </div>
          </div>
          <div className="flex shrink-0 gap-2">
            {project.report_available && (
              <Link to={`/research/${id}/report`} className="btn-primary">
                <FileText className="h-4 w-4" /> View report
              </Link>
            )}
            {(active || project.status === "awaiting_approval") && (
              <button className="btn-danger" disabled={busy} onClick={() => act(async () => setProject(await researchService.cancel(id)))}>
                <Ban className="h-4 w-4" /> Cancel
              </button>
            )}
            {!active && (
              <button
                className="btn-ghost text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                disabled={busy}
                title="Delete research"
                onClick={() =>
                  window.confirm("Delete this research and its report permanently?") &&
                  act(async () => {
                    await researchService.remove(id);
                    navigate("/");
                  })
                }
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      <ErrorAlert message={error} />

      {/* Pipeline */}
      <section className="card relative overflow-hidden p-6 animate-fade-up [animation-delay:80ms]">
        {active && <div className="absolute inset-x-0 top-0 h-1 animate-shimmer bg-linear-to-r from-indigo-500 via-fuchsia-400 to-indigo-500 bg-[length:200%_100%]" />}
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold">Agent pipeline</h2>
            <p className="text-sm text-slate-500">
              {active
                ? `${currentStep.agent} is working. This page updates live; you can leave and come back.`
                : project.status === "completed"
                  ? "All agents finished. Your report is ready."
                  : project.status === "awaiting_approval"
                    ? "Paused: waiting for you to approve the research plan."
                    : project.status === "failed"
                      ? "The run stopped because of an error."
                      : "This research was cancelled."}
            </p>
          </div>
          {active && (
            <span className="flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-indigo-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-indigo-600" />
              </span>
              Live
            </span>
          )}
        </div>
        <AgentPipeline stage={project.current_stage} status={project.status} />
        <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-100 pt-6 sm:grid-cols-5">
          {stats.map(({ label, value, icon: Icon, tone }) => (
            <div key={label} className="flex items-center gap-3 rounded-xl bg-slate-50/70 p-3">
              <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${tone}`}>
                <Icon className="h-4.5 w-4.5" />
              </span>
              <div>
                <p className="font-display text-lg leading-none font-extrabold text-slate-900 tabular-nums">{value}</p>
                <p className="mt-1 text-[11px] font-medium text-slate-500">{label}</p>
              </div>
            </div>
          ))}
        </div>
        {project.status === "failed" && (
          <div className="mt-5">
            <ErrorAlert message={`Research failed: ${project.error_message || "unknown error"}`} />
          </div>
        )}
      </section>

      {project.status === "completed" && project.report_available && (
        <Link
          to={`/research/${id}/report`}
          className="theme-fixed group relative isolate flex animate-fade-up items-center justify-between gap-4 overflow-hidden rounded-2xl bg-linear-to-r from-indigo-600 via-violet-600 to-fuchsia-600 p-6 text-white shadow-xl shadow-indigo-500/25"
        >
          <div aria-hidden className="bg-dots absolute inset-0 -z-10 opacity-25" />
          <div className="flex items-center gap-4">
            <span className="grid h-12 w-12 place-items-center rounded-xl bg-white/15 backdrop-blur">
              <Sparkles className="h-6 w-6" />
            </span>
            <div>
              <p className="font-display text-lg font-bold">Your research report is ready</p>
              <p className="text-sm text-indigo-100">Executive summary, findings, contradictions and {project.sources.length} sources, with citations.</p>
            </div>
          </div>
          <ArrowRight className="h-6 w-6 shrink-0 transition group-hover:translate-x-1" />
        </Link>
      )}

      {project.status === "awaiting_approval" && <PlanApproval project={project} onApproved={setProject} />}

      {/* Tabs */}
      <div className="flex gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-surface p-1.5 shadow-sm">
        {tabs.map(([key, label, Icon, count]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold whitespace-nowrap transition ${
              tab === key ? "bg-slate-900 text-slate-50 shadow" : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
            }`}
          >
            <Icon className="h-4 w-4" />
            {label}
            {count != null && (
              <span className={`rounded-full px-2 py-0.5 text-[11px] ${tab === key ? "bg-white/15" : "bg-slate-100"}`}>{count}</span>
            )}
          </button>
        ))}
      </div>

      <div key={tab} className="animate-fade-in">
        {tab === "overview" && <Overview project={project} />}
        {tab === "sources" && <SourceList sources={project.sources} />}
        {tab === "evidence" && <ClaimList claims={project.claims} sources={project.sources} />}
        {tab === "activity" && <AgentLog logs={project.logs} live={active} />}
      </div>
    </div>
  );
}

function Overview({ project }) {
  if (!project.plan) {
    return (
      <div className="card p-10">
        <Spinner label="The Research Planner is analysing your topic…" />
      </div>
    );
  }
  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <section className="card space-y-5 p-6 lg:col-span-2">
        <div>
          <p className="eyebrow flex items-center gap-1.5"><Target className="h-3.5 w-3.5" /> Objective</p>
          <p className="mt-2 leading-relaxed text-slate-700">{project.plan.objective}</p>
        </div>
        {project.plan.scope && (
          <div>
            <p className="eyebrow">Scope</p>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{project.plan.scope}</p>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 capitalize">{project.plan.research_type} research</span>
          {project.plan.sections?.slice(0, 5).map((s) => (
            <span key={s} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">{s}</span>
          ))}
        </div>
      </section>
      <section className="card p-6 lg:col-span-3">
        <p className="eyebrow">Research questions</p>
        <ol className="mt-4 space-y-4">
          {project.questions.map((q) => (
            <li key={q.id} className="flex gap-4">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-linear-to-br from-indigo-500 to-violet-600 text-sm font-bold text-white shadow-md shadow-indigo-500/20">
                {q.position + 1}
              </span>
              <div className="min-w-0">
                <p className="font-medium text-slate-800">{q.question}</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {q.search_queries.map((s) => (
                    <span key={s} className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-500">{s}</span>
                  ))}
                </div>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
