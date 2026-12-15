import {
  ArrowRight,
  BookOpenCheck,
  Briefcase,
  Code2,
  Compass,
  Eye,
  GitCompareArrows,
  FileDown,
  FileSearch,
  Globe,
  GraduationCap,
  LineChart,
  Lock,
  Network,
  PenLine,
  Quote,
  Radio,
  RefreshCw,
  Scale,
  ShieldCheck,
  Sparkles,
  Swords,
  UserCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import Background from "../components/Background";
import Logo from "../components/Logo";

const AGENTS = [
  { icon: Compass, name: "Research Planner", text: "Understands your goal and breaks it into focused research questions and search queries." },
  { icon: Globe, name: "Web Researcher", text: "Searches multiple sources, removes duplicates and refines queries when evidence is thin." },
  { icon: FileSearch, name: "Evidence Extractor", text: "Pulls facts and statistics with a verbatim quote, automatically checked against the page." },
  { icon: ShieldCheck, name: "Fact Verifier", text: "Retrieves passages from other sources to support or contradict every claim." },
  { icon: Scale, name: "Research Analyst", text: "Compares findings, explains disagreements and surfaces research gaps." },
  { icon: Eye, name: "Perspective Analyst", text: "Reviews the same evidence from technical, business, ethical and critical viewpoints." },
  { icon: PenLine, name: "Report Writer", text: "Writes a structured report; a validator rejects any citation that doesn't exist." },
];

const V2 = [
  { icon: RefreshCw, title: "Follow-up research", text: "Ask new questions on a finished project. Evidence is kept, and the new report version lists exactly what changed." },
  { icon: Network, title: "Knowledge graph", text: "Explore how questions, claims and sources connect, including which sources support or contradict each claim." },
  { icon: GitCompareArrows, title: "Report comparison", text: "Compare versions or projects: new claims, changed verification results, new contradictions." },
  { icon: Radio, title: "Live execution", text: "Watch the agents work in real time through a server-sent event stream. No fake progress bars." },
];

const TRUST = [
  { icon: Quote, title: "Quote-checked evidence", text: "Every extracted claim must come with an exact quote we find in the source. No quote, no claim." },
  { icon: ShieldCheck, title: "Cross-source verification", text: "Statuses are computed from retrieved evidence, never from the model's confidence." },
  { icon: Swords, title: "Contradictions surfaced", text: "When sources disagree, you see both sides and possible reasons, not a silent pick." },
  { icon: Lock, title: "Injection-resistant", text: "Web pages are treated as untrusted data. References are built from real sources only." },
];

const AUDIENCES = [
  { icon: GraduationCap, title: "Students", text: "Literature overviews with references you can actually open." },
  { icon: Code2, title: "Developers", text: "Compare frameworks, libraries and architectures quickly." },
  { icon: Briefcase, title: "Businesses", text: "Markets, competitors and trends, with the evidence attached." },
  { icon: LineChart, title: "Professionals", text: "Stay on top of your industry with balanced summaries." },
];

function HeroMock() {
  return (
    <div className="relative mx-auto w-full max-w-xl animate-fade-up [animation-delay:200ms]">
      <div className="absolute -inset-4 -z-10 rounded-[2rem] bg-linear-to-br from-indigo-500/20 via-violet-500/10 to-fuchsia-500/20 blur-2xl" />
      <div className="card overflow-hidden">
        <div className="flex items-center gap-1.5 border-b border-slate-100 bg-slate-50/80 px-4 py-3">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-300" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-300" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-300" />
          <span className="ml-3 text-xs font-medium text-slate-400">Research report · Detailed</span>
        </div>
        <div className="space-y-4 p-6">
          <p className="eyebrow">Executive summary</p>
          <h3 className="text-lg font-bold">How is solar power capacity growing worldwide?</h3>
          <p className="text-sm leading-relaxed text-slate-600">
            Installations reached a record level, driven mainly by falling module prices
            <sup className="ml-0.5 font-semibold text-indigo-600">[2, 5]</sup>. Estimates of the growth rate differ between
            agencies because they use different base years<sup className="ml-0.5 font-semibold text-indigo-600">[3]</sup>.
          </p>
          <div className="space-y-2.5">
            {[
              ["Module prices fell sharply", "Supported", "bg-emerald-50 text-emerald-700 ring-emerald-200", "96%"],
              ["Growth rate estimates", "Contradicted", "bg-rose-50 text-rose-700 ring-rose-200", "64%"],
              ["Grid storage is a bottleneck", "Partially supported", "bg-lime-50 text-lime-700 ring-lime-200", "78%"],
            ].map(([claim, status, cls, w]) => (
              <div key={claim} className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-700">{claim}</p>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200/70">
                    <div className="h-full rounded-full bg-linear-to-r from-indigo-500 to-violet-500" style={{ width: w }} />
                  </div>
                </div>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${cls}`}>{status}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="glass absolute -top-5 -right-3 hidden animate-float items-center gap-2 rounded-2xl px-3.5 py-2.5 shadow-xl sm:flex">
        <BookOpenCheck className="h-5 w-5 text-emerald-500" />
        <div>
          <p className="text-xs font-bold text-slate-800">18 citations</p>
          <p className="text-[11px] text-slate-500">0 invalid</p>
        </div>
      </div>
      <div className="glass absolute -bottom-6 -left-4 hidden animate-float-slow items-center gap-2 rounded-2xl px-3.5 py-2.5 shadow-xl sm:flex">
        <FileDown className="h-5 w-5 text-indigo-500" />
        <p className="text-xs font-bold text-slate-800">PDF ready</p>
      </div>
    </div>
  );
}

export default function LandingPage() {
  return (
    <div className="-mt-16">
      {/* Hero */}
      <section className="relative isolate overflow-hidden pt-32 pb-24">
        <Background />
        <div className="mx-auto grid max-w-7xl items-center gap-16 px-4 sm:px-6 lg:grid-cols-2">
          <div className="animate-fade-up">
            <span className="glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold text-indigo-700 shadow-sm">
              <Sparkles className="h-3.5 w-3.5" /> Autonomous multi-agent research
            </span>
            <h1 className="mt-6 text-4xl leading-[1.08] font-extrabold sm:text-5xl lg:text-6xl">
              Research that <span className="text-gradient">proves</span> every claim it makes
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-600">
              Ask a question. ResearchPilot's AI agents plan, search the web, extract evidence, cross-check it across sources and
              deliver a professional report with clickable citations, in minutes.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/register" className="btn-primary px-6 py-3 text-base">
                Start researching free <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#how" className="btn-secondary px-6 py-3 text-base">See how it works</a>
            </div>
            <div className="mt-10 flex flex-wrap gap-x-8 gap-y-3 text-sm text-slate-500">
              {["Clickable citations", "Contradiction detection", "PDF · Word · Markdown"].map((t) => (
                <span key={t} className="flex items-center gap-2">
                  <UserCheck className="h-4 w-4 text-emerald-500" /> {t}
                </span>
              ))}
            </div>
          </div>
          <HeroMock />
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="scroll-mt-20 py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mx-auto max-w-2xl text-center">
            <p className="eyebrow">How it works</p>
            <h2 className="mt-3 text-3xl font-extrabold sm:text-4xl">Seven specialised agents, one reliable report</h2>
            <p className="mt-4 text-slate-600">
              A LangGraph workflow coordinates the agents. It loops back for more evidence when results are thin, and pauses
              for your approval when you want control.
            </p>
          </div>
          <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {AGENTS.map(({ icon: Icon, name, text }, i) => (
              <div key={name} className="card card-hover group relative overflow-hidden p-6">
                <span className="absolute top-5 right-5 font-display text-5xl font-extrabold text-slate-100 transition group-hover:text-indigo-50">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="grid h-12 w-12 place-items-center rounded-xl bg-linear-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-500/25">
                  <Icon className="h-6 w-6" />
                </span>
                <h3 className="relative mt-5 text-lg font-bold">{name}</h3>
                <p className="relative mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* What's new */}
      <section className="pb-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mx-auto max-w-2xl text-center">
            <p className="eyebrow">New in 2.0</p>
            <h2 className="mt-3 text-3xl font-extrabold sm:text-4xl">Research that keeps going</h2>
          </div>
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {V2.map(({ icon: Icon, title, text }) => (
              <div key={title} className="card card-hover p-6">
                <span className="grid h-11 w-11 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="mt-4 font-bold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Trust */}
      <section className="theme-fixed relative isolate overflow-hidden bg-slate-950 py-24 text-white">
        <div aria-hidden className="absolute inset-0 -z-10">
          <div className="absolute top-0 left-1/4 h-96 w-96 rounded-full bg-indigo-600/30 blur-3xl" />
          <div className="absolute right-1/4 bottom-0 h-96 w-96 rounded-full bg-fuchsia-600/20 blur-3xl" />
        </div>
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold tracking-[0.14em] text-indigo-300 uppercase">Built for trust</p>
            <h2 className="mt-3 text-3xl font-extrabold text-white sm:text-4xl">Not another chatbot with web search</h2>
            <p className="mt-4 text-slate-300">
              An AI sounding confident is not proof. ResearchPilot makes every claim earn its place with evidence you can inspect.
            </p>
          </div>
          <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {TRUST.map(({ icon: Icon, title, text }) => (
              <div key={title} className="rounded-2xl border border-white/10 bg-white/5 p-6 backdrop-blur transition hover:border-indigo-400/40 hover:bg-white/[0.08]">
                <Icon className="h-6 w-6 text-indigo-300" />
                <h3 className="mt-4 font-bold text-white">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Audiences */}
      <section className="py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mx-auto max-w-2xl text-center">
            <p className="eyebrow">For everyone</p>
            <h2 className="mt-3 text-3xl font-extrabold sm:text-4xl">Whatever you're researching</h2>
          </div>
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {AUDIENCES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="card card-hover p-6 text-center">
                <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-600">
                  <Icon className="h-7 w-7" />
                </span>
                <h3 className="mt-4 font-bold">{title}</h3>
                <p className="mt-2 text-sm text-slate-600">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="px-4 pb-24 sm:px-6">
        <div className="theme-fixed relative isolate mx-auto max-w-5xl overflow-hidden rounded-3xl bg-linear-to-br from-indigo-600 via-violet-600 to-fuchsia-600 px-8 py-16 text-center shadow-2xl shadow-indigo-500/30">
          <div aria-hidden className="bg-dots absolute inset-0 -z-10 opacity-30" />
          <h2 className="text-3xl font-extrabold text-white sm:text-4xl">Your next report is a question away</h2>
          <p className="mx-auto mt-4 max-w-xl text-indigo-100">Create a free account and run your first research in under two minutes.</p>
          <Link to="/register" className="btn mt-8 bg-white px-6 py-3 text-base text-indigo-700 shadow-xl hover:-translate-y-px hover:bg-indigo-50">
            Get started <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-200 py-10">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 text-sm text-slate-500 sm:flex-row sm:px-6">
          <Logo />
          <p>Evidence-grounded AI research · Built with FastAPI, LangGraph & React</p>
        </div>
      </footer>
    </div>
  );
}
