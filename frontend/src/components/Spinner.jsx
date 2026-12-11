export default function Spinner({ label = "Loading…", small = false }) {
  return (
    <div className={`flex items-center justify-center gap-3 text-slate-500 ${small ? "" : "py-20"}`} role="status">
      <span className={`relative ${small ? "h-4 w-4" : "h-8 w-8"}`}>
        <span className="absolute inset-0 rounded-full border-2 border-indigo-100" />
        <span className="absolute inset-0 animate-spin rounded-full border-2 border-transparent border-t-indigo-600 border-r-violet-500" />
      </span>
      {label && <span className="text-sm font-medium">{label}</span>}
    </div>
  );
}

export function SkeletonList({ rows = 3 }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="card space-y-3 p-5">
          <div className="skeleton h-4 w-2/3" />
          <div className="skeleton h-3 w-1/3" />
        </div>
      ))}
    </div>
  );
}
