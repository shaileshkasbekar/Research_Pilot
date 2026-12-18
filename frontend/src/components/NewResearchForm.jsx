import { ArrowRight, Brain, FileUp, GraduationCap, Loader2, Search, Sparkles, Zap } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";
import DocumentPicker from "./DocumentPicker";
import ErrorAlert from "./ErrorAlert";

const DEPTHS = [
  { value: "quick", label: "Quick", icon: Zap, time: "~2 min", detail: "3 questions · up to 6 sources" },
  { value: "detailed", label: "Detailed", icon: Search, time: "~4 min", detail: "5 questions · up to 12 sources" },
  { value: "deep", label: "Deep", icon: Brain, time: "~8 min", detail: "7 questions · up to 20 sources" },
];

const EXAMPLES = [
  "How is retrieval-augmented generation used in enterprise AI?",
  "Health effects of intermittent fasting: what do recent studies say?",
  "React vs Vue vs Svelte for large web applications",
  "Main barriers to electric vehicle adoption in India",
];

export default function NewResearchForm() {
  const navigate = useNavigate();
  const [topic, setTopic] = useState("");
  const [depth, setDepth] = useState("quick");
  const [approval, setApproval] = useState(false);
  const [academic, setAcademic] = useState(false);
  const [documentIds, setDocumentIds] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (topic.trim().length < 10) {
      setError("Please describe your research topic in at least 10 characters.");
      return;
    }
    setSubmitting(true);
    try {
      const project = await researchService.create({
        topic: topic.trim(),
        depth,
        require_plan_approval: approval,
        include_academic: academic,
        document_ids: documentIds,
      });
      navigate(`/research/${project.id}`);
    } catch (err) {
      setError(getErrorMessage(err));
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit} className="card relative space-y-6 p-6 sm:p-8">
      <div>
        <label htmlFor="topic" className="flex items-center gap-2 font-display text-lg font-bold text-slate-900">
          <Sparkles className="h-5 w-5 text-violet-500" /> What do you want to research?
        </label>
        <div className="group relative mt-3 rounded-2xl bg-linear-to-r from-indigo-500/40 via-violet-500/40 to-fuchsia-500/40 p-px transition focus-within:from-indigo-500 focus-within:via-violet-500 focus-within:to-fuchsia-500">
          <textarea
            id="topic"
            rows={3}
            maxLength={1000}
            className="block w-full resize-none rounded-2xl bg-surface px-5 py-4 text-base text-slate-800 placeholder:text-slate-400 focus:outline-none"
            placeholder="e.g. What are the main barriers to electric vehicle adoption in India, and how are they being addressed?"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(e);
            }}
          />
          <span className="pointer-events-none absolute right-4 bottom-3 text-xs text-slate-400">{topic.length}/1000</span>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="py-1 text-xs font-medium text-slate-400">Try:</span>
          {EXAMPLES.map((ex) => (
            <button
              type="button"
              key={ex}
              onClick={() => setTopic(ex)}
              className="rounded-full border border-slate-200 bg-surface px-3 py-1 text-xs text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
            >
              {ex}
            </button>
          ))}
        </div>
      </div>

      <fieldset>
        <legend className="label">Research depth</legend>
        <div className="grid gap-3 sm:grid-cols-3">
          {DEPTHS.map(({ value, label, icon: Icon, time, detail }) => {
            const active = depth === value;
            return (
              <label
                key={value}
                className={`relative cursor-pointer rounded-2xl border p-4 transition ${
                  active
                    ? "border-indigo-500 bg-linear-to-br from-indigo-50 to-violet-50 shadow-md shadow-indigo-500/10 ring-1 ring-indigo-500"
                    : "border-slate-200 bg-surface hover:border-indigo-200 hover:bg-slate-50"
                }`}
              >
                <input type="radio" name="depth" value={value} checked={active} onChange={() => setDepth(value)} className="sr-only" />
                <div className="flex items-center justify-between">
                  <span className={`grid h-9 w-9 place-items-center rounded-xl ${active ? "bg-linear-to-br from-indigo-500 to-violet-600 text-white shadow" : "bg-slate-100 text-slate-500"}`}>
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                  <span className="text-xs font-semibold text-slate-400">{time}</span>
                </div>
                <span className="mt-3 block font-semibold text-slate-900">{label}</span>
                <span className="block text-xs text-slate-500">{detail}</span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend className="label flex items-center gap-2">
          <FileUp className="h-4 w-4 text-slate-400" /> Your own documents <span className="font-normal text-slate-400">(optional)</span>
        </legend>
        <p className="-mt-1 mb-3 text-sm text-slate-500">
          Add reports, notes or papers you already have. The agents read them next to the web results and cite them like any other source.
        </p>
        <DocumentPicker selected={documentIds} onChange={setDocumentIds} />
      </fieldset>

      <div className="space-y-5 border-t border-slate-100 pt-6">
        <div className="grid gap-4 sm:grid-cols-2">
          <Toggle
            checked={academic}
            onChange={setAcademic}
            icon={GraduationCap}
            title="Include academic papers"
            detail="Also search arXiv, PubMed and Semantic Scholar."
          />
          <Toggle
            checked={approval}
            onChange={setApproval}
            title="Review the plan before searching"
            detail="Edit the research questions before the agents start."
          />
        </div>
        <div className="flex justify-end">
        <button type="submit" className="btn-primary w-full px-6 py-3 text-base sm:w-auto" disabled={submitting}>
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {submitting ? "Starting agents…" : "Start research"}
          {!submitting && <ArrowRight className="h-4 w-4" />}
        </button>
        </div>
      </div>
      <ErrorAlert message={error} />
    </form>
  );
}

function Toggle({ checked, onChange, title, detail, icon: Icon }) {
  return (
    <label className="flex cursor-pointer items-start gap-3">
      <span className="relative mt-0.5 inline-flex">
        <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
        <span className="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-indigo-600 peer-focus-visible:ring-4 peer-focus-visible:ring-indigo-100" />
        <span className="absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white shadow transition peer-checked:translate-x-5" />
      </span>
      <span className="text-sm">
        <span className="flex items-center gap-1.5 font-medium text-slate-800">
          {Icon && <Icon className="h-4 w-4 shrink-0 text-indigo-500" />}
          {title}
        </span>
        <span className="text-slate-500">{detail}</span>
      </span>
    </label>
  );
}
