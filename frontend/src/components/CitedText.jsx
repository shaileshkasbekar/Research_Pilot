/**
 * Renders report text: paragraphs, "- " bullet lists, **bold**, *italic*, and
 * inline citations like [3] or [2, 5] as chips that link to the source and
 * show a preview card on hover.
 */
const CITATION = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

export function CitationChip({ n, source }) {
  if (!source) return <span className="font-mono text-[11px] text-slate-400">{n}</span>;
  return (
    <span className="group/cite relative inline-block">
      <a
        href={source.url}
        target="_blank"
        rel="noopener noreferrer"
        className="mx-px inline-grid h-[18px] min-w-[18px] place-items-center rounded-md bg-indigo-50 px-1 align-[2px] font-mono text-[10.5px] font-bold text-indigo-700 ring-1 ring-indigo-200/70 transition hover:bg-indigo-600 hover:text-white"
      >
        {n}
      </a>
      <span className="pointer-events-none invisible absolute bottom-full left-1/2 z-30 mb-2 w-72 -translate-x-1/2 translate-y-1 rounded-xl border border-slate-200 bg-surface p-3 text-left opacity-0 shadow-2xl shadow-slate-900/15 transition group-hover/cite:visible group-hover/cite:translate-y-0 group-hover/cite:opacity-100">
        <span className="block text-[11px] font-semibold tracking-wide text-indigo-600 uppercase">Source {n} · {source.domain}</span>
        <span className="mt-1 line-clamp-3 block text-sm leading-snug font-semibold text-slate-800 not-italic">{source.title}</span>
        {source.published_date && <span className="mt-1 block text-xs text-slate-400">Published {source.published_date}</span>}
      </span>
    </span>
  );
}

function renderEmphasis(text, keyBase) {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((chunk, i) => {
    const key = `${keyBase}-${i}`;
    if (chunk.startsWith("**") && chunk.endsWith("**")) return <strong key={key} className="font-semibold text-slate-900">{chunk.slice(2, -2)}</strong>;
    if (chunk.startsWith("*") && chunk.endsWith("*") && chunk.length > 2) return <em key={key} className="text-slate-500">{chunk.slice(1, -1)}</em>;
    return <span key={key}>{chunk}</span>;
  });
}

export function Inline({ text, sources }) {
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(CITATION)) {
    if (match.index > last) parts.push(...renderEmphasis(text.slice(last, match.index), `t${last}`));
    const nums = match[1].split(",").map((n) => parseInt(n.trim(), 10));
    parts.push(
      <span key={`c${match.index}`} className="whitespace-nowrap">
        {nums.map((n) => <CitationChip key={n} n={n} source={sources[n]} />)}
      </span>,
    );
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push(...renderEmphasis(text.slice(last), `t${last}`));
  return <>{parts}</>;
}

export default function CitedText({ text, sources = {}, className = "" }) {
  if (!text) return null;
  const blocks = text.split(/\n\s*\n/).filter((b) => b.trim());
  return (
    <div className={`space-y-4 text-[15.5px] leading-[1.8] text-slate-700 ${className}`}>
      {blocks.map((block, i) => {
        const lines = block.split("\n").map((l) => l.trim()).filter(Boolean);
        const isList = lines.every((l) => /^[-*•]\s+/.test(l));
        if (isList) {
          return (
            <ul key={i} className="space-y-2.5">
              {lines.map((l, j) => (
                <li key={j} className="relative pl-6">
                  <span className="absolute top-[0.7em] left-1 h-1.5 w-1.5 rounded-full bg-linear-to-br from-indigo-500 to-violet-500" />
                  <Inline text={l.replace(/^[-*•]\s+/, "")} sources={sources} />
                </li>
              ))}
            </ul>
          );
        }
        return (
          <p key={i}>
            <Inline text={lines.join(" ")} sources={sources} />
          </p>
        );
      })}
    </div>
  );
}
