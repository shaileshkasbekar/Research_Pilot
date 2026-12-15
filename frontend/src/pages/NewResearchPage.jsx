import { Compass, Eye, FileSearch, Globe, PenLine, Scale, ShieldCheck, Sparkles } from "lucide-react";
import NewResearchForm from "../components/NewResearchForm";
import { PageHeader } from "../components/ui";

const STEPS = [
  [Compass, "Plan", "Breaks your topic into focused research questions (you can review them first)."],
  [Globe, "Search & read", "Searches the web, skips unsafe or private addresses, and reads each page."],
  [FileSearch, "Extract", "Pulls out claims, each tied to a verbatim quote from its source."],
  [ShieldCheck, "Verify", "Checks every claim against passages from other, independent sources."],
  [Scale, "Analyse", "Compares findings, explains contradictions and finds gaps."],
  [Eye, "Perspectives", "Reviews the evidence from technical, business, ethical and critical angles."],
  [PenLine, "Write & cite", "Writes the report; every citation is validated against collected sources."],
];

export default function NewResearchPage() {
  return (
    <>
      <PageHeader
        eyebrow="Research configuration"
        icon={Sparkles}
        title="Start a new research"
        description="Describe what you want to know. ResearchPilot's agents plan, search, verify and write a cited report."
      />
      <div className="grid gap-8 xl:grid-cols-[1fr_320px]">
        <NewResearchForm />
        <aside className="card h-fit p-6">
          <p className="eyebrow">What happens next</p>
          <ol className="mt-4 space-y-4">
            {STEPS.map(([Icon, title, text], i) => (
              <li key={title} className="flex gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Icon className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-slate-900">{i + 1}. {title}</p>
                  <p className="text-xs leading-relaxed text-slate-500">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </>
  );
}
