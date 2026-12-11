import { Link } from "react-router-dom";

export function LogoMark({ className = "h-8 w-8" }) {
  return (
    <span className={`relative grid place-items-center rounded-xl bg-linear-to-br from-indigo-500 via-violet-600 to-fuchsia-500 shadow-lg shadow-indigo-500/30 ${className}`}>
      <svg viewBox="0 0 24 24" className="h-[58%] w-[58%] text-white" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
        <circle cx="10.5" cy="10.5" r="5.5" />
        <path d="m15 15 4.5 4.5" />
        <path d="M8.5 10.5h4M10.5 8.5v4" strokeWidth="2" />
      </svg>
    </span>
  );
}

export default function Logo({ to = "/", light = false }) {
  return (
    <Link to={to} className="group flex items-center gap-2.5">
      <LogoMark />
      <span className={`font-display text-lg font-bold tracking-tight ${light ? "text-white" : "text-slate-900"}`}>
        Research<span className={light ? "text-indigo-200" : "text-gradient"}>Pilot</span>
      </span>
    </Link>
  );
}
