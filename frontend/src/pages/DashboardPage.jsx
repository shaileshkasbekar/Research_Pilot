import { FileCheck2, FlaskConical, Globe2, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import Background from "../components/Background";
import ErrorAlert from "../components/ErrorAlert";
import NewResearchForm from "../components/NewResearchForm";
import ResearchHistory from "../components/ResearchHistory";
import { SkeletonList } from "../components/Spinner";
import { useAuth } from "../context/AuthContext";
import { getErrorMessage } from "../services/api";
import { healthService, researchService } from "../services/researchService";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [projects, setProjects] = useState(null);
  const [error, setError] = useState("");
  const [health, setHealth] = useState(null);

  const load = useCallback(() => {
    setError("");
    researchService.list().then(setProjects).catch((err) => setError(getErrorMessage(err)));
  }, []);

  useEffect(() => {
    load();
    healthService.check().then(setHealth).catch(() => {});
  }, [load]);

  const list = projects || [];
  const sum = (fn) => list.reduce((acc, p) => acc + (fn(p) || 0), 0);
  const stats = [
    { label: "Research runs", value: list.length, icon: FlaskConical, tone: "from-indigo-500 to-violet-600" },
    { label: "Reports ready", value: list.filter((p) => p.report_available).length, icon: FileCheck2, tone: "from-emerald-500 to-teal-600" },
    { label: "Sources analysed", value: sum((p) => p.metrics?.sources), icon: Globe2, tone: "from-sky-500 to-blue-600" },
    {
      label: "Claims corroborated",
      value: sum((p) => (p.metrics?.verification?.supported || 0) + (p.metrics?.verification?.partially_supported || 0)),
      icon: ShieldCheck,
      tone: "from-fuchsia-500 to-pink-600",
    },
  ];

  return (
    <div className="-mt-16">
      <section className="relative isolate overflow-hidden pt-28 pb-10">
        <Background />
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="animate-fade-up">
            <p className="eyebrow">{greeting()}</p>
            <h1 className="mt-2 text-3xl font-extrabold sm:text-4xl">
              Hi {user.full_name.split(" ")[0]}, what are we <span className="text-gradient">researching</span> today?
            </h1>
            <p className="mt-3 max-w-2xl text-slate-600">
              Your AI agents will plan, search, verify claims across sources and write a fully cited report.
            </p>
          </div>
          {health && !health.llm_configured && (
            <div className="mt-6">
              <ErrorAlert message="The backend has no GROQ_API_KEY configured. Add it to backend/.env and restart the API before starting research." />
            </div>
          )}
          <div id="new" className="mt-8 scroll-mt-24 animate-fade-up [animation-delay:100ms]">
            <NewResearchForm />
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-6xl space-y-10 px-4 pb-20 sm:px-6">
        {list.length > 0 && (
          <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {stats.map(({ label, value, icon: Icon, tone }) => (
              <div key={label} className="card flex items-center gap-4 p-5">
                <span className={`grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-linear-to-br ${tone} text-white shadow-lg shadow-slate-900/10`}>
                  <Icon className="h-5.5 w-5.5" />
                </span>
                <div>
                  <p className="font-display text-2xl font-extrabold text-slate-900">{value}</p>
                  <p className="text-xs font-medium text-slate-500">{label}</p>
                </div>
              </div>
            ))}
          </section>
        )}

        <section>
          <div className="mb-4 flex items-end justify-between">
            <div>
              <h2 className="text-xl font-bold">Your research</h2>
              <p className="text-sm text-slate-500">Everything you've investigated, in one place.</p>
            </div>
          </div>
          <ErrorAlert message={error} onRetry={load} />
          {projects === null && !error ? <SkeletonList rows={2} /> : projects && <ResearchHistory projects={projects} />}
        </section>
      </div>
    </div>
  );
}
