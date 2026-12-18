import { BadgeCheck, KeyRound, Loader2, MailWarning, Monitor, Moon, Settings, Sun, Trash2, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import ErrorAlert from "../components/ErrorAlert";
import PasswordInput from "../components/PasswordInput";
import { PageHeader } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { getErrorMessage } from "../services/api";
import { authService, healthService } from "../services/researchService";

function Panel({ icon: Icon, title, description, children, danger }) {
  return (
    <section className={`card p-6 ${danger ? "ring-1 ring-rose-200" : ""}`}>
      <div className="mb-5 flex items-start gap-3">
        <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${danger ? "bg-rose-50 text-rose-600" : "bg-indigo-50 text-indigo-600"}`}>
          <Icon className="h-4.5 w-4.5" />
        </span>
        <div>
          <h2 className="font-bold">{title}</h2>
          {description && <p className="text-sm text-slate-500">{description}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

function Saved({ show }) {
  return show ? <span className="text-sm font-medium text-emerald-600">Saved</span> : null;
}

function EmailStatus({ user }) {
  const [state, setState] = useState({ busy: false, message: "", error: "" });
  if (!user) return null;
  if (user.email_verified) {
    return (
      <p className="mt-5 flex items-center gap-2 border-t border-slate-100 pt-4 text-sm text-emerald-700">
        <BadgeCheck className="h-4 w-4" /> Email address verified
      </p>
    );
  }
  const resend = async () => {
    setState({ busy: true, message: "", error: "" });
    try {
      const r = await authService.resendVerification();
      setState({
        busy: false,
        error: "",
        message: r.email_configured === false
          ? "Email sending is not set up on this server, so the link was written to the server log instead."
          : "Verification email sent. Open the link in it to finish.",
      });
    } catch (err) {
      setState({ busy: false, message: "", error: getErrorMessage(err) });
    }
  };
  return (
    <div className="mt-5 space-y-3 border-t border-slate-100 pt-4">
      <p className="flex items-center gap-2 text-sm text-amber-700">
        <MailWarning className="h-4 w-4" /> Email address not verified yet
      </p>
      <button className="btn-secondary" onClick={resend} disabled={state.busy}>
        {state.busy && <Loader2 className="h-4 w-4 animate-spin" />} Send verification email
      </button>
      {state.message && <p className="text-xs text-slate-500">{state.message}</p>}
      <ErrorAlert message={state.error} />
    </div>
  );
}

export default function SettingsPage() {
  const { user, setUser, logout } = useAuth();
  const { preference, setPreference } = useTheme();
  const navigate = useNavigate();
  const [name, setName] = useState(user?.full_name || "");
  const [profile, setProfile] = useState({ busy: false, error: "", saved: false });
  const [pw, setPw] = useState({ current: "", next: "", busy: false, error: "", saved: false });
  const [del, setDel] = useState({ password: "", confirm: "", busy: false, error: "" });
  const [health, setHealth] = useState(null);

  useEffect(() => {
    healthService.check().then(setHealth).catch(() => setHealth(null));
  }, []);

  const saveProfile = async (e) => {
    e.preventDefault();
    setProfile({ busy: true, error: "", saved: false });
    try {
      setUser(await authService.updateProfile({ full_name: name }));
      setProfile({ busy: false, error: "", saved: true });
    } catch (err) {
      setProfile({ busy: false, error: getErrorMessage(err), saved: false });
    }
  };

  const savePassword = async (e) => {
    e.preventDefault();
    if (pw.next.length < 8) {
      setPw((s) => ({ ...s, error: "The new password needs at least 8 characters." }));
      return;
    }
    setPw((s) => ({ ...s, busy: true, error: "", saved: false }));
    try {
      await authService.changePassword({ current_password: pw.current, new_password: pw.next });
      setPw({ current: "", next: "", busy: false, error: "", saved: true });
    } catch (err) {
      setPw((s) => ({ ...s, busy: false, error: getErrorMessage(err) }));
    }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    setDel((s) => ({ ...s, busy: true, error: "" }));
    try {
      await authService.deleteAccount(del.password);
      logout();
      navigate("/", { replace: true });
    } catch (err) {
      setDel((s) => ({ ...s, busy: false, error: getErrorMessage(err) }));
    }
  };

  const themes = [
    ["dark", "Dark", Moon],
    ["light", "Light", Sun],
    ["system", "System", Monitor],
  ];

  return (
    <>
      <PageHeader eyebrow="Settings" icon={Settings} title="Settings" description="Your profile, password, appearance and account." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Panel icon={UserRound} title="Profile" description={user?.email}>
          <form onSubmit={saveProfile} className="space-y-4">
            <div>
              <label className="label" htmlFor="full_name">Full name</label>
              <input id="full_name" className="input" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="flex items-center gap-3">
              <button className="btn-primary" disabled={profile.busy || !name.trim() || name.trim() === user?.full_name}>
                {profile.busy && <Loader2 className="h-4 w-4 animate-spin" />} Save profile
              </button>
              <Saved show={profile.saved} />
            </div>
            <ErrorAlert message={profile.error} />
          </form>
          <EmailStatus user={user} />
        </Panel>

        <Panel icon={Moon} title="Appearance" description="ResearchPilot is designed dark-first. Your choice is saved on this device.">
          <div className="grid grid-cols-3 gap-3">
            {themes.map(([value, label, Icon]) => (
              <button
                key={value}
                onClick={() => setPreference(value)}
                className={`flex flex-col items-center gap-2 rounded-2xl border p-4 text-sm font-semibold transition ${
                  preference === value ? "border-indigo-500 bg-indigo-50 text-indigo-700 ring-1 ring-indigo-500" : "border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
                aria-pressed={preference === value}
              >
                <Icon className="h-5 w-5" /> {label}
              </button>
            ))}
          </div>
          {health && (
            <dl className="mt-6 grid grid-cols-2 gap-x-4 gap-y-2 border-t border-slate-100 pt-4 text-xs">
              <dt className="text-slate-500">API version</dt><dd className="text-right font-medium text-slate-800">{health.version}</dd>
              <dt className="text-slate-500">Database</dt><dd className="text-right font-medium text-slate-800">{health.database_backend} · {health.database}</dd>
              <dt className="text-slate-500">Search provider</dt><dd className="text-right font-medium text-slate-800">{health.search_provider}</dd>
              <dt className="text-slate-500">Language model</dt><dd className="text-right font-medium text-slate-800">{health.llm_configured ? "configured" : "missing API key"}</dd>
              <dt className="text-slate-500">Live updates</dt><dd className="text-right font-medium text-slate-800">{health.live_updates}</dd>
            </dl>
          )}
        </Panel>

        <Panel icon={KeyRound} title="Change password">
          <form onSubmit={savePassword} className="space-y-4">
            <div>
              <label className="label" htmlFor="current_password">Current password</label>
              <PasswordInput id="current_password" value={pw.current} onChange={(e) => setPw((s) => ({ ...s, current: e.target.value }))} autoComplete="current-password" />
            </div>
            <div>
              <label className="label" htmlFor="new_password">New password</label>
              <PasswordInput id="new_password" value={pw.next} onChange={(e) => setPw((s) => ({ ...s, next: e.target.value }))} autoComplete="new-password" />
              <p className="mt-1 text-xs text-slate-400">At least 8 characters.</p>
            </div>
            <div className="flex items-center gap-3">
              <button className="btn-primary" disabled={pw.busy || !pw.current || !pw.next}>
                {pw.busy && <Loader2 className="h-4 w-4 animate-spin" />} Update password
              </button>
              <Saved show={pw.saved} />
            </div>
            <ErrorAlert message={pw.error} />
          </form>
        </Panel>

        <Panel icon={Trash2} title="Delete account" description="Permanently deletes your account, all research, sources and reports." danger>
          <form onSubmit={deleteAccount} className="space-y-4">
            <div>
              <label className="label" htmlFor="delete_password">Password</label>
              <PasswordInput id="delete_password" value={del.password} onChange={(e) => setDel((s) => ({ ...s, password: e.target.value }))} autoComplete="current-password" />
            </div>
            <div>
              <label className="label" htmlFor="delete_confirm">Type DELETE to confirm</label>
              <input id="delete_confirm" className="input" value={del.confirm} onChange={(e) => setDel((s) => ({ ...s, confirm: e.target.value }))} />
            </div>
            <button className="btn-danger" disabled={del.busy || !del.password || del.confirm !== "DELETE"}>
              {del.busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />} Delete my account
            </button>
            <ErrorAlert message={del.error} />
          </form>
        </Panel>
      </div>
    </>
  );
}
