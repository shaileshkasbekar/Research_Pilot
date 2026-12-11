import { ClipboardCheck, Loader2, Plus, Rocket, Trash2 } from "lucide-react";
import { useState } from "react";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";
import ErrorAlert from "./ErrorAlert";

/** Human-in-the-loop: review and edit the research plan before searching starts. */
export default function PlanApproval({ project, onApproved }) {
  const [questions, setQuestions] = useState(
    project.questions.map((q) => ({ question: q.question, queries: q.search_queries.join("\n") })),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const update = (i, field, value) => setQuestions((qs) => qs.map((q, j) => (j === i ? { ...q, [field]: value } : q)));

  const approve = async () => {
    setError("");
    const payload = questions
      .map((q) => ({
        question: q.question.trim(),
        search_queries: q.queries.split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 4),
      }))
      .filter((q) => q.question);
    if (!payload.length || payload.some((q) => q.question.length < 5 || !q.search_queries.length)) {
      setError("Each question needs at least 5 characters and one search query.");
      return;
    }
    setSaving(true);
    try {
      onApproved(await researchService.approve(project.id, payload));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="card animate-fade-up overflow-hidden">
      <div className="flex items-start gap-4 border-b border-amber-100 bg-linear-to-r from-amber-50 to-orange-50 p-6">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-amber-400 text-white shadow-lg shadow-amber-500/30">
          <ClipboardCheck className="h-5 w-5" />
        </span>
        <div>
          <h2 className="text-lg font-bold">Review the research plan</h2>
          <p className="text-sm text-slate-600">
            Edit, remove or add questions. Put one search query per line. The agents start when you approve.
          </p>
        </div>
      </div>
      <div className="space-y-4 p-6">
        {questions.map((q, i) => (
          <div key={i} className="group rounded-2xl border border-slate-200 p-4 transition focus-within:border-indigo-300 focus-within:ring-4 focus-within:ring-indigo-50">
            <div className="mb-2 flex items-center justify-between">
              <span className="flex items-center gap-2 text-xs font-bold tracking-wide text-slate-400 uppercase">
                <span className="grid h-6 w-6 place-items-center rounded-lg bg-indigo-50 text-indigo-600">{i + 1}</span>
                Research question
              </span>
              {questions.length > 1 && (
                <button className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600" onClick={() => setQuestions((qs) => qs.filter((_, j) => j !== i))} aria-label="Remove question">
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
            <input className="input font-medium" value={q.question} placeholder="What should be investigated?" onChange={(e) => update(i, "question", e.target.value)} maxLength={400} />
            <textarea className="input mt-2 font-mono text-xs" rows={2} placeholder="search query (one per line)" value={q.queries} onChange={(e) => update(i, "queries", e.target.value)} />
          </div>
        ))}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          {questions.length < 10 ? (
            <button className="btn-secondary" onClick={() => setQuestions((qs) => [...qs, { question: "", queries: "" }])}>
              <Plus className="h-4 w-4" /> Add question
            </button>
          ) : <span />}
          <button className="btn-primary px-6 py-3" onClick={approve} disabled={saving}>
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Rocket className="h-4 w-4" />}
            {saving ? "Launching agents…" : "Approve & start research"}
          </button>
        </div>
        <ErrorAlert message={error} />
      </div>
    </section>
  );
}
