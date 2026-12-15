import { useEffect, useRef } from "react";

const AGENTS = {
  planner: ["Planner", "text-sky-300 bg-sky-400/10"],
  researcher: ["Researcher", "text-indigo-300 bg-indigo-400/10"],
  extractor: ["Extractor", "text-violet-300 bg-violet-400/10"],
  verifier: ["Verifier", "text-emerald-300 bg-emerald-400/10"],
  analyst: ["Analyst", "text-amber-300 bg-amber-400/10"],
  perspectives: ["Perspectives", "text-orange-300 bg-orange-400/10"],
  reporter: ["Writer", "text-fuchsia-300 bg-fuchsia-400/10"],
  citation_validator: ["Citations", "text-teal-300 bg-teal-400/10"],
  system: ["System", "text-slate-300 bg-slate-400/10"],
};
const ALIASES = { research: "researcher", refine_queries: "researcher", gap_search: "researcher", extract: "extractor", verify: "verifier", analyze: "analyst", write_report: "reporter", validate_citations: "citation_validator" };
const LEVEL = { warning: "text-amber-300", error: "text-rose-300" };

export default function AgentLog({ logs, live }) {
  const box = useRef(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [logs.length]);

  return (
    <div className="theme-fixed overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 shadow-2xl shadow-slate-900/20">
      <div className="flex items-center justify-between border-b border-white/5 bg-white/[0.03] px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
          <span className="ml-3 font-mono text-xs text-slate-400">agent-activity.log</span>
        </div>
        {live && (
          <span className="flex items-center gap-1.5 text-xs font-medium text-emerald-400">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" /> LIVE
          </span>
        )}
      </div>
      <div ref={box} className="max-h-[28rem] space-y-1 overflow-y-auto p-4 font-mono text-[12.5px] leading-relaxed">
        {logs.length === 0 && <p className="text-slate-500">Waiting for agents to start…</p>}
        {logs.map((log) => {
          const [name, cls] = AGENTS[ALIASES[log.agent] || log.agent] || [log.agent, "text-slate-300 bg-slate-400/10"];
          return (
            <div key={log.id} className="flex animate-fade-in gap-3">
              <span className="shrink-0 text-slate-600">{new Date(log.created_at).toLocaleTimeString([], { hour12: false })}</span>
              <span className={`h-fit w-24 shrink-0 rounded px-1.5 text-center ${cls}`}>{name}</span>
              <span className={LEVEL[log.level] || "text-slate-200"}>{log.message}</span>
            </div>
          );
        })}
        {live && <span className="inline-block h-4 w-2 animate-pulse bg-slate-400" />}
      </div>
    </div>
  );
}
