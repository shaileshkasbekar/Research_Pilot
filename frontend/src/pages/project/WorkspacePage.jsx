import {
  ArrowRight,
  Brain,
  Briefcase,
  CheckCircle2,
  Cpu,
  FileSearch,
  Globe2,
  Loader2,
  Plus,
  Radio,
  Scale,
  Search,
  ShieldCheck,
  Sparkles,
  Swords,
  Target,
  Telescope,
  Timer,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import AgentLog from "../../components/AgentLog";
import AgentPipeline from "../../components/AgentPipeline";
import CitedText from "../../components/CitedText";
import ErrorAlert from "../../components/ErrorAlert";
import PlanApproval from "../../components/PlanApproval";
import SchedulePanel from "../../components/SchedulePanel";
import Spinner from "../../components/Spinner";
import { formatDuration } from "../../components/ui";
import { getErrorMessage } from "../../services/api";
import { researchService, statsService } from "../../services/researchService";
import { useProject } from "./ProjectLayout";

function useElapsed(startIso, endIso, running) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);
  if (!startIso) return null;
  return Math.max(0, ((endIso ? new Date(endIso).getTime() : now) - new Date(startIso).getTime()) / 1000);
}

function LiveExecution() {
  const { project, progress, active, liveMode } = useProject();
  const followUpRunning = active && project.follow_up?.status === "queued";
  const start = followUpRunning ? project.follow_up.requested_at : project.created_at;
  const elapsed = useElapsed(start, active ? null : project.completed_at, active);
  const counts = progress?.counts || {
    sources: project.sources.length,
    claims: project.claims.length,
    verified: project.claims.filter((c) => c.verification).length,
  };
  const status = progress?.status || project.status;
  const stage = progress?.current_stage ?? project.current_stage;
  const verif = project.claims.reduce((acc, c) => {
    const st = c.verification?.status;
    if (st) acc[st] = (acc[st] || 0) + 1;
    return acc;
  }, {});

  const stats = [
    { label: "Sources", value: counts.sources, icon: Globe2, tone: "text-sky-600 bg-sky-50" },
    { label: "Claims", value: counts.claims, icon: FileSearch, tone: "text-violet-600 bg-violet-50" },
    { label: "Checked", value: counts.verified, icon: ShieldCheck, tone: "text-emerald-600 bg-emerald-50" },
    { label: "Contradictions", value: verif.contradicted || 0, icon: Swords, tone: "text-rose-600 bg-rose-50" },
    { label: active ? "Elapsed" : "Duration", value: formatDuration(active ? elapsed : project.metrics?.duration_seconds ?? elapsed), icon: Timer, tone: "text-amber-600 bg-amber-50" },
  ];

  return (
    <section className="card relative overflow-hidden p-6">
      {active && <div className="absolute inset-x-0 top-0 h-1 animate-shimmer bg-linear-to-r from-indigo-500 via-fuchsia-400 to-indigo-500 bg-[length:200%_100%]" />}
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-bold">{followUpRunning
              ? `${project.follow_up.kind === "refresh" ? "Scheduled refresh" : "Follow-up research"} · round ${project.follow_up.round}`
              : "Live execution"}</h2>
          <p className="text-sm text-slate-500">
            {active
              ? progress
                ? `${progress.stage_label} · step ${Math.min(progress.stage_index + 1, progress.stage_count)} of ${progress.stage_count}`
                : "Connecting to the live stream…"
              : status === "completed"
                ? "All agents finished."
                : status === "awaiting_approval"
                  ? "Paused: waiting for you to approve the research plan."
                  : status === "failed"
                    ? "The run stopped because of an error."
                    : "This research was cancelled."}
          </p>
        </div>
        {active && (
          <span
            className="flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700"
            title={liveMode === "sse" ? "Updates are pushed by the server (Server-Sent Events)" : "Updates are fetched every few seconds"}
          >
            <Radio className="h-3.5 w-3.5" />
            {liveMode === "sse" ? "Live · streaming" : liveMode === "polling" ? "Live · polling" : "Connecting"}
          </span>
        )}
      </div>
      <AgentPipeline stage={stage} status={status} />
      {active && progress && (
        <div className="mt-6">
          <div className="mb-1.5 flex justify-between text-xs text-slate-500">
            <span>Workflow steps completed</span>
            <span className="font-semibold text-slate-700 tabular-nums">{progress.percent}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={progress.percent} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full rounded-full bg-linear-to-r from-indigo-500 to-violet-500 transition-all duration-700" style={{ width: `${progress.percent}%` }} />
          </div>
          <p className="mt-1.5 text-[11px] text-slate-400">
            Based on the last finished workflow step reported by the server. Search loops can move it back.
          </p>
        </div>
      )}
      <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-100 pt-6 sm:grid-cols-5">
        {stats.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="flex items-center gap-3 rounded-xl bg-slate-50/70 p-3">
            <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${tone}`}>
              <Icon className="h-4 w-4" />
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
      {project.status === "completed" && project.error_message && (
        <div className="mt-5">
          <ErrorAlert message={project.error_message} />
        </div>
      )}
    </section>
  );
}

function PlanOverview() {
  const { project } = useProject();
  // Questions added by the most recent follow-up round are labelled.
  const followUpPositions = new Set(project.follow_up?.question_positions || []);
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
          {project.plan.research_type && (
            <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 capitalize">{project.plan.research_type} research</span>
          )}
          {project.plan.sections?.slice(0, 5).map((s) => (
            <span key={s} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">{s}</span>
          ))}
        </div>
      </section>
      <section className="card p-6 lg:col-span-3">
        <p className="eyebrow">Research questions</p>
        <ol className="mt-4 space-y-4">
          {project.questions.map((q, i) => (
            <li key={q.id} className="flex gap-4">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-linear-to-br from-indigo-500 to-violet-600 text-sm font-bold text-white">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="font-medium text-slate-800">
                  {q.question}
                  {followUpPositions.has(q.position) && (
                    <span className="ml-2 rounded-full bg-violet-50 px-2 py-0.5 align-middle text-[10px] font-semibold text-violet-700">follow-up</span>
                  )}
                </p>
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

const PERSPECTIVES = [
  { key: "technical", label: "Technical", icon: Cpu, tone: "from-sky-500 to-blue-600" },
  { key: "business", label: "Business", icon: Briefcase, tone: "from-amber-500 to-orange-600" },
  { key: "ethical", label: "Ethical", icon: Scale, tone: "from-emerald-500 to-teal-600" },
  { key: "critical", label: "Critical", icon: Brain, tone: "from-rose-500 to-pink-600" },
];
const CONFIDENCE = {
  high: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  medium: "bg-amber-50 text-amber-700 ring-amber-200",
  low: "bg-slate-100 text-slate-600 ring-slate-200",
};

export function PerspectivesPanel({ perspectives, sources }) {
  if (!perspectives) return null;
  return (
    <section>
      <div className="mb-4">
        <h2 className="text-lg font-bold">Multi-perspective analysis</h2>
        <p className="text-sm text-slate-500">
          The same verified evidence viewed four ways. Evidence level reflects how much cited, verified evidence backs each view.
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {PERSPECTIVES.map(({ key, label, icon: Icon, tone }) => {
          const v = perspectives[key] || {};
          return (
            <article key={key} className="card p-5">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className={`grid h-9 w-9 place-items-center rounded-xl bg-linear-to-br text-white ${tone}`}>
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                  <h3 className="font-bold">{label}</h3>
                </div>
                <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${CONFIDENCE[v.confidence] || CONFIDENCE.low}`}>
                  Evidence: {v.confidence || "low"}
                </span>
              </div>
              {v.confidence_note && <p className="mt-2 text-xs text-slate-400">{v.confidence_note}</p>}
              <CitedText text={v.summary} sources={sources} className="mt-3 text-sm leading-relaxed" />
              {v.key_points?.length > 0 && <CitedText text={v.key_points.map((k) => `- ${k}`).join("\n")} sources={sources} className="mt-2 text-sm" />}
            </article>
          );
        })}
      </div>
      {(perspectives.agreements?.length > 0 || perspectives.disagreements?.length > 0) && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          {perspectives.agreements?.length > 0 && (
            <div className="rounded-2xl bg-emerald-50/60 p-5 ring-1 ring-emerald-100">
              <p className="text-sm font-bold text-emerald-800">Where the perspectives agree</p>
              <CitedText text={perspectives.agreements.map((a) => `- ${a}`).join("\n")} sources={sources} className="mt-2 text-sm" />
            </div>
          )}
          {perspectives.disagreements?.length > 0 && (
            <div className="rounded-2xl bg-amber-50/60 p-5 ring-1 ring-amber-100">
              <p className="text-sm font-bold text-amber-800">Tensions and trade-offs</p>
              <CitedText text={perspectives.disagreements.map((d) => `- ${d}`).join("\n")} sources={sources} className="mt-2 text-sm" />
            </div>
          )}
        </div>
      )}
    </section>
  );
}

