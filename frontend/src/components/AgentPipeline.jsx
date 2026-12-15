import { BadgeCheck, Check, Compass, Eye, FileSearch, Globe, PenLine, Scale, ShieldCheck } from "lucide-react";

export const STEPS = [
  { key: "planner", label: "Plan", agent: "Research Planner", icon: Compass },
  { key: "research", label: "Search", agent: "Web Researcher", icon: Globe },
  { key: "extract", label: "Extract", agent: "Evidence Extractor", icon: FileSearch },
  { key: "verify", label: "Verify", agent: "Fact Verifier", icon: ShieldCheck },
  { key: "analyze", label: "Analyze", agent: "Research Analyst", icon: Scale },
  { key: "perspectives", label: "Perspectives", agent: "Multi-Perspective Analyst", icon: Eye },
  { key: "write_report", label: "Write", agent: "Report Writer", icon: PenLine },
  { key: "validate_citations", label: "Cite-check", agent: "Citation Validator", icon: BadgeCheck },
];

// Loop-back nodes belong to the search step.
const ALIASES = { refine_queries: "research", gap_search: "research" };

/** Index of the step currently working (stage = last *finished* node). */
export function activeStepIndex(stage, status) {
  const done = STEPS.findIndex((s) => s.key === (ALIASES[stage] || stage));
  if (status === "completed") return STEPS.length;
  if (status === "awaiting_approval") return 1;
  if (status === "queued" || status === "planning") return Math.max(done, 0);
  return done + 1;
}

export default function AgentPipeline({ stage, status }) {
  const active = activeStepIndex(stage, status);
  const failed = status === "failed" || status === "cancelled";
  const running = !failed && !["completed", "awaiting_approval"].includes(status);

  return (
    <div className="overflow-x-auto pb-1">
      <ol className="flex min-w-[720px] items-start">
        {STEPS.map((step, i) => {
          const done = i < active;
          const current = i === active && running;
          const halted = i === active && failed;
          const Icon = step.icon;
          return (
            <li key={step.key} className="relative flex flex-1 flex-col items-center text-center">
              {i > 0 && (
                <div className="absolute top-6 right-1/2 h-0.5 w-full -translate-y-1/2 bg-slate-200">
                  <div
                    className={`h-full transition-all duration-700 ${
                      current
                        ? "w-full animate-flow bg-[linear-gradient(90deg,#6366f1_0_50%,#c4b5fd_50%_100%)] bg-[length:24px_100%]"
                        : done
                          ? "w-full bg-linear-to-r from-indigo-500 to-violet-500"
                          : "w-0"
                    }`}
                  />
                </div>
              )}
              <span className="relative z-10">
                {current && <span className="absolute inset-0 animate-ping-slow rounded-2xl bg-indigo-400/40" />}
                <span
                  className={`relative grid h-12 w-12 place-items-center rounded-2xl transition-all duration-500 ${
                    done
                      ? "bg-linear-to-br from-emerald-400 to-teal-500 text-white shadow-lg shadow-emerald-500/25"
                      : current
                        ? "scale-110 bg-linear-to-br from-indigo-500 to-violet-600 text-white shadow-xl shadow-indigo-500/40"
                        : halted
                          ? "bg-rose-100 text-rose-500 ring-2 ring-rose-200"
                          : "border border-slate-200 bg-surface text-slate-400"
                  }`}
                >
                  {done ? <Check className="h-5 w-5" strokeWidth={3} /> : <Icon className="h-5 w-5" />}
                </span>
              </span>
              <span className={`mt-3 text-sm font-semibold ${current ? "text-indigo-700" : done ? "text-slate-800" : "text-slate-400"}`}>
                {step.label}
              </span>
              <span className="hidden text-[11px] text-slate-400 md:block">
                {current ? "Working…" : done ? "Done" : halted ? "Stopped" : step.agent}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
