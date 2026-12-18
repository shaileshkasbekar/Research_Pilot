import { ArrowRight, CheckCircle2, Loader2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { useAuth } from "../context/AuthContext";
import { getErrorMessage } from "../services/api";
import { authService } from "../services/researchService";

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const { user, refreshUser } = useAuth();
  const [state, setState] = useState(token ? "checking" : "error");
  const [message, setMessage] = useState(token ? "" : "This page needs the link from the verification email.");
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // React StrictMode runs effects twice in development
    authService
      .verifyEmail(token)
      .then(() => {
        setState("done");
        refreshUser?.();
      })
      .catch((err) => {
        setState("error");
        setMessage(getErrorMessage(err));
      });
  }, [token, refreshUser]);

  return (
    <AuthLayout title="Email verification" subtitle="Confirming that this email address belongs to you.">
      <div className="space-y-5 text-center">
        {state === "checking" && <Loader2 className="mx-auto h-10 w-10 animate-spin text-indigo-500" />}
        {state === "done" && (
          <>
            <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-7 w-7" />
            </span>
            <p className="text-sm text-slate-600">Your email address is verified. Thank you!</p>
          </>
        )}
        {state === "error" && (
          <>
            <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-rose-50 text-rose-600">
              <XCircle className="h-7 w-7" />
            </span>
            <p className="text-sm text-slate-600">{message}</p>
            <p className="text-xs text-slate-500">You can send a new link from Settings.</p>
          </>
        )}
        {state !== "checking" && (
          <Link to={user ? "/dashboard" : "/login"} className="btn-primary w-full py-3">
            {user ? "Go to dashboard" : "Log in"} <ArrowRight className="h-4 w-4" />
          </Link>
        )}
      </div>
    </AuthLayout>
  );
}
