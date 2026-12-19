import { ArrowRight, Loader2 } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import ErrorAlert from "../components/ErrorAlert";
import PasswordInput from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";
import { getErrorMessage } from "../services/api";

function strength(pw) {
  let score = 0;
  if (pw.length >= 8) score++;
  if (pw.length >= 12) score++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
  return score;
}
const STRENGTH = [
  ["Too short", "bg-rose-400"],
  ["Weak", "bg-orange-400"],
  ["Fair", "bg-amber-400"],
  ["Good", "bg-lime-500"],
  ["Strong", "bg-emerald-500"],
];

export default function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));
  const score = form.password ? strength(form.password) : -1;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.password.length < 8) return setError("Password must be at least 8 characters.");
    if (form.password !== form.confirm) return setError("Passwords do not match.");
    setBusy(true);
    try {
      await register(form.name.trim(), form.email, form.password);
      navigate("/login", { replace: true, state: { registered: true, email: form.email } });
    } catch (err) {
      setError(getErrorMessage(err));
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Create your account" subtitle="Start producing evidence-grounded research reports.">
      <form onSubmit={submit} className="space-y-5">
        <div>
          <label className="label" htmlFor="name">Full name</label>
          <input id="name" required autoFocus maxLength={120} placeholder="Ada Lovelace" className="input" value={form.name} onChange={set("name")} />
        </div>
        <div>
          <label className="label" htmlFor="email">Email address</label>
          <input id="email" type="email" required autoComplete="email" placeholder="you@example.com" className="input" value={form.email} onChange={set("email")} />
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="password">Password</label>
            <PasswordInput id="password" required minLength={8} maxLength={72} autoComplete="new-password" value={form.password} onChange={set("password")} />
          </div>
          <div>
            <label className="label" htmlFor="confirm">Confirm password</label>
            <PasswordInput id="confirm" required autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />
          </div>
        </div>
        {score >= 0 && (
          <div className="flex items-center gap-3">
            <div className="flex flex-1 gap-1">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className={`h-1.5 flex-1 rounded-full transition ${i < Math.max(score, 1) ? STRENGTH[score][1] : "bg-slate-200"}`} />
              ))}
            </div>
            <span className="w-16 text-right text-xs font-medium text-slate-500">{STRENGTH[score][0]}</span>
          </div>
        )}
        <ErrorAlert message={error} />
        <button className="btn-primary w-full py-3" disabled={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4" />}
          {busy ? "Creating account…" : "Create account"}
        </button>
        <p className="text-center text-sm text-slate-500">
          Already have an account? <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-500">Log in</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
