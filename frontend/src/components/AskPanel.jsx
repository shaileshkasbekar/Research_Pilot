import { Loader2, MessageCircleQuestion, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";
import CitedText from "./CitedText";
import ErrorAlert from "./ErrorAlert";

const CONFIDENCE = {
  high: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  medium: "bg-amber-50 text-amber-700 ring-amber-200",
  low: "bg-rose-50 text-rose-700 ring-rose-200",
};

const SUGGESTIONS = ["What is the strongest evidence in this report?", "Where do the sources disagree?", "What is still uncertain?"];

function Answer({ item, sources }) {
  const a = item.answer;
  return (
    <li className="card space-y-3 p-5">
      <p className="font-semibold text-slate-900">{item.question}</p>
      <CitedText text={a.answer} sources={sources} />
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded-full px-2.5 py-0.5 font-medium ring-1 ring-inset ${CONFIDENCE[a.confidence] || CONFIDENCE.medium}`}>
          {a.insufficient ? "Not enough evidence" : `${a.confidence} confidence`}
        </span>
        {a.citations?.length > 0 && (
          <span className="text-slate-500">
            Based on {a.citations.length} source{a.citations.length === 1 ? "" : "s"}
            {item.report_version ? ` · report v${item.report_version}` : ""}
          </span>
        )}
        <span className="text-slate-400">{new Date(item.created_at).toLocaleString()}</span>
      </div>
    </li>
  );
}

/** Ask follow-up questions about a finished report; answers come only from the project's own sources. */
export default function AskPanel({ projectId, sources, disabled }) {
  const [items, setItems] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    researchService.questions(projectId).then(setItems).catch(() => setItems([]));
  }, [projectId]);

  const ask = async (e, text = question) => {
    e?.preventDefault();
    const q = text.trim();
    if (q.length < 5) {
      setError("Please ask a question of at least 5 characters.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const item = await researchService.ask(projectId, q);
      setItems((list) => [item, ...list]);
      setQuestion("");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Ask anything about this report. Answers use only the sources this research collected, with citations — never
        the model's own memory.
      </p>
      <form onSubmit={ask} className="flex gap-2">
        <label htmlFor="ask-question" className="sr-only">Your question</label>
        <input
          id="ask-question"
          className="input flex-1"
          maxLength={500}
          placeholder="e.g. Which sources give the most recent figures?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={busy || disabled}
        />
        <button className="btn-primary shrink-0" disabled={busy || disabled}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      {disabled && <p className="text-xs text-slate-500">Questions can be asked once the research has finished.</p>}
      {items.length === 0 && !disabled && (
        <div className="flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => ask(null, s)}
              disabled={busy}
              className="rounded-full border border-slate-200 bg-surface px-3 py-1 text-xs text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
            >
              {s}
            </button>
          ))}
        </div>
      )}
      <ErrorAlert message={error} />
      {items.length > 0 ? (
        <ul className="space-y-4">
          {items.map((item) => (
            <Answer key={item.id} item={item} sources={sources} />
          ))}
        </ul>
      ) : (
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <MessageCircleQuestion className="h-4 w-4" /> No questions asked yet.
        </div>
      )}
    </div>
  );
}
