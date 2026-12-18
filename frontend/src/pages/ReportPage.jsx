import {
  AlertTriangle,
  ArrowLeft,
  BookMarked,
  CalendarDays,
  ExternalLink,
  FileDown,
  FileText,
  FileType2,
  GitCompareArrows,
  HelpCircle,
  History,
  Lightbulb,
  Loader2,
  MessageCircleQuestion,
  Microscope,
  Telescope,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CredibilityBadge, DepthBadge, VERIFICATION } from "../components/Badges";
import AskPanel from "../components/AskPanel";
import CitedText, { CitationChip } from "../components/CitedText";
import ErrorAlert from "../components/ErrorAlert";
import { DomainAvatar } from "../components/SourceList";
import ShareButton from "../components/ShareButton";
import Spinner from "../components/Spinner";
import { getErrorMessage } from "../services/api";
import { publicService, researchService } from "../services/researchService";
import { GapPanel, PerspectivesPanel } from "./project/WorkspacePage";
import { linkProps } from "../utils/sources";

function Section({ id, title, icon: Icon, children }) {
  return (
    <section id={id} className="scroll-mt-24 space-y-4">
      <h2 className="flex items-center gap-3 text-2xl font-extrabold">
        {Icon && (
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
            <Icon className="h-5 w-5" />
          </span>
        )}
        {title}
      </h2>
      {children}
    </section>
  );
}

function useActiveSection(ids) {
  const [active, setActive] = useState(ids[0]);
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setActive(visible[0].target.id);
      },
      { rootMargin: "-20% 0px -70% 0px" },
    );
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, [ids]);
  return active;
}

function VerificationBar({ summary }) {
  const order = ["supported", "partially_supported", "contradicted", "unverified"];
  const total = order.reduce((s, k) => s + (summary[k] || 0), 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
        {order.map((k) =>
          summary[k] ? <div key={k} className={`${VERIFICATION[k].bar} transition-all`} style={{ width: `${(summary[k] / total) * 100}%` }} title={`${VERIFICATION[k].label}: ${summary[k]}`} /> : null,
        )}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs">
        {order.map((k) => (
          <span key={k} className="flex items-center gap-1.5 text-slate-600" title={VERIFICATION[k].hint}>
            <span className={`h-2.5 w-2.5 rounded-full ${VERIFICATION[k].bar}`} />
            <span className="font-semibold text-slate-900">{summary[k] || 0}</span> {VERIFICATION[k].label.toLowerCase()}
          </span>
        ))}
      </div>
    </div>
  );
}

/**
 * The full report. Two modes:
 * - /research/:id/report  — the owner's view, with exports, versions, sharing and Q&A.
 * - /shared/:token        — the read-only public view of a shared report (no login).
 */
