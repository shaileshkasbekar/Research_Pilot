import { CalendarDays, ExternalLink, Globe } from "lucide-react";
import { CredibilityBadge } from "./Badges";
import { linkProps } from "../utils/sources";

const PALETTE = ["from-indigo-500 to-violet-600", "from-sky-500 to-blue-600", "from-emerald-500 to-teal-600", "from-amber-500 to-orange-600", "from-fuchsia-500 to-pink-600", "from-rose-500 to-red-600"];

export function DomainAvatar({ domain, className = "h-10 w-10 text-sm" }) {
  const hash = [...(domain || "?")].reduce((a, c) => a + c.charCodeAt(0), 0);
  return (
    <span className={`grid shrink-0 place-items-center rounded-xl bg-linear-to-br font-bold text-white uppercase shadow-sm ${PALETTE[hash % PALETTE.length]} ${className}`}>
      {(domain || "?")[0]}
    </span>
  );
}

export default function SourceList({ sources }) {
  if (!sources.length) {
    return (
      <div className="card flex flex-col items-center py-14 text-center text-sm text-slate-500">
        <Globe className="h-8 w-8 text-slate-300" />
        <p className="mt-3">No sources collected yet. The Web Researcher will add them here.</p>
      </div>
    );
  }
  return (
    <ul className="grid gap-4 lg:grid-cols-2">
      {sources.map((s, i) => (
        <li key={s.id} className="animate-fade-up" style={{ animationDelay: `${Math.min(i, 10) * 30}ms` }}>
          <a {...linkProps(s.url)} className="card card-hover group flex h-full gap-4 p-5">
            <DomainAvatar domain={s.domain} />
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-2">
                <p className="line-clamp-2 font-semibold text-slate-900 group-hover:text-indigo-700">
                  <span className="mr-1.5 font-mono text-xs text-indigo-500">[{s.citation_number}]</span>
                  {s.title}
                </p>
                {s.source_type !== "uploaded" && <ExternalLink className="h-4 w-4 shrink-0 text-slate-300 group-hover:text-indigo-500" />}
              </div>
              <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                <span>{s.domain}</span>
                {s.published_date && <span className="flex items-center gap-1"><CalendarDays className="h-3 w-3" />{s.published_date}</span>}
              </p>
              {s.snippet && <p className="mt-2 line-clamp-2 text-sm text-slate-600">{s.snippet}</p>}
              <div className="mt-3 flex flex-wrap gap-2">
                <CredibilityBadge label={s.credibility_label} reason={s.credibility_reason} />
                {s.source_type === "uploaded" && (
                  <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-medium text-violet-700 ring-1 ring-violet-200 ring-inset">Your document</span>
                )}
                {s.fetch_status === "snippet" && (
                  <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700 ring-1 ring-amber-200 ring-inset">Snippet only</span>
                )}
              </div>
            </div>
          </a>
        </li>
      ))}
    </ul>
  );
}
