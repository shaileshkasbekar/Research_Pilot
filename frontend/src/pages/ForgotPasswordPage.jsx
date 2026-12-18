import { ArrowLeft, Loader2, MailCheck, Send } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import ErrorAlert from "../components/ErrorAlert";
import { getErrorMessage } from "../services/api";
import { authService } from "../services/researchService";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await authService.forgotPassword(email.trim());
      setSent(true);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Reset your password" subtitle="We will email you a link to choose a new password.">
      {sent ? (
        <div className="space-y-5 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
            <MailCheck className="h-7 w-7" />
          </span>
          <p className="text-sm text-slate-600">
            If an account exists for <span className="font-semibold text-slate-900">{email}</span>, a reset link is on
            its way. The link works once and expires in 30 minutes. Check your spam folder too.
          </p>
          <Link to="/login" className="btn-secondary w-full py-3"><ArrowLeft className="h-4 w-4" /> Back to log in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-5">
          <div>
            <label className="label" htmlFor="email">Email address</label>
            <input id="email" type="email" required autoFocus autoComplete="email" placeholder="you@example.com" className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <ErrorAlert message={error} />
          <button className="btn-primary w-full py-3" disabled={busy}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            {busy ? "Sending…" : "Send reset link"}
          </button>
          <p className="text-center text-sm text-slate-500">
            Remembered it? <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-500">Log in</Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
