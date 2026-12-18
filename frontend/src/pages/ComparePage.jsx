import { ArrowRight, GitCompareArrows, Loader2, Minus, Plus, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { VERIFICATION, VerificationBadge } from "../components/Badges";
import ErrorAlert from "../components/ErrorAlert";
import { EmptyState, PageHeader, StatTile } from "../components/ui";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";
import { linkProps } from "../utils/sources";

function SidePicker({ label, projects, value, onChange }) {
  const [versions, setVersions] = useState([]);
  useEffect(() => {
    if (!value.project) return;
    researchService.reportVersions(value.project).then(setVersions).catch(() => setVersions([]));
  }, [value.project]);
  return (
    <div className="card flex-1 space-y-3 p-5">
      <p className="eyebrow">{label}</p>
      <select className="input" value={value.project || ""} onChange={(e) => onChange({ project: Number(e.target.value) || null, version: null })} aria-label={`${label} project`}>
        <option value="">Choose a research project…</option>
        {projects.map((p) => <option key={p.id} value={p.id}>{p.topic.slice(0, 90)}</option>)}
      </select>
      <select
        className="input"
        value={value.version || ""}
        onChange={(e) => onChange({ ...value, version: Number(e.target.value) || null })}
        disabled={!value.project}
        aria-label={`${label} version`}
      >
        <option value="">Latest version</option>
        {versions.map((v) => (
          <option key={v.id} value={v.version}>
            Version {v.version}{v.origin === "follow_up" ? " (follow-up)" : v.origin === "refresh" ? " (refresh)" : ""} · {new Date(v.created_at).toLocaleDateString()}
          </option>
        ))}
      </select>
    </div>
  );
}

function ClaimDiffList({ title, icon: Icon, tone, items, render }) {
  if (!items.length) return null;
  return (
    <section className="card p-5">
      <h3 className={`mb-3 flex items-center gap-2 text-sm font-bold ${tone}`}>
        <Icon className="h-4 w-4" /> {title} ({items.length})
      </h3>
      <ul className="max-h-96 space-y-2.5 overflow-y-auto pr-1 text-sm scrollbar-thin">{items.map(render)}</ul>
    </section>
  );
}

export default function ComparePage() {
  const [params] = useSearchParams();
  const [projects, setProjects] = useState([]);
  const [base, setBase] = useState({ project: Number(params.get("base")) || null, version: Number(params.get("bv")) || null });
  const [target, setTarget] = useState({ project: Number(params.get("target")) || null, version: Number(params.get("tv")) || null });
  const [diff, setDiff] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    researchService
      .list({ page_size: 100 })
      .then((d) => setProjects(d.items.filter((p) => p.report_available)))
      .catch((err) => setError(getErrorMessage(err)));
  }, []);

  const run = async () => {
    setLoading(true);
    setError("");
    try {
      const query = { base_project_id: base.project, target_project_id: target.project };
      if (base.version) query.base_version = base.version;
      if (target.version) query.target_version = target.version;
      setDiff(await researchService.compare(query));
    } catch (err) {
      setError(getErrorMessage(err));
      setDiff(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (params.get("base") && params.get("target")) run();
    // run once for links like /compare?base=1&bv=1&target=1&tv=2
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const statuses = useMemo(() => ["supported", "partially_supported", "contradicted", "unverified"], []);

  return (
    <>
      <PageHeader
        eyebrow="Report comparison"
        icon={GitCompareArrows}
        title="Compare reports"
        description="Compare two versions of one project (for example before and after follow-up research) or two different projects. Claims are matched by their text."
      />
      {projects.length === 0 && !error ? (
        <EmptyState icon={GitCompareArrows} title="No reports to compare yet">Complete a research run first.</EmptyState>
      ) : (
        <div className="flex flex-col items-stretch gap-4 lg:flex-row lg:items-center">
          <SidePicker label="Base (before)" projects={projects} value={base} onChange={setBase} />
          <ArrowRight className="mx-auto hidden h-6 w-6 shrink-0 text-slate-400 lg:block" />
          <SidePicker label="Target (after)" projects={projects} value={target} onChange={setTarget} />
          <button className="btn-primary lg:self-center" disabled={!base.project || !target.project || loading} onClick={run}>
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Compare
          </button>
        </div>
      )}
      {error && <div className="mt-4"><ErrorAlert message={error} /></div>}

      {diff && (
        <div className="mt-8 space-y-6">
          <p className="text-sm text-slate-500">
            <span className="font-semibold text-slate-800">{diff.base.topic}</span> v{diff.base.version} →{" "}
            <span className="font-semibold text-slate-800">{diff.target.topic}</span> v{diff.target.version}
          </p>
          {!diff.claims_available && (
            <p className="rounded-xl bg-amber-50/70 p-3 text-sm text-amber-800 ring-1 ring-amber-100">
              At least one of these reports was created before version 2.0 and has no claim snapshot. Only sources, contradictions and conclusions are compared.
            </p>
          )}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatTile label="New claims" value={diff.summary.claims_added} hint={`${diff.summary.claims_removed} removed`} icon={Plus} tone="text-emerald-600 bg-emerald-50" />
            <StatTile label="Status changes" value={diff.summary.status_changes} hint="Same claim, new verification result" icon={RefreshCw} tone="text-indigo-600 bg-indigo-50" />
            <StatTile label="New sources" value={diff.summary.sources_added} hint={`${diff.summary.sources_removed} no longer cited`} icon={Plus} tone="text-sky-600 bg-sky-50" />
            <StatTile label="New contradictions" value={diff.summary.new_contradictions} hint={diff.summary.conclusion_changed ? "Conclusion changed" : "Conclusion unchanged"} icon={Minus} tone="text-rose-600 bg-rose-50" />
          </div>

          <section className="card overflow-x-auto p-5">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Verification results</h3>
            <table className="min-w-full text-sm">
              <thead className="text-xs text-slate-500">
                <tr><th className="py-1.5 text-left font-semibold">Status</th><th className="text-right font-semibold">Before</th><th className="text-right font-semibold">After</th><th className="text-right font-semibold">Change</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {statuses.map((s) => {
                  const b = diff.verification.before[s] || 0;
                  const a = diff.verification.after[s] || 0;
                  return (
                    <tr key={s}>
                      <td className="py-2"><VerificationBadge status={s} /></td>
                      <td className="text-right tabular-nums">{b}</td>
                      <td className="text-right tabular-nums">{a}</td>
                      <td className={`text-right font-semibold tabular-nums ${a - b > 0 ? "text-emerald-600" : a - b < 0 ? "text-rose-600" : "text-slate-400"}`}>
                        {a - b > 0 ? `+${a - b}` : a - b}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <ClaimDiffList
              title="Verification status changed"
              icon={RefreshCw}
              tone="text-indigo-700"
              items={diff.claims.status_changed}
              render={(c) => (
                <li key={c.claim} className="rounded-xl bg-slate-50 p-3">
                  <p className="text-slate-800">{c.claim}</p>
                  <p className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
                    <VerificationBadge status={c.from} /> <ArrowRight className="h-3.5 w-3.5 text-slate-400" /> <VerificationBadge status={c.to} />
                  </p>
                </li>
              )}
            />
            <ClaimDiffList
              title="New claims"
              icon={Plus}
              tone="text-emerald-700"
              items={diff.claims.added}
              render={(c) => (
                <li key={c.claim} className="flex items-start justify-between gap-3">
                  <span className="text-slate-700">{c.claim}</span>
                  <span className="shrink-0 text-xs text-slate-500">{VERIFICATION[c.status]?.label}</span>
                </li>
              )}
            />
            <ClaimDiffList
              title="Claims no longer present"
              icon={Minus}
              tone="text-rose-700"
              items={diff.claims.removed}
              render={(c) => <li key={c.claim} className="text-slate-500 line-through decoration-slate-300">{c.claim}</li>}
            />
            <ClaimDiffList
              title="New sources"
              icon={Plus}
              tone="text-sky-700"
              items={diff.sources.added}
              render={(s) => (
                <li key={s.url}>
                  <a {...linkProps(s.url)} className="text-slate-700 hover:text-indigo-600 hover:underline">{s.title}</a>
                  <span className="ml-2 text-xs text-slate-400">{s.domain}</span>
                </li>
              )}
            />
            <ClaimDiffList
              title="New contradictions"
              icon={Plus}
              tone="text-rose-700"
              items={diff.contradictions.added}
              render={(c) => (
                <li key={c.topic}>
                  <p className="font-semibold text-slate-800">{c.topic}</p>
                  <p className="text-slate-600">{c.description}</p>
                </li>
              )}
            />
            <ClaimDiffList
              title="Research gaps closed"
              icon={Minus}
              tone="text-emerald-700"
              items={diff.research_gaps.removed}
              render={(g) => <li key={g} className="text-slate-600">{g}</li>}
            />
          </div>

          <section className="card p-5">
            <h3 className="mb-3 text-sm font-bold text-slate-900">
              Conclusion {diff.conclusion.changed ? <span className="ml-2 rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-700">changed</span> : <span className="ml-2 text-xs font-normal text-slate-400">unchanged</span>}
            </h3>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <p className="mb-1 text-xs font-semibold text-slate-400 uppercase">Before</p>
                <p className="text-sm leading-relaxed whitespace-pre-line text-slate-600">{diff.conclusion.before || "–"}</p>
              </div>
              <div>
                <p className="mb-1 text-xs font-semibold text-slate-400 uppercase">After</p>
                <p className="text-sm leading-relaxed whitespace-pre-line text-slate-700">{diff.conclusion.after || "–"}</p>
              </div>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
