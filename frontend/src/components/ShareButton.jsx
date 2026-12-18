import { Check, Copy, Globe, Link2, Loader2, Share2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { getErrorMessage } from "../services/api";
import { researchService } from "../services/researchService";

/** Create, copy or turn off a read-only public link to the latest report. */
export default function ShareButton({ projectId, initialToken }) {
  const [open, setOpen] = useState(false);
  const [link, setLink] = useState(initialToken ? `${window.location.origin}/shared/${initialToken}` : "");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const box = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => {
      if (box.current && !box.current.contains(e.target)) setOpen(false);
    };
    const esc = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const run = async (fn) => {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const create = () =>
    run(async () => {
      const share = await researchService.share(projectId);
      // The page origin is used so the link always matches where the app is opened.
      setLink(`${window.location.origin}${share.path}`);
    });
  const revoke = () =>
    run(async () => {
      await researchService.unshare(projectId);
      setLink("");
    });
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Could not copy automatically. Select the link and copy it.");
    }
  };

  return (
    <div className="relative" ref={box}>
      <button className="btn-secondary" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="dialog">
        {link ? <Globe className="h-4 w-4 text-emerald-600" /> : <Share2 className="h-4 w-4" />} Share
      </button>
      {open && (
        <div role="dialog" aria-label="Share report" className="absolute right-0 z-40 mt-2 w-[22rem] max-w-[90vw] rounded-2xl border border-slate-200 bg-surface p-5 shadow-2xl shadow-slate-900/15">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="font-semibold text-slate-900">Share a read-only link</p>
              <p className="mt-1 text-xs text-slate-500">
                Anyone with the link can read the latest report version and download its PDF. They cannot see your
                account, other projects or the workspace.
              </p>
            </div>
            <button onClick={() => setOpen(false)} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
          {link ? (
            <div className="mt-4 space-y-3">
              <div className="flex gap-2">
                <input readOnly value={link} className="input flex-1 text-xs" aria-label="Public link" onFocus={(e) => e.target.select()} />
                <button className="btn-primary shrink-0 px-3" onClick={copy} aria-label="Copy link">
                  {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                </button>
              </div>
              <button className="text-xs font-semibold text-rose-600 hover:text-rose-500" onClick={revoke} disabled={busy}>
                {busy ? "Turning off…" : "Turn off link"}
              </button>
            </div>
          ) : (
            <button className="btn-primary mt-4 w-full" onClick={create} disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />} Create public link
            </button>
          )}
          {error && <p className="mt-3 text-xs text-rose-600">{error}</p>}
        </div>
      )}
    </div>
  );
}
