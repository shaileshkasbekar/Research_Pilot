import { CalendarDays, ChevronDown, ExternalLink, Globe, Search, User } from "lucide-react";
import { useMemo, useState } from "react";
import { CredibilityBadge, VerificationBadge } from "../../components/Badges";
import { DomainAvatar } from "../../components/SourceList";
import { EmptyState, Pagination } from "../../components/ui";
import { useProject } from "./ProjectLayout";
import { linkProps } from "../../utils/sources";

const FACTORS = [
  ["domain", "Publisher reputation"],
  ["recency", "Recency"],
  ["author", "Authorship"],
  ["source_type", "Primary vs secondary"],
  ["evidence_quality", "Evidence quality"],
  ["independence", "Independence"],
];
const TYPE_LABEL = { primary: "Primary source", secondary: "Secondary source", uploaded: "Your document", unknown: "Type unknown" };
const PAGE = 12;

function FactorBars({ evaluation }) {
  if (!evaluation?.factors) {
    return <p className="text-xs text-slate-400">Detailed evaluation is not available for sources collected before version 2.0.</p>;
  }
  return (
    <div className="space-y-2.5">
      {FACTORS.map(([key, label]) => {
        const f = evaluation.factors[key];
        if (!f) return null;
        return (
          <div key={key}>
            <div className="flex items-baseline justify-between gap-3 text-xs">
              <span className="font-medium text-slate-700">
                {label} <span className="font-normal text-slate-400">· weight {Math.round((evaluation.weights?.[key] || 0) * 100)}%</span>
              </span>
              <span className="font-semibold text-slate-900 tabular-nums">{Math.round(f.score * 100)}</span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-slate-100">
              <div className="h-1.5 rounded-full bg-linear-to-r from-indigo-500 to-violet-500" style={{ width: `${f.score * 100}%` }} />
            </div>
            <p className="mt-0.5 text-[11px] text-slate-500">{f.reason}</p>
          </div>
        );
      })}
      <p className="pt-1 text-[11px] text-slate-400">
        Rule-based indicators of source quality, shown with their reasons. They do not decide whether a claim is true.
      </p>
    </div>
  );
}

