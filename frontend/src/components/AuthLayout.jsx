import { CheckCircle2, Quote } from "lucide-react";
import Logo from "./Logo";
import ThemeToggle from "./ThemeToggle";

const POINTS = [
  "Plans, searches and verifies research autonomously",
  "Every claim linked to a quote from a real source",
  "Contradictions between sources explained",
  "Professional reports with clickable citations and PDF export",
];

export default function AuthLayout({ title, subtitle, children }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      {/* Brand panel */}
      <aside className="theme-fixed relative isolate hidden overflow-hidden bg-slate-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden className="absolute inset-0 -z-10">
          <div className="absolute -top-32 -left-32 h-[28rem] w-[28rem] animate-float rounded-full bg-indigo-600/40 blur-3xl" />
          <div className="absolute -right-24 -bottom-24 h-[26rem] w-[26rem] animate-float-slow rounded-full bg-fuchsia-600/30 blur-3xl" />
          <div className="bg-dots absolute inset-0 opacity-40" />
        </div>
        <Logo light />
        <div className="max-w-md">
          <h2 className="text-4xl leading-tight font-extrabold text-white">
            Your autonomous <span className="bg-linear-to-r from-indigo-300 to-fuchsia-300 bg-clip-text text-transparent">research team</span>, on demand
          </h2>
          <ul className="mt-8 space-y-4">
            {POINTS.map((p) => (
              <li key={p} className="flex items-start gap-3 text-slate-300">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
                {p}
              </li>
            ))}
          </ul>
        </div>
        <figure className="max-w-md rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur">
          <Quote className="h-5 w-5 text-indigo-300" />
          <blockquote className="mt-3 text-sm leading-relaxed text-slate-300">
            An AI sounding confident is not proof. ResearchPilot only trusts what it can show you in a source.
          </blockquote>
          <figcaption className="mt-3 text-xs font-semibold text-slate-400">The ResearchPilot principle</figcaption>
        </figure>
      </aside>

      {/* Form panel */}
      <main className="relative flex items-center justify-center px-4 py-12 sm:px-8">
        <ThemeToggle className="absolute top-5 right-5" />
        <div className="bg-dots absolute inset-0 -z-10 [mask-image:radial-gradient(ellipse_at_center,black,transparent_70%)]" />
        <div className="w-full max-w-md animate-fade-up">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-3xl font-extrabold">{title}</h1>
          <p className="mt-2 text-slate-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
        </div>
      </main>
    </div>
  );
}
