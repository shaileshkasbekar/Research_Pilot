import { BarChart3, FlaskConical, Gauge, Info, Search, Sparkles, Terminal } from "lucide-react";
import { useEffect, useState } from "react";
import { ChartCard, DailyBars, DataTable } from "../components/charts";
import ErrorAlert from "../components/ErrorAlert";
import { SkeletonList } from "../components/Spinner";
import { EmptyState, PageHeader, StatTile, formatDuration } from "../components/ui";
import { getErrorMessage } from "../services/api";
import { statsService } from "../services/researchService";

const pct = (v) => (v == null ? "–" : `${Math.round(v * 100)}%`);

const VERIFY_METRICS = [
  ["verification_accuracy", "Verification accuracy", "Share of labelled claim/evidence pairs the verifier judged correctly."],
  ["contradiction_recall", "Contradiction recall", "Share of real contradictions the verifier detected."],
  ["contradiction_precision", "Contradiction precision", "Share of detected contradictions that were real."],
];
const RESEARCH_METRICS = [
  ["workflow_failure_rate", "Workflow failure rate", pct],
  ["source_relevance", "Source relevance", pct],
  ["reference_domain_hit", "Reference domain hit", pct],
  ["citation_correctness", "Citation correctness", pct],
  ["claim_support_rate", "Claim support rate", pct],
  ["unsupported_claim_rate", "Unsupported claim rate", pct],
  ["uncited_paragraph_rate", "Uncited paragraph rate", pct],
  ["completion_time_s", "Avg. completion time", formatDuration],
  ["sources", "Avg. sources", (v) => (v == null ? "–" : v)],
  ["claims", "Avg. claims", (v) => (v == null ? "–" : v)],
];

function Evaluation({ data }) {
  if (!data.runs.length) {
    return (
      <EmptyState icon={FlaskConical} title="No evaluation results yet">
        <p>
          The evaluation suite measures verification accuracy and research quality on a labelled dataset. Results only
          appear here after it has really been run, nothing is estimated. Run it from the <code>backend</code> folder:
        </p>
        <pre className="mt-4 rounded-xl bg-slate-900 p-3 text-left font-mono text-xs text-slate-100">
          python -m eval.run_eval --only verify{"\n"}python -m eval.run_eval --limit 2
        </pre>
      </EmptyState>
    );
  }
  const latest = data.runs[0];
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-500">
        Latest run: <span className="font-medium text-slate-800">{latest.timestamp || latest.file}</span> · {data.runs.length} result file(s) found
      </p>
      {latest.verification && (
        <div className="grid gap-4 md:grid-cols-3">
          {VERIFY_METRICS.map(([key, label, hint]) => (
            <StatTile key={key} label={label} value={pct(latest.verification[key])} hint={hint} icon={Gauge} />
          ))}
        </div>
      )}
      {latest.research && (
        <section className="card p-5">
          <h3 className="mb-4 text-sm font-bold text-slate-900">Research workflow quality ({latest.research.runs} topics)</h3>
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {RESEARCH_METRICS.map(([key, label, fmt]) => (
              <div key={key} className="rounded-xl bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="mt-1 font-display text-xl font-extrabold text-slate-900">{fmt(latest.research[key])}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {latest.verification_cases?.length > 0 && (
        <section className="card p-5">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Verification cases (latest run)</h3>
          <DataTable
            columns={["Claim", "Expected", "Predicted", "Correct"]}
            rows={latest.verification_cases.map((c) => [c.claim, c.expected, c.predicted, c.expected === c.predicted ? "yes" : "no"])}
          />
        </section>
      )}
      {data.runs.length > 1 && (
        <section className="card p-5">
          <h3 className="mb-3 text-sm font-bold text-slate-900">All evaluation runs</h3>
          <DataTable
            columns={["Run", "Verification accuracy", "Citation correctness", "Claim support", "Failure rate"]}
            rows={data.runs.map((r) => [
              r.timestamp || r.file,
              pct(r.verification?.verification_accuracy),
              pct(r.research?.citation_correctness),
              pct(r.research?.claim_support_rate),
              pct(r.research?.workflow_failure_rate),
            ])}
          />
        </section>
      )}
    </div>
  );
}

export default function UsagePage() {
  const [usage, setUsage] = useState(null);
  const [evals, setEvals] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    statsService.usage().then(setUsage).catch((err) => setError(getErrorMessage(err)));
    statsService.evalResults().then(setEvals).catch((err) => setError(getErrorMessage(err)));
  }, []);

  return (
    <>
      <PageHeader
        eyebrow="Usage & evaluation"
        icon={BarChart3}
        title="Usage and evaluation"
        description="Your usage against the configured limits, and the results of the offline evaluation suite."
      />
      {error && <ErrorAlert message={error} />}
      {!usage && !error && <SkeletonList rows={2} />}
      {usage && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatTile label="Runs in last 24 h" value={`${usage.used_last_24h} / ${usage.daily_limit}`} hint={`${usage.remaining_today} remaining`} icon={Sparkles} />
            <StatTile label="Follow-up rounds used" value={usage.follow_up_rounds_used} hint={`Up to ${usage.follow_ups_per_project} per project`} icon={Search} tone="text-violet-600 bg-violet-50" />
            <StatTile label="Web searches" value={usage.web_searches_total} hint="Across all recorded runs" icon={Search} tone="text-sky-600 bg-sky-50" />
            <StatTile
              label="Rate limits"
              value={`${usage.rate_limits_per_minute.research}/min`}
              hint={`Research starts per minute · logins ${usage.rate_limits_per_minute.auth}/min`}
              icon={Gauge}
              tone="text-amber-600 bg-amber-50"
            />
          </div>
          <div className="h-2.5 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-label="Daily quota used" aria-valuenow={usage.used_last_24h} aria-valuemax={usage.daily_limit}>
            <div className="h-full rounded-full bg-linear-to-r from-indigo-500 to-violet-500" style={{ width: `${Math.min(100, (usage.used_last_24h / usage.daily_limit) * 100)}%` }} />
          </div>
          <ChartCard
            title="Runs per day"
            subtitle="Last 30 days"
            empty={usage.daily.every((d) => d.started === 0) ? "No runs in the last 30 days." : null}
            table={{ columns: ["Date", "Started", "Completed", "Failed"], rows: usage.daily.map((d) => [d.date, d.started, d.completed, d.failed]) }}
          >
            <DailyBars data={usage.daily} detail={(d) => <p className="text-slate-500">{d.completed} completed · {d.failed} failed</p>} />
          </ChartCard>
          {!usage.token_usage_tracked && (
            <p className="flex items-start gap-2 text-xs text-slate-500">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> Language-model token usage is not recorded per run yet, so it is not shown here.
            </p>
          )}
        </div>
      )}

      <div className="mt-12">
        <h2 className="mb-1 flex items-center gap-2 text-xl font-extrabold"><Terminal className="h-5 w-5 text-indigo-500" /> Evaluation results</h2>
        <p className="mb-6 text-sm text-slate-500">Read from result files produced by the evaluation script. Nothing on this panel is estimated.</p>
        {evals ? <Evaluation data={evals} /> : !error && <SkeletonList rows={1} />}
      </div>
    </>
  );
}
