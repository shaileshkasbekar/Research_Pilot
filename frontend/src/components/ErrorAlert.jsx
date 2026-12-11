import { AlertCircle, RotateCw } from "lucide-react";

export default function ErrorAlert({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="flex animate-fade-in items-start gap-3 rounded-xl border border-rose-200 bg-rose-50/80 px-4 py-3 text-sm text-rose-700" role="alert">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span className="flex-1">{message}</span>
      {onRetry && (
        <button className="inline-flex items-center gap-1 font-semibold hover:underline" onClick={onRetry}>
          <RotateCw className="h-3.5 w-3.5" /> Retry
        </button>
      )}
    </div>
  );
}
