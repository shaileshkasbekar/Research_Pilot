import { FileSearch, Quote } from "lucide-react";
import { useMemo, useState } from "react";
import { VERIFICATION, VerificationBadge } from "./Badges";
import { linkProps } from "../utils/sources";

const FILTERS = ["all", "supported", "partially_supported", "contradicted", "unverified"];
const ACCENT = {
  supported: "border-l-emerald-400",
  partially_supported: "border-l-lime-400",
  contradicted: "border-l-rose-400",
  unverified: "border-l-slate-300",
};

export default function ClaimList({ claims, sources }) {
  const [filter, setFilter] = useState("all");
  const byNumber = useMemo(() => Object.fromEntries(sources.map((s) => [s.citation_number, s])), [sources]);
  const counts = useMemo(() => {
    const c = { all: claims.length };
    claims.forEach((cl) => {
      const st = cl.verification?.status || "pending";
      c[st] = (c[st] || 0) + 1;
    });
    return c;
  }, [claims]);
  const visible = filter === "all" ? claims : claims.filter((c) => c.verification?.status === filter);

  if (!claims.length) {
    return (
      <div className="card flex flex-col items-center py-14 text-center text-sm text-slate-500">
        <FileSearch className="h-8 w-8 text-slate-300" />
        <p className="mt-3">No evidence extracted yet.</p>
      </div>
    );
  }

  const link = (n) =>
    byNumber[n] ? (
      <a key={n} {...linkProps(byNumber[n].url)} title={byNumber[n].title} className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100">
        {n}
      </a>
    ) : (
      <span key={n} className="font-mono text-[11px]">{n}</span>
    );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
              filter === f ? "bg-slate-900 text-slate-50 shadow" : "bg-surface text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {f !== "all" && <span className={`h-2 w-2 rounded-full ${VERIFICATION[f].bar}`} />}
            {f === "all" ? "All" : VERIFICATION[f].label}
            <span className={filter === f ? "text-slate-400" : "text-slate-400"}>{counts[f] || 0}</span>
          </button>
        ))}
      </div>
      <ul className="space-y-3">
        {visible.map((c) => (
          <li key={c.id} className={`card border-l-4 p-5 ${ACCENT[c.verification?.status] || "border-l-slate-200"}`}>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
              <p className="font-medium text-slate-900">{c.claim}</p>
              {c.verification ? <VerificationBadge status={c.verification.status} /> : <span className="text-xs text-slate-400">Pending</span>}
            </div>
            <blockquote className="mt-3 flex gap-2 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
              <Quote className="mt-0.5 h-4 w-4 shrink-0 text-slate-300" />
              <span className="italic">
                {c.supporting_quote} <span className="not-italic">{link(c.source_number)}</span>
              </span>
            </blockquote>
            {c.verification && (
              <div className="mt-3 space-y-2 text-xs text-slate-500">
                {c.verification.explanation && <p>{c.verification.explanation}</p>}
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium text-slate-600">Supporting</span>
                  {c.verification.supporting_sources.map(link)}
                  {c.verification.contradicting_sources.length > 0 && (
                    <>
                      <span className="ml-3 font-medium text-rose-600">Contradicting</span>
                      {c.verification.contradicting_sources.map(link)}
                    </>
                  )}
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
