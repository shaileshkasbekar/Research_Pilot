import { AlertTriangle, Ban, CheckCircle2, CircleDashed, CircleHelp, Clock, Loader2, PauseCircle, ShieldCheck, XCircle } from "lucide-react";

const STATUS = {
  queued: ["Queued", "bg-slate-100 text-slate-600 ring-slate-200", Clock],
  planning: ["Planning", "bg-sky-50 text-sky-700 ring-sky-200", Loader2],
  awaiting_approval: ["Needs approval", "bg-amber-50 text-amber-700 ring-amber-200", PauseCircle],
  running: ["Researching", "bg-indigo-50 text-indigo-700 ring-indigo-200", Loader2],
  completed: ["Completed", "bg-emerald-50 text-emerald-700 ring-emerald-200", CheckCircle2],
  failed: ["Failed", "bg-rose-50 text-rose-700 ring-rose-200", XCircle],
  cancelled: ["Cancelled", "bg-slate-100 text-slate-500 ring-slate-200", Ban],
};

export const VERIFICATION = {
  supported: { label: "Supported", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", bar: "bg-emerald-500", icon: ShieldCheck, hint: "Corroborated by an independent source" },
  partially_supported: { label: "Partially supported", cls: "bg-lime-50 text-lime-700 ring-lime-200", bar: "bg-lime-400", icon: CheckCircle2, hint: "Partly corroborated, or only by the same publisher" },
  contradicted: { label: "Contradicted", cls: "bg-rose-50 text-rose-700 ring-rose-200", bar: "bg-rose-500", icon: AlertTriangle, hint: "Another source states something incompatible" },
  unverified: { label: "Unverified", cls: "bg-slate-100 text-slate-600 ring-slate-200", bar: "bg-slate-300", icon: CircleHelp, hint: "Only the original source states this" },
};

const CREDIBILITY = {
  high: ["High credibility", "bg-emerald-50 text-emerald-700 ring-emerald-200", "bg-emerald-500"],
  medium: ["Medium credibility", "bg-amber-50 text-amber-700 ring-amber-200", "bg-amber-400"],
  low: ["Low credibility", "bg-rose-50 text-rose-700 ring-rose-200", "bg-rose-500"],
};

const base = "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset";

export function StatusBadge({ status }) {
  const [label, cls, Icon] = STATUS[status] || [status, "bg-slate-100 text-slate-600 ring-slate-200", CircleDashed];
  const spinning = status === "running" || status === "planning";
  return (
    <span className={`${base} ${cls}`}>
      <Icon className={`h-3.5 w-3.5 ${spinning ? "animate-spin" : ""}`} />
      {label}
    </span>
  );
}

export function VerificationBadge({ status }) {
  const v = VERIFICATION[status] || VERIFICATION.unverified;
  const Icon = v.icon;
  return (
    <span className={`${base} ${v.cls}`} title={v.hint}>
      <Icon className="h-3.5 w-3.5" />
      {v.label}
    </span>
  );
}

export function CredibilityBadge({ label, reason }) {
  const [text, cls, dot] = CREDIBILITY[label] || CREDIBILITY.medium;
  return (
    <span className={`${base} ${cls}`} title={reason || "Rule-based indicator of the publisher type"}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {text}
    </span>
  );
}

const DEPTH = { quick: "⚡ Quick", detailed: "🔎 Detailed", deep: "🧠 Deep" };

export function DepthBadge({ depth }) {
  return <span className={`${base} bg-surface text-slate-600 ring-slate-200`}>{DEPTH[depth] || depth}</span>;
}
