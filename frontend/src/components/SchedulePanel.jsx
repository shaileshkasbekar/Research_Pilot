import { CalendarClock, Loader2 } from "lucide-react";
import { useState } from "react";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";
import ErrorAlert from "./ErrorAlert";

const OPTIONS = [
  [null, "Off"],
  [1, "Daily"],
  [7, "Weekly"],
  [14, "Every 2 weeks"],
  [30, "Monthly"],
];

/** Keep a report up to date: re-search the questions on a schedule and write a new version. */
export default function SchedulePanel({ project, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const current = project.refresh_interval_days ?? null;

  const choose = async (days) => {
    if (days === current) return;
    setBusy(true);
    setError("");
    try {
      onChange(await researchService.schedule(project.id, days));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card p-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
        <div className="min-w-0 flex-1">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <CalendarClock className="h-5 w-5 text-indigo-500" /> Keep this report up to date
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            On a schedule, the agents search your questions again for newer sources and write a new report version
            with a "What changed" section. Refreshes do not use up your follow-up rounds.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-1 self-start rounded-xl bg-slate-100 p-1 xl:self-auto" role="radiogroup" aria-label="Refresh schedule">
          {OPTIONS.map(([days, label]) => (
            <button
              key={label}
              role="radio"
              aria-checked={current === days}
              disabled={busy}
              onClick={() => choose(days)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap transition ${
                current === days ? "bg-surface text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {label}
            </button>
          ))}
          {busy && <Loader2 className="mx-1 h-4 w-4 animate-spin text-slate-400" />}
        </div>
      </div>
      {(project.next_refresh_at || project.refresh_count > 0) && (
        <p className="mt-4 text-xs text-slate-500">
          {project.next_refresh_at && <>Next refresh: {new Date(project.next_refresh_at).toLocaleString()}. </>}
          {project.refresh_count > 0 && <>Refreshed {project.refresh_count} time{project.refresh_count === 1 ? "" : "s"} so far.</>}
        </p>
      )}
      <div className="mt-3"><ErrorAlert message={error} /></div>
    </section>
  );
}