const COVERAGE = {
  strong: ["Strong", "bg-emerald-500"],
  moderate: ["Moderate", "bg-sky-500"],
  weak: ["Weak", "bg-amber-400"],
  none: ["No evidence", "bg-rose-500"],
};

export function GapPanel({ gaps, llmGaps = [] }) {
  if (!gaps && !llmGaps.length) return null;
  return (
    <section>
      <div className="mb-4">
        <h2 className="text-lg font-bold">Research gap intelligence</h2>
        <p className="text-sm text-slate-500">
          Computed from real evidence coverage: how many claims answer each question, how well they are verified, and how many independent domains back them.
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        {gaps?.questions?.length > 0 && (
          <div className="card overflow-x-auto lg:col-span-3">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 text-left font-semibold">Question</th>
                  <th className="px-2 py-2.5 text-right font-semibold">Claims</th>
                  <th className="px-2 py-2.5 text-right font-semibold">Supported</th>
                  <th className="px-2 py-2.5 text-right font-semibold">Domains</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Coverage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {gaps.questions.map((q) => {
                  const [label, dot] = COVERAGE[q.coverage] || COVERAGE.none;
                  return (
                    <tr key={q.index}>
                      <td className="px-4 py-2.5 text-slate-700">{q.question}</td>
                      <td className="px-2 py-2.5 text-right tabular-nums">{q.claims}</td>
                      <td className="px-2 py-2.5 text-right tabular-nums">{q.supported}</td>
                      <td className="px-2 py-2.5 text-right tabular-nums">{q.independent_domains}</td>
                      <td className="px-4 py-2.5">
                        <span className="flex items-center gap-1.5 text-xs font-medium whitespace-nowrap text-slate-700">
                          <span className={`h-2 w-2 rounded-full ${dot}`} /> {label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="space-y-4 lg:col-span-2">
          {llmGaps.length > 0 && (
            <div className="card p-5">
              <p className="text-sm font-bold text-slate-900">Gaps identified by the analyst</p>
              <ul className="mt-2 space-y-1.5 text-sm text-slate-600">
                {llmGaps.map((g) => <li key={g} className="flex gap-2"><Telescope className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />{g}</li>)}
              </ul>
            </div>
          )}
          {gaps?.single_source_claims?.length > 0 && (
            <div className="card p-5">
              <p className="text-sm font-bold text-slate-900">Key figures backed by one source only</p>
              <ul className="mt-2 space-y-1.5 text-sm text-slate-600">
                {gaps.single_source_claims.slice(0, 4).map((c) => <li key={c.claim}>“{c.claim}” <span className="font-mono text-xs text-indigo-500">[{c.source}]</span></li>)}
              </ul>
            </div>
          )}
          {gaps?.snippet_only_share != null && gaps.snippet_only_share > 0 && (
            <p className="rounded-xl bg-amber-50/70 p-3 text-xs text-amber-800 ring-1 ring-amber-100">
              {Math.round(gaps.snippet_only_share * 100)}% of sources could only be read as search snippets.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

function FollowUpPanel() {
  const { project, setProject } = useProject();
  const suggestions = (project.analysis?.follow_up_questions || []).filter(
    (q) => !project.questions.some((x) => x.question.toLowerCase() === q.toLowerCase()),
  );
  const [selected, setSelected] = useState([]);
  const [custom, setCustom] = useState("");
  const [limit, setLimit] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    statsService.usage().then((u) => setLimit(u.follow_ups_per_project)).catch(() => {});
  }, []);

  const toggle = (q) => setSelected((s) => (s.includes(q) ? s.filter((x) => x !== q) : s.length < 5 ? [...s, q] : s));
  const addCustom = () => {
    const q = custom.trim();
    if (q.length >= 5 && !selected.includes(q) && selected.length < 5) setSelected((s) => [...s, q]);
    setCustom("");
  };
  // Scheduled refreshes do not count against the user's own follow-up rounds.
  const used = (project.follow_up_round || 0) - (project.refresh_count || 0);
  const remaining = limit == null ? null : limit - used;
  const rounds = project.metrics?.follow_up_rounds || [];

  const start = async () => {
    setSaving(true);
    setError("");
    try {
      setProject(await researchService.followUp(project.id, selected));
      setSelected([]);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="card overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 p-6">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold"><Sparkles className="h-5 w-5 text-violet-500" /> Continue with follow-up research</h2>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Pick up to 5 questions. The agents search only for them, keep all existing evidence, re-check unverified claims, and create a new report version that records what changed.
          </p>
        </div>
        {remaining != null && (
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            {Math.max(remaining, 0)} of {limit} rounds left
          </span>
        )}
      </div>
      <div className="space-y-4 p-6">
        {suggestions.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-semibold tracking-wide text-slate-400 uppercase">Suggested by the analyst</p>
            <div className="flex flex-wrap gap-2">
              {suggestions.map((q) => (
                <button
                  key={q}
                  onClick={() => toggle(q)}
                  className={`rounded-xl px-3 py-2 text-left text-sm transition ${
                    selected.includes(q) ? "bg-indigo-600 text-white shadow" : "bg-slate-100 text-slate-700 hover:bg-indigo-50 hover:text-indigo-700"
                  }`}
                >
                  {selected.includes(q) ? <CheckCircle2 className="mr-1.5 inline h-4 w-4" /> : <Plus className="mr-1.5 inline h-4 w-4" />}
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="flex gap-2">
          <input
            className="input"
            placeholder="Or write your own follow-up question…"
            value={custom}
            maxLength={400}
            onChange={(e) => setCustom(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addCustom())}
          />
          <button className="btn-secondary shrink-0" onClick={addCustom} disabled={custom.trim().length < 5}>
            <Plus className="h-4 w-4" /> Add
          </button>
        </div>
        {selected.filter((q) => !suggestions.includes(q)).length > 0 && (
          <ul className="flex flex-wrap gap-2">
            {selected.filter((q) => !suggestions.includes(q)).map((q) => (
              <li key={q} className="flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-sm text-white">
                {q}
                <button onClick={() => toggle(q)} aria-label={`Remove ${q}`}><X className="h-3.5 w-3.5" /></button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-slate-500">{selected.length}/5 selected</p>
          <button className="btn-primary" disabled={!selected.length || saving || remaining === 0} onClick={start}>
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            {saving ? "Starting…" : "Run follow-up research"}
          </button>
        </div>
        <ErrorAlert message={error} />
        {rounds.length > 0 && (
          <div className="border-t border-slate-100 pt-4">
            <p className="mb-2 text-xs font-semibold tracking-wide text-slate-400 uppercase">Previous rounds</p>
            <ul className="space-y-1.5 text-sm text-slate-600">
              {rounds.map((r) => (
                <li key={r.round}>
                  Round {r.round}{r.kind === "refresh" ? " (scheduled refresh)" : ""}: +{r.sources_added} sources, +{r.claims_added} claims in {formatDuration(r.duration_seconds)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

export default function WorkspacePage() {
  const { project, setProject, logs, active } = useProject();
  const [report, setReport] = useState(null);
  const sources = useMemo(() => Object.fromEntries(project.sources.map((s) => [s.citation_number, s])), [project.sources]);

  useEffect(() => {
    if (project.report_available && !active) researchService.report(project.id).then(setReport).catch(() => setReport(null));
  }, [project.id, project.report_available, project.follow_up_round, active]);

  return (
    <div className="space-y-8">
      <LiveExecution />

      {project.status === "awaiting_approval" && <PlanApproval project={project} onApproved={setProject} />}

      {project.report_available && !active && (
        <Link
          to={`/research/${project.id}/report`}
          className="theme-fixed group relative isolate flex items-center justify-between gap-4 overflow-hidden rounded-2xl bg-linear-to-r from-indigo-600 via-violet-600 to-fuchsia-600 p-6 text-white shadow-xl shadow-indigo-500/25"
        >
          <div aria-hidden className="bg-dots absolute inset-0 -z-10 opacity-25" />
          <div>
            <p className="font-display text-lg font-bold">
              Report ready{report ? ` · version ${report.version}` : ""}
              {report?.origin === "follow_up" ? " (follow-up)" : report?.origin === "refresh" ? " (scheduled refresh)" : ""}
            </p>
            <p className="text-sm text-indigo-100">
              {report?.changes
                ? `${report.changes.summary.claims_added} new claims and ${report.changes.summary.sources_added} new sources since version ${report.changes.previous_version}.`
                : `Executive summary, findings, contradictions and ${project.sources.length} sources with citations.`}
            </p>
          </div>
          <ArrowRight className="h-6 w-6 shrink-0 transition group-hover:translate-x-1" />
        </Link>
      )}

      <PlanOverview />

      {!active && project.perspectives && <PerspectivesPanel perspectives={project.perspectives} sources={sources} />}
      {!active && report && <GapPanel gaps={report.content.gap_analysis} llmGaps={report.content.research_gaps || []} />}
      {project.status === "completed" && project.report_available && <FollowUpPanel />}
      {project.report_available && !active && <SchedulePanel project={project} onChange={setProject} />}

      <section>
        <h2 className="mb-4 text-lg font-bold">Agent activity</h2>
        <AgentLog logs={logs} live={active} />
      </section>
    </div>
  );
}