export default function ReportPage() {
  const { id, token } = useParams();
  const isPublic = Boolean(token);
  const [report, setReport] = useState(null);
  const [project, setProject] = useState(null);
  const [versions, setVersions] = useState([]);
  const [version, setVersion] = useState(null);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      if (isPublic) {
        setReport(await publicService.report(token));
        return;
      }
      const [r, v, p] = await Promise.all([
        researchService.report(id, version),
        researchService.reportVersions(id),
        researchService.get(id),
      ]);
      setReport(r);
      setVersions(v);
      setProject(p);
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }, [id, token, isPublic, version]);

  useEffect(() => {
    load();
  }, [load]);

  const content = report?.content;
  const sources = useMemo(() => {
    const map = {};
    [...(content?.references || []), ...(content?.other_sources || [])].forEach((s) => (map[s.number] = s));
    return map;
  }, [content]);

  const toc = useMemo(
    () =>
      content
        ? [
            ["summary", "Executive summary"],
            ["introduction", "Introduction"],
            ["methodology", "Methodology"],
            content.changes && ["changes", "What changed"],
            ["findings", "Findings"],
            content.comparison_table?.rows?.length && ["comparison", "Comparison"],
            content.contradictions?.length && ["contradictions", "Contradictions"],
            content.perspectives && ["perspectives", "Perspectives"],
            (content.research_gaps?.length || content.gap_analysis) && ["gaps", "Research gaps"],
            ["limitations", "Limitations"],
            ["conclusion", "Conclusion"],
            ["references", "References"],
            !isPublic && ["ask", "Ask the report"],
          ].filter(Boolean)
        : [],
    [content, isPublic],
  );
  const tocIds = useMemo(() => toc.map(([key]) => key), [toc]);
  const activeId = useActiveSection(tocIds);

  const download = async (format) => {
    setDownloading(format);
    try {
      await researchService.download(id, format, report.version);
    } catch (err) {
      setError(getErrorMessage(err, "Download failed."));
    } finally {
      setDownloading("");
    }
  };

  if (!report) {
    return (
      <div className={isPublic ? "mx-auto max-w-3xl px-4 py-16" : "py-10"}>
        {error ? <ErrorAlert message={error} onRetry={load} /> : <Spinner label="Loading report…" />}
      </div>
    );
  }

  const vs = content.verification_summary || {};

  return (
    <div className={isPublic ? "mx-auto max-w-7xl px-3 pt-3 pb-24 sm:px-6 sm:pt-6" : "pb-24"}>
      {/* Cover */}
      <header className="theme-fixed relative isolate overflow-hidden rounded-3xl bg-slate-950 text-white">
        <div aria-hidden className="absolute inset-0 -z-10">
          <div className="absolute -top-24 left-1/4 h-80 w-80 rounded-full bg-indigo-600/40 blur-3xl" />
          <div className="absolute right-1/4 -bottom-32 h-80 w-80 rounded-full bg-fuchsia-600/30 blur-3xl" />
          <div className="bg-dots absolute inset-0 opacity-30" />
        </div>
        <div className="px-6 pt-8 pb-28 sm:px-10">
          {isPublic ? (
            <Link to="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-white">
              Shared with ResearchPilot · read-only
            </Link>
          ) : (
            <Link to={`/research/${id}`} className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-white">
              <ArrowLeft className="h-4 w-4" /> Back to research workspace
            </Link>
          )}
          <div className="mt-8 max-w-4xl animate-fade-up">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-semibold text-indigo-200">
              <FileText className="h-3.5 w-3.5" /> Research report{versions.length > 1 ? ` · v${report.version}` : ""}
              {report.origin === "follow_up" ? " · follow-up" : ""}
              {report.origin === "refresh" ? " · scheduled refresh" : ""}
            </span>
            <h1 className="mt-5 text-3xl leading-tight font-extrabold text-white sm:text-4xl lg:text-5xl">{content.title}</h1>
            <p className="mt-4 text-lg text-slate-300">{content.topic}</p>
            <div className="mt-6 flex flex-wrap items-center gap-3 text-sm text-slate-400">
              <DepthBadge depth={content.depth} />
              <span className="flex items-center gap-1.5"><CalendarDays className="h-4 w-4" /> {new Date(content.generated_at).toLocaleString()}</span>
              <span className="flex items-center gap-1.5"><BookMarked className="h-4 w-4" /> {content.references.length} cited sources</span>
            </div>
          </div>
        </div>
      </header>

      <div className="mx-auto -mt-16 max-w-6xl px-4 sm:px-6">
        {/* Action + verification card */}
        <div className="card relative z-10 flex animate-fade-up flex-col gap-6 p-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex-1">
            <p className="mb-3 text-sm font-semibold text-slate-900">Claim verification</p>
            <VerificationBar summary={vs} />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {versions.length > 1 && (
              <>
                <select className="input w-auto" value={report.version} onChange={(e) => setVersion(Number(e.target.value))} aria-label="Report version">
                  {versions.map((v) => (
                    <option key={v.id} value={v.version}>
                      Version {v.version}
                      {v.origin === "follow_up" ? " (follow-up)" : v.origin === "refresh" ? " (refresh)" : ""}
                    </option>
                  ))}
                </select>
                {report.version > 1 && (
                  <Link
                    to={`/compare?base=${id}&bv=${report.version - 1}&target=${id}&tv=${report.version}`}
                    className="btn-secondary"
                    title="Compare with the previous version"
                  >
                    <GitCompareArrows className="h-4 w-4" /> Compare
                  </Link>
                )}
              </>
            )}
            {isPublic ? (
              <a className="btn-primary" href={publicService.pdfUrl(token)} download>
                <FileDown className="h-4 w-4" /> Download PDF
              </a>
            ) : (
              <>
            {project && <ShareButton projectId={id} initialToken={project.share_token} />}
            <button className="btn-secondary" onClick={() => download("docx")} disabled={!!downloading}>
              {downloading === "docx" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileType2 className="h-4 w-4" />} Word
            </button>
            <button className="btn-secondary" onClick={() => download("markdown")} disabled={!!downloading}>
              {downloading === "markdown" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />} Markdown
            </button>
            <button className="btn-primary" onClick={() => download("pdf")} disabled={!!downloading}>
              {downloading === "pdf" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileDown className="h-4 w-4" />}
              {downloading === "pdf" ? "Preparing…" : "Download PDF"}
            </button>
              </>
            )}
          </div>
        </div>
        {error && <div className="mt-4"><ErrorAlert message={error} /></div>}

        <div className="mt-10 grid gap-10 lg:grid-cols-[210px_1fr]">
          {/* TOC */}
          <aside className="hidden lg:block">
            <nav className="sticky top-24 space-y-0.5 border-l border-slate-200 text-sm">
              <p className="mb-3 pl-4 text-xs font-bold tracking-wider text-slate-400 uppercase">Contents</p>
              {toc.map(([key, label]) => (
                <a
                  key={key}
                  href={`#${key}`}
                  className={`-ml-px block border-l-2 py-1.5 pl-4 transition ${
                    activeId === key ? "border-indigo-600 font-semibold text-indigo-700" : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800"
                  }`}
                >
                  {label}
                </a>
              ))}
            </nav>
          </aside>

          <article className="min-w-0 space-y-14">
            <section id="summary" className="scroll-mt-24">
              <div className="relative overflow-hidden rounded-2xl border border-indigo-100 bg-linear-to-br from-indigo-50 via-surface to-violet-50 p-7 shadow-sm">
                <div className="absolute top-0 left-0 h-full w-1.5 bg-linear-to-b from-indigo-500 to-fuchsia-500" />
                <p className="eyebrow flex items-center gap-1.5"><Lightbulb className="h-3.5 w-3.5" /> Executive summary</p>
                <CitedText text={content.executive_summary} sources={sources} className="mt-3 text-base" />
              </div>
            </section>

            <Section id="introduction" title="Introduction">
              <CitedText text={content.introduction} sources={sources} />
            </Section>

            <Section id="methodology" title="Research methodology" icon={Microscope}>
              <CitedText text={content.methodology} sources={sources} className="text-[15px]" />
              {content.research_questions?.length > 0 && (
                <div className="card p-5">
                  <p className="mb-3 text-sm font-bold text-slate-900">Research questions investigated</p>
                  <ol className="space-y-2.5">
                    {content.research_questions.map((q, i) => (
                      <li key={q} className="flex gap-3 text-sm text-slate-700">
                        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-700">{i + 1}</span>
                        {q}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </Section>

            {content.changes && (
              <Section id="changes" title={`What changed since version ${content.changes.previous_version}`} icon={History}>
                <div className="card space-y-3 p-6">
                  {content.changes.kind === "refresh" && (
                    <p className="text-sm text-slate-600">
                      Scheduled refresh: the research questions were searched again to find newer sources.
                    </p>
                  )}
                  {content.changes.follow_up_questions?.length > 0 && (
                    <div>
                      <p className="text-sm font-semibold text-slate-900">Follow-up questions investigated</p>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-slate-600">
                        {content.changes.follow_up_questions.map((q) => <li key={q}>{q}</li>)}
                      </ul>
                    </div>
                  )}
                  <ul className="space-y-1.5 text-sm text-slate-700">
                    {content.changes.lines.map((l) => <li key={l} className="flex gap-2"><span className="text-indigo-500">→</span>{l}</li>)}
                  </ul>
                  {!isPublic && report.version > 1 && (
                    <Link to={`/compare?base=${id}&bv=${content.changes.previous_version}&target=${id}&tv=${report.version}`} className="inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-600 hover:underline">
                      <GitCompareArrows className="h-4 w-4" /> See the full comparison
                    </Link>
                  )}
                </div>
              </Section>
            )}

            <Section id="findings" title="Main findings">
              <div className="space-y-8">
                {content.findings.map((f, i) => (
                  <div key={f.heading} className="relative pl-12">
                    <span className="absolute top-0 left-0 grid h-8 w-8 place-items-center rounded-xl bg-linear-to-br from-indigo-500 to-violet-600 font-display text-sm font-bold text-white shadow-md shadow-indigo-500/25">
                      {i + 1}
                    </span>
                    <h3 className="text-lg font-bold">{f.heading.replace(/^\d+\.\s*/, "")}</h3>
                    <CitedText text={f.content} sources={sources} className="mt-3" />
                  </div>
                ))}
              </div>
              {content.discussion && (
                <div className="card mt-4 p-6">
                  <h3 className="mb-3 text-lg font-bold">Discussion</h3>
                  <CitedText text={content.discussion} sources={sources} />
                </div>
              )}
            </Section>

            {content.comparison_table?.rows?.length > 0 && (
              <Section id="comparison" title={content.comparison_table.title || "Comparison"}>
                <div className="card overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead>
                      <tr className="bg-slate-50">
                        {content.comparison_table.columns.map((c) => (
                          <th key={c} className="border-b border-slate-200 px-4 py-3 text-left text-xs font-bold tracking-wide text-slate-500 uppercase">{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {content.comparison_table.rows.map((row, i) => (
                        <tr key={i} className="transition hover:bg-indigo-50/40">
                          {content.comparison_table.columns.map((_, j) => (
                            <td key={j} className={`px-4 py-3 align-top ${j === 0 ? "font-semibold text-slate-900" : "text-slate-600"}`}>
                              <CitedText text={String(row[j] ?? "")} sources={sources} className="text-sm leading-relaxed" />
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Section>
            )}

            {content.contradictions?.length > 0 && (
              <Section id="contradictions" title="Contradictory findings" icon={AlertTriangle}>
                <p className="text-sm text-slate-500">Where sources disagree, both positions are shown with possible reasons. No side is silently picked.</p>
                <div className="grid gap-4">
                  {content.contradictions.map((c) => (
                    <div key={c.topic} className="card overflow-hidden">
                      <div className="flex items-center justify-between gap-3 border-b border-rose-100 bg-rose-50/60 px-5 py-3">
                        <h3 className="font-bold text-rose-900">{c.topic}</h3>
                        <span className="whitespace-nowrap">{c.source_ids?.map((n) => <CitationChip key={n} n={n} source={sources[n]} />)}</span>
                      </div>
                      <div className="space-y-3 p-5">
                        <CitedText text={c.description} sources={sources} className="text-[15px]" />
                        {c.possible_explanation && (
                          <p className="flex gap-2 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
                            <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                            <span><span className="font-semibold text-slate-800">Possible explanation: </span>{c.possible_explanation}</span>
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </Section>
            )}

            {content.perspectives && (
              <section id="perspectives" className="scroll-mt-24">
                <PerspectivesPanel perspectives={content.perspectives} sources={sources} />
              </section>
            )}

            {content.gap_analysis ? (
              <section id="gaps" className="scroll-mt-24">
                <GapPanel gaps={content.gap_analysis} llmGaps={content.research_gaps || []} />
              </section>
            ) : (
              content.research_gaps?.length > 0 && (
                <Section id="gaps" title="Research gaps" icon={Telescope}>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {content.research_gaps.map((g) => (
                      <div key={g} className="rounded-2xl border border-dashed border-slate-300 bg-surface p-4 text-sm leading-relaxed text-slate-600">{g}</div>
                    ))}
                  </div>
                </Section>
              )
            )}

            <Section id="limitations" title="Limitations">
              <CitedText text={content.limitations} sources={sources} />
              {content.automatic_limitations?.length > 0 && (
                <ul className="space-y-2 rounded-2xl bg-amber-50/60 p-5 text-sm text-amber-900 ring-1 ring-amber-100">
                  {content.automatic_limitations.map((l) => (
                    <li key={l} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />{l}</li>
                  ))}
                </ul>
              )}
            </Section>

            <Section id="conclusion" title="Conclusion">
              <CitedText text={content.conclusion} sources={sources} />
              {content.follow_up_questions?.length > 0 && (
                <div className="theme-fixed rounded-2xl bg-slate-900 p-6 text-white">
                  <p className="text-xs font-bold tracking-wider text-indigo-300 uppercase">Suggested follow-up research</p>
                  <ul className="mt-3 space-y-2">
                    {content.follow_up_questions.map((q) => (
                      <li key={q} className="flex gap-2 text-sm text-slate-200"><span className="text-indigo-300">→</span>{q}</li>
                    ))}
                  </ul>
                </div>
              )}
            </Section>

            <Section id="references" title="References" icon={BookMarked}>
              <ol className="space-y-3">
                {content.references.map((r) => (
                  <li key={r.number}>
                    <a {...linkProps(r.url)} className="card card-hover group flex items-start gap-4 p-4">
                      <DomainAvatar domain={r.domain} className="h-10 w-10 text-sm" />
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold text-slate-900 group-hover:text-indigo-700">
                          <span className="mr-2 font-mono text-xs text-indigo-500">[{r.number}]</span>
                          {r.title}
                        </p>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                          <span>{r.domain}</span>
                          {r.published_date && <span>· {r.published_date}</span>}
                          <CredibilityBadge label={r.credibility_label} />
                        </div>
                        <p className="mt-1 truncate text-xs text-slate-400">{r.url}</p>
                      </div>
                      <ExternalLink className="h-4 w-4 shrink-0 text-slate-300 group-hover:text-indigo-500" />
                    </a>
                  </li>
                ))}
              </ol>
              {content.other_sources?.length > 0 && (
                <details className="card p-4 text-sm text-slate-600">
                  <summary className="cursor-pointer font-medium">Other sources consulted but not cited ({content.other_sources.length})</summary>
                  <ul className="mt-3 space-y-1.5">
                    {content.other_sources.map((r) => (
                      <li key={r.number}>
                        <span className="font-mono text-xs text-slate-400">[{r.number}]</span>{" "}
                        <a {...linkProps(r.url)} className="hover:text-indigo-600 hover:underline">{r.title}</a>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </Section>

            {!isPublic && (
              <Section id="ask" title="Ask the report" icon={MessageCircleQuestion}>
                <AskPanel
                  projectId={id}
                  sources={sources}
                  disabled={project && !["completed", "failed", "cancelled"].includes(project.status)}
                />
              </Section>
            )}
          </article>
        </div>
      </div>
    </div>
  );
}