function SourceCard({ source, claims, supports, contradicts }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="card">
      <div className="flex gap-4 p-5">
        <DomainAvatar domain={source.domain} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <a {...linkProps(source.url)} className="group line-clamp-2 font-semibold text-slate-900 hover:text-indigo-700">
              <span className="mr-1.5 font-mono text-xs text-indigo-500">[{source.citation_number}]</span>
              {source.title}
              <ExternalLink className="ml-1 inline h-3.5 w-3.5 text-slate-300 group-hover:text-indigo-500" />
            </a>
            <span className="shrink-0 font-display text-lg font-extrabold text-slate-900 tabular-nums" title="Overall evaluation score">
              {Math.round(source.credibility_score * 100)}
            </span>
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            <span className="flex items-center gap-1"><Globe className="h-3 w-3" />{source.domain}</span>
            {source.published_date && <span className="flex items-center gap-1"><CalendarDays className="h-3 w-3" />{source.published_date}</span>}
            {source.author && <span className="flex items-center gap-1"><User className="h-3 w-3" />{source.author}</span>}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <CredibilityBadge label={source.credibility_label} reason={source.credibility_reason} />
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">{TYPE_LABEL[source.source_type] || TYPE_LABEL.unknown}</span>
            {source.fetch_status === "snippet" && (
              <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700 ring-1 ring-amber-200 ring-inset">Snippet only</span>
            )}
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600">
              {claims.length} claims · supports {supports.length} · contradicts {contradicts.length}
            </span>
          </div>
        </div>
      </div>
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-center gap-1 border-t border-slate-100 py-2 text-xs font-semibold text-slate-500 hover:bg-slate-50 hover:text-slate-800"
        aria-expanded={open}
      >
        {open ? "Hide details" : "Evaluation & evidence"} <ChevronDown className={`h-3.5 w-3.5 transition ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="grid gap-6 border-t border-slate-100 p-5 md:grid-cols-2">
          <div>
            <p className="mb-3 text-xs font-bold tracking-wide text-slate-400 uppercase">How this source was evaluated</p>
            <FactorBars evaluation={source.evaluation} />
          </div>
          <div className="space-y-4">
            {source.found_by_query && (
              <p className="text-xs text-slate-500">Found by search: <span className="font-mono">{source.found_by_query}</span></p>
            )}
            {[
              ["Claims extracted from this source", claims],
              ["Claims this source corroborates", supports],
              ["Claims this source contradicts", contradicts],
            ].map(([title, list]) =>
              list.length ? (
                <div key={title}>
                  <p className="mb-2 text-xs font-bold tracking-wide text-slate-400 uppercase">{title}</p>
                  <ul className="space-y-2">
                    {list.slice(0, 6).map((c) => (
                      <li key={c.id} className="flex items-start justify-between gap-2 text-sm text-slate-700">
                        <span>{c.claim}</span>
                        {c.verification && <VerificationBadge status={c.verification.status} />}
                      </li>
                    ))}
                    {list.length > 6 && <li className="text-xs text-slate-400">and {list.length - 6} more</li>}
                  </ul>
                </div>
              ) : null,
            )}
          </div>
        </div>
      )}
    </li>
  );
}

export default function EvidencePage() {
  const { project } = useProject();
  const [q, setQ] = useState("");
  const [cred, setCred] = useState("all");
  const [type, setType] = useState("all");
  const [sort, setSort] = useState("number");
  const [page, setPage] = useState(1);

  const links = useMemo(() => {
    const out = {};
    project.sources.forEach((s) => (out[s.citation_number] = { claims: [], supports: [], contradicts: [] }));
    project.claims.forEach((c) => {
      out[c.source_number]?.claims.push(c);
      c.verification?.supporting_sources.forEach((n) => n !== c.source_number && out[n]?.supports.push(c));
      c.verification?.contradicting_sources.forEach((n) => out[n]?.contradicts.push(c));
    });
    return out;
  }, [project.sources, project.claims]);

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const list = project.sources.filter(
      (s) =>
        (cred === "all" || s.credibility_label === cred) &&
        (type === "all" || (s.source_type || "unknown") === type) &&
        (!needle || `${s.title} ${s.domain} ${s.snippet || ""}`.toLowerCase().includes(needle)),
    );
    const sorters = {
      number: (a, b) => a.citation_number - b.citation_number,
      score: (a, b) => b.credibility_score - a.credibility_score,
      claims: (a, b) => links[b.citation_number].claims.length - links[a.citation_number].claims.length,
    };
    return [...list].sort(sorters[sort]);
  }, [project.sources, q, cred, type, sort, links]);

  if (!project.sources.length) {
    return <EmptyState icon={Globe} title="No sources yet">The Web Researcher adds sources here as it reads them.</EmptyState>;
  }
  const set = (fn) => (e) => {
    fn(e.target.value);
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search sources by title, domain or text…" value={q} onChange={set(setQ)} aria-label="Search sources" />
        </div>
        <div className="flex flex-wrap gap-2">
          <select className="input w-auto" value={cred} onChange={set(setCred)} aria-label="Credibility">
            <option value="all">All credibility</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select className="input w-auto" value={type} onChange={set(setType)} aria-label="Source type">
            <option value="all">All types</option>
            <option value="primary">Primary</option>
            <option value="secondary">Secondary</option>
            <option value="uploaded">Your documents</option>
            <option value="unknown">Unknown</option>
          </select>
          <select className="input w-auto" value={sort} onChange={set(setSort)} aria-label="Sort">
            <option value="number">Sort: citation number</option>
            <option value="score">Sort: evaluation score</option>
            <option value="claims">Sort: claims extracted</option>
          </select>
        </div>
      </div>
      <p className="text-sm text-slate-500">{visible.length} of {project.sources.length} sources</p>
      {visible.length === 0 ? (
        <EmptyState icon={Search} title="No sources match these filters" />
      ) : (
        <>
          <ul className="grid gap-4 xl:grid-cols-2">
            {visible.slice((page - 1) * PAGE, page * PAGE).map((s) => (
              <SourceCard key={s.id} source={s} {...links[s.citation_number]} />
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE} total={visible.length} onChange={setPage} />
        </>
      )}
    </div>
  );
}
