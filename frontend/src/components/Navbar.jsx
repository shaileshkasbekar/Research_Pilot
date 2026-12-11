import { LayoutDashboard, LogOut, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import Logo from "./Logo";
import ThemeToggle from "./ThemeToggle";

function initials(name = "") {
  return name.split(" ").filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "U";
}

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const menu = useRef(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    const onClick = (e) => menu.current && !menu.current.contains(e.target) && setOpen(false);
    window.addEventListener("scroll", onScroll);
    document.addEventListener("mousedown", onClick);
    return () => {
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("mousedown", onClick);
    };
  }, []);

  if (pathname === "/login" || pathname === "/register") return null;

  const navLink = ({ isActive }) =>
    `flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
      isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <header
      className={`sticky top-0 z-40 transition-all duration-300 ${
        scrolled ? "glass shadow-[0_8px_30px_-12px_rgba(15,23,42,0.15)]" : "bg-transparent"
      }`}
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Logo />
        {user ? (
          <div className="flex items-center gap-2">
            <nav className="hidden items-center gap-1 sm:flex">
              <NavLink to="/" end className={navLink}>
                <LayoutDashboard className="h-4 w-4" /> Dashboard
              </NavLink>
            </nav>
            <Link to="/#new" onClick={() => setTimeout(() => document.getElementById("topic")?.focus(), 50)} className="btn-primary hidden px-3.5 py-2 sm:inline-flex">
              <Plus className="h-4 w-4" /> New research
            </Link>
            <ThemeToggle />
            <div className="relative" ref={menu}>
              <button
                onClick={() => setOpen((o) => !o)}
                className="ml-1 grid h-9 w-9 place-items-center rounded-full bg-linear-to-br from-indigo-500 to-violet-600 text-xs font-bold text-white ring-4 ring-surface shadow-md transition hover:scale-105"
                aria-label="Account menu"
              >
                {initials(user.full_name)}
              </button>
              {open && (
                <div className="card absolute right-0 mt-2 w-60 animate-fade-up p-2">
                  <div className="px-3 py-2">
                    <p className="truncate text-sm font-semibold text-slate-900">{user.full_name}</p>
                    <p className="truncate text-xs text-slate-500">{user.email}</p>
                  </div>
                  <div className="my-1 h-px bg-slate-100" />
                  <button
                    onClick={() => {
                      logout();
                      navigate("/");
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <LogOut className="h-4 w-4" /> Log out
                  </button>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link to="/login" className="btn-ghost">Log in</Link>
            <Link to="/register" className="btn-primary">Get started</Link>
          </div>
        )}
      </div>
    </header>
  );
}
