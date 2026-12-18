import { ChevronDown, FileSearch, Quote, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { VERIFICATION, VerificationBadge } from "../../components/Badges";
import { StackedBar } from "../../components/charts";
import { EmptyState, Pagination } from "../../components/ui";
import { useProject } from "./ProjectLayout";
import { linkProps } from "../../utils/sources";

const ORDER = ["supported", "partially_supported", "contradicted", "unverified"];
const STATUS_COLOR = { supported: "#10b981", partially_supported: "#a3e635", contradicted: "#f43f5e", unverified: "#94a3b8" };
const ACCENT = {
  supported: "border-l-emerald-400",
  partially_supported: "border-l-lime-400",
  contradicted: "border-l-rose-400",
  unverified: "border-l-slate-300",
};
const PAGE = 20;

export function SourceChip({ n, source }) {
  if (!source) return <span className="font-mono text-[11px] text-slate-400">{n}</span>;
  return (
    <a
      {...linkProps(source.url)}
      title={`${source.title} (${source.domain})`}
      className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
    >
      {n}
    </a>
  );
}

function ClaimCard({ claim, byNumber, questions }) {
  const [open, setOpen] = useState(false);
  const v = claim.verification;
  const status = v?.status || "unverified";
  const origin = byNumber[claim.source_number];
  return (
    <li className={`card border-l-4 ${ACCENT[status]}`}>
      <button className="flex w-full items-start gap-4 p-5 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <p className="font-medium text-slate-900">{claim.claim}</p>
          <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            <span className="capitalize">{claim.claim_type}</span>
            {origin && <span>from [{claim.source_number}] {origin.domain}</span>}
            {claim.question_index != null && questions[claim.question_index] && (
              <span className="truncate">answers: {questions[claim.question_index]}</span>
            )}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {v ? <VerificationBadge status={status} /> : <span className="text-xs text-slate-400">Not checked yet</span>}
          <ChevronDown className={`h-4 w-4 text-slate-400 transition ${open ? "rotate-180" : ""}`} />
        </div>
      </button>
      {open && (
        <div className="space-y-3 border-t border-slate-100 px-5 pt-4 pb-5 text-sm">
          <blockquote className="flex gap-2 rounded-xl bg-slate-50 p-3 text-slate-600">
            <Quote className="mt-0.5 h-4 w-4 shrink-0 text-slate-300" />
            <span>
              <span className="italic">{claim.supporting_quote}</span> <SourceChip n={claim.source_number} source={origin} />
            </span>
          </blockquote>
          {v && (
            <>
              {v.explanation && <p className="text-slate-600">{v.explanation}</p>}
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <span className="font-semibold text-slate-600">Supported by</span>
                {v.supporting_sources.map((n) => <SourceChip key={n} n={n} source={byNumber[n]} />)}
                {v.contradicting_sources.length > 0 && (
                  <>
                    <span className="ml-3 font-semibold text-rose-600">Contradicted by</span>
                    {v.contradicting_sources.map((n) => <SourceChip key={n} n={n} source={byNumber[n]} />)}
                  </>
                )}
              </div>
              <p className="text-xs text-slate-400">{VERIFICATION[status].hint}. The status is computed from retrieved passages, not from model confidence.</p>
            </>
          )}
        </div>
      )}
    </li>
  );
}

export default function ClaimsPage() {
  const { project } = useProject();
  const [status, setStatus] = useState("all");
  const [type, setType] = useState("all");
  const [question, setQuestion] = useState("all");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);

  const byNumber = useMemo(() => Object.fromEntries(project.sources.map((s) => [s.citation_number, s])), [project.sources]);
  const questions = useMemo(() => Object.fromEntries(project.questions.map((x) => [x.position, x.question])), [project.questions]);
  const counts = useMemo(() => {
    const c = {};
    project.claims.forEach((cl) => {
      const st = cl.verification?.status || "unverified";
      c[st] = (c[st] || 0) + 1;
    });
    return c;
  }, [project.claims]);
  const types = useMemo(() => [...new Set(project.claims.map((c) => c.claim_type))].sort(), [project.claims]);

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return project.claims.filter(
      (c) =>
        (status === "all" || (c.verification?.status || "unverified") === status) &&
        (type === "all" || c.claim_type === type) &&
        (question === "all" || String(c.question_index) === question) &&
        (!needle || c.claim.toLowerCase().includes(needle) || c.supporting_quote.toLowerCase().includes(needle)),
    );
  }, [project.claims, status, type, question, q]);

  if (!project.claims.length) {
    return (
      <EmptyState icon={FileSearch} title="No claims yet">
        Claims appear here as the Evidence Extractor reads sources. Every claim is tied to a verbatim quote.
      </EmptyState>
    );
  }

  const reset = (fn) => (value) => {
    fn(value);
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <section className="card viz p-6">
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-bold">Claim verification center</h2>
          <p className="text-sm text-slate-500">{project.claims.length} claims · {project.claims.filter((c) => c.verification).length} checked against other sources</p>
        </div>
        <StackedBar
          segments={ORDER.map((k) => ({ key: k, label: VERIFICATION[k].label.toLowerCase(), value: counts[k] || 0, color: STATUS_COLOR[k], icon: VERIFICATION[k].icon }))}
        />
      </section>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="flex flex-wrap gap-2">
          {["all", ...ORDER].map((f) => (
            <button
              key={f}
              onClick={() => reset(setStatus)(f)}
              className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                status === f ? "bg-slate-900 text-slate-50 shadow" : "bg-surface text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
              }`}
            >
              {f !== "all" && <span className="h-2 w-2 rounded-full" style={{ background: STATUS_COLOR[f] }} />}
              {f === "all" ? "All" : VERIFICATION[f].label}
              <span className="text-slate-400">{f === "all" ? project.claims.length : counts[f] || 0}</span>
            </button>
          ))}
        </div>
        <div className="flex flex-1 flex-wrap gap-2 lg:justify-end">
          <div className="relative min-w-48 flex-1 lg:max-w-xs">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search claims…" value={q} onChange={(e) => reset(setQ)(e.target.value)} aria-label="Search claims" />
          </div>
          <select className="input w-auto" value={type} onChange={(e) => reset(setType)(e.target.value)} aria-label="Claim type">
            <option value="all">All types</option>
            {types.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <select className="input w-auto max-w-56" value={question} onChange={(e) => reset(setQuestion)(e.target.value)} aria-label="Research question">
            <option value="all">All questions</option>
            {project.questions.map((x, i) => <option key={x.id} value={String(x.position)}>Q{i + 1}: {x.question.slice(0, 50)}</option>)}
          </select>
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState icon={Search} title="No claims match these filters" />
      ) : (
        <>
          <ul className="space-y-3">
            {visible.slice((page - 1) * PAGE, page * PAGE).map((c) => (
              <ClaimCard key={c.id} claim={c} byNumber={byNumber} questions={questions} />
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE} total={visible.length} onChange={setPage} />
        </>
      )}
    </div>
  );
}
