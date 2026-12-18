import { ArrowRight, CheckCircle2, KeyRound, Loader2 } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import ErrorAlert from "../components/ErrorAlert";
import PasswordInput from "../components/PasswordInput";
import { getErrorMessage } from "../services/api";
import { authService } from "../services/researchService";

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(token ? "" : "This page needs the link from the reset email.");

  const submit = async (e) => {
    e.preventDefault();
    if (password.length < 8) return setError("The password must be at least 8 characters.");
    if (password !== confirm) return setError("The two passwords do not match.");
    setBusy(true);
    setError("");
    try {
      await authService.resetPassword(token, password);
      setDone(true);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Choose a new password" subtitle="Use at least 8 characters.">
      {done ? (
        <div className="space-y-5 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-7 w-7" />
          </span>
          <p className="text-sm text-slate-600">Your password was changed. You can now log in with the new password.</p>
          <Link to="/login" className="btn-primary w-full py-3">Log in <ArrowRight className="h-4 w-4" /></Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-5">
          <div>
            <label className="label" htmlFor="password">New password</label>
            <PasswordInput id="password" required autoFocus autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="confirm">Repeat the new password</label>
            <PasswordInput id="confirm" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </div>
          <ErrorAlert message={error} />
          <button className="btn-primary w-full py-3" disabled={busy || !token}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
            {busy ? "Saving…" : "Save new password"}
          </button>
          <p className="text-center text-sm text-slate-500">
            Link expired? <Link to="/forgot-password" className="font-semibold text-indigo-600 hover:text-indigo-500">Request a new one</Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
