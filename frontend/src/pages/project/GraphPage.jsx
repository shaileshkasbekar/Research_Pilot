import { ExternalLink, Maximize2, Minus, Network, Plus, Quote, Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CredibilityBadge, VERIFICATION, VerificationBadge } from "../../components/Badges";
import ErrorAlert from "../../components/ErrorAlert";
import Spinner from "../../components/Spinner";
import { EmptyState } from "../../components/ui";
import { getErrorMessage } from "../../services/api";
import { researchService } from "../../services/researchService";
import { useProject } from "./ProjectLayout";
import { linkProps } from "../../utils/sources";

const CLAIM_COLOR = { supported: "#10b981", partially_supported: "#84cc16", contradicted: "#f43f5e", unverified: "#94a3b8" };
const SOURCE_COLOR = { high: "#1b64be", medium: "#338ced", low: "#84b9f3" };
const EDGE_STYLE = {
  asks: { stroke: "#818cf8", dash: "", width: 1.2, label: "topic → question" },
  answers: { stroke: "#a78bfa", dash: "", width: 1, label: "claim answers question" },
  extracted_from: { stroke: "#94a3b8", dash: "", width: 1, label: "claim extracted from source" },
  supports: { stroke: "#10b981", dash: "", width: 1.6, label: "source supports claim" },
  contradicts: { stroke: "#f43f5e", dash: "5 4", width: 1.8, label: "source contradicts claim" },
};
const RADIUS = { topic: 22, question: 13, claim: 7, source: 9 };

/** Deterministic force-directed layout (repulsion + springs + centering). */
function layout(nodes, edges, width, height) {
  const pos = {};
  const questions = nodes.filter((n) => n.type === "question");
  const qAngle = {};
  questions.forEach((q, i) => (qAngle[q.id] = (i / Math.max(questions.length, 1)) * Math.PI * 2));
  const claimQuestion = {};
  edges.forEach((e) => e.type === "answers" && (claimQuestion[e.source] = e.target));
  let seed = 7;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) - 0.5;
  nodes.forEach((n, i) => {
    let a;
    let r;
    if (n.type === "topic") [a, r] = [0, 0];
    else if (n.type === "question") [a, r] = [qAngle[n.id], 160];
    else if (n.type === "claim") [a, r] = [(qAngle[claimQuestion[n.id]] ?? i) + rand() * 1.2, 280 + rand() * 60];
    else [a, r] = [i * 2.4, 420 + rand() * 60];
    pos[n.id] = { x: width / 2 + Math.cos(a) * r, y: height / 2 + Math.sin(a) * r, vx: 0, vy: 0 };
  });
  const ids = nodes.map((n) => n.id);
  const ideal = { asks: 150, answers: 110, extracted_from: 120, supports: 150, contradicts: 150 };
  for (let iter = 0; iter < 260; iter++) {
    const alpha = 1 - iter / 260;
    for (let i = 0; i < ids.length; i++) {
      const a = pos[ids[i]];
      for (let j = i + 1; j < ids.length; j++) {
        const b = pos[ids[j]];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 0.01) {
          dx = rand();
          dy = rand();
          d2 = 0.01;
        }
        if (d2 > 250000) continue;
        const f = (1800 / d2) * alpha;
        a.vx += dx * f;
        a.vy += dy * f;
        b.vx -= dx * f;
        b.vy -= dy * f;
      }
    }
    for (const e of edges) {
      const a = pos[e.source];
      const b = pos[e.target];
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const f = ((d - (ideal[e.type] || 120)) / d) * 0.04 * alpha;
      a.vx += dx * f;
      a.vy += dy * f;
      b.vx -= dx * f;
      b.vy -= dy * f;
    }
    for (const id of ids) {
      const p = pos[id];
      if (id === "topic") {
        p.x = width / 2;
        p.y = height / 2;
        p.vx = p.vy = 0;
        continue;
      }
      p.vx += (width / 2 - p.x) * 0.002 * alpha;
      p.vy += (height / 2 - p.y) * 0.002 * alpha;
      p.x += Math.max(-30, Math.min(30, p.vx));
      p.y += Math.max(-30, Math.min(30, p.vy));
      p.vx *= 0.6;
      p.vy *= 0.6;
    }
  }
  return Object.fromEntries(Object.entries(pos).map(([k, v]) => [k, { x: v.x, y: v.y }]));
}

/** View transform that fits every positioned node inside the width x height canvas. */
function fitView(pos, width, height, pad = 60) {
  const pts = Object.values(pos);
  if (!pts.length) return { x: 0, y: 0, k: 1 };
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const k = Math.min(1.4, (width - pad * 2) / Math.max(maxX - minX, 1), (height - pad * 2) / Math.max(maxY - minY, 1));
  return { x: width / 2 - ((minX + maxX) / 2) * k, y: height / 2 - ((minY + maxY) / 2) * k, k };
}

function NodeShape({ node, r, fill, faded, selected }) {
  const common = { fill, opacity: faded ? 0.18 : 1, stroke: selected ? "#f8fafc" : "var(--color-surface)", strokeWidth: selected ? 3 : 2 };
  if (node.type === "question") return <rect x={-r} y={-r} width={r * 2} height={r * 2} transform="rotate(45)" rx={3} {...common} />;
  if (node.type === "source") return <rect x={-r} y={-r} width={r * 2} height={r * 2} rx={3} {...common} />;
  return <circle r={r} {...common} />;
}

function nodeFill(n) {
  if (n.type === "topic") return "url(#topicGrad)";
  if (n.type === "question") return "#6366f1";
  if (n.type === "claim") return CLAIM_COLOR[n.status] || CLAIM_COLOR.unverified;
  return SOURCE_COLOR[n.credibility] || SOURCE_COLOR.medium;
}

function Details({ node, onClose, neighbors }) {
  if (!node) {
    return (
      <div className="p-5 text-sm text-slate-500">
        <p className="font-semibold text-slate-800">Explore the graph</p>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Click a node to see its details and connections.</li>
          <li>Drag nodes to rearrange; drag the background to pan.</li>
          <li>Scroll or use the buttons to zoom.</li>
        </ul>
      </div>
    );
  }
  return (
    <div className="space-y-4 p-5 text-sm">
      <div className="flex items-start justify-between gap-2">
        <p className="eyebrow">{node.type}</p>
        <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100" aria-label="Close details"><X className="h-4 w-4" /></button>
      </div>
      <p className="font-semibold text-slate-900">{node.label}</p>
      {node.type === "claim" && (
        <>
          <VerificationBadge status={node.status} />
          {node.quote && (
            <blockquote className="flex gap-2 rounded-xl bg-slate-50 p-3 text-slate-600">
              <Quote className="mt-0.5 h-4 w-4 shrink-0 text-slate-300" /><span className="italic">{node.quote}</span>
            </blockquote>
          )}
          {node.explanation && <p className="text-slate-600">{node.explanation}</p>}
        </>
      )}
      {node.type === "source" && (
        <>
          <div className="flex flex-wrap gap-2">
            <CredibilityBadge label={node.credibility} />
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600">{node.source_type}</span>
          </div>
          <a {...linkProps(node.url)} className="inline-flex items-center gap-1 text-indigo-600 hover:underline">
            [{node.number}] {node.domain} <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </>
      )}
      <div>
        <p className="mb-1.5 text-xs font-bold tracking-wide text-slate-400 uppercase">Connections ({neighbors.length})</p>
        <ul className="max-h-60 space-y-1.5 overflow-y-auto scrollbar-thin">
          {neighbors.map(({ edge, other }) => (
            <li key={`${edge.source}-${edge.target}-${edge.type}`} className="text-xs text-slate-600">
              <span className="font-semibold" style={{ color: EDGE_STYLE[edge.type].stroke }}>{edge.type.replace("_", " ")}</span> · {other.label.slice(0, 90)}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function GraphPage() {
  const { project, active } = useProject();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [pos, setPos] = useState({});
  const [view, setView] = useState({ x: 0, y: 0, k: 0.75 });
  const [selected, setSelected] = useState(null);
  const [hover, setHover] = useState(null);
  const [types, setTypes] = useState({ question: true, claim: true, source: true });
  const [edgeTypes, setEdgeTypes] = useState({ asks: true, answers: true, extracted_from: true, supports: true, contradicts: true });
  const [search, setSearch] = useState("");
  const svgRef = useRef(null);
  const drag = useRef(null);
  const W = 1000;
  const H = 700;

  const load = useCallback(() => {
    researchService.graph(project.id).then(setData).catch((err) => setError(getErrorMessage(err)));
  }, [project.id]);
  useEffect(load, [load, project.claims.length, project.sources.length]);

  useEffect(() => {
    if (!data) return;
    const next = layout(data.nodes, data.edges, W, H);
    setPos(next);
    setView(fitView(next, W, H));
  }, [data]);

  const byId = useMemo(() => Object.fromEntries((data?.nodes || []).map((n) => [n.id, n])), [data]);
  const visibleNodes = useMemo(() => (data?.nodes || []).filter((n) => n.type === "topic" || types[n.type]), [data, types]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);
  const visibleEdges = useMemo(
    () => (data?.edges || []).filter((e) => edgeTypes[e.type] && visibleIds.has(e.source) && visibleIds.has(e.target)),
    [data, edgeTypes, visibleIds],
  );
  const focus = hover || selected;
  const neighborIds = useMemo(() => {
    if (!focus) return null;
    const s = new Set([focus]);
    visibleEdges.forEach((e) => {
      if (e.source === focus) s.add(e.target);
      if (e.target === focus) s.add(e.source);
    });
    return s;
  }, [focus, visibleEdges]);
  const needle = search.trim().toLowerCase();
  const matches = useMemo(
    () => (needle ? new Set(visibleNodes.filter((n) => n.label.toLowerCase().includes(needle)).map((n) => n.id)) : null),
    [needle, visibleNodes],
  );

  const toGraph = (evt) => {
    const rect = svgRef.current.getBoundingClientRect();
    const sx = ((evt.clientX - rect.left) / rect.width) * W;
    const sy = ((evt.clientY - rect.top) / rect.height) * H;
    return { x: (sx - view.x) / view.k, y: (sy - view.y) / view.k, sx, sy };
  };
  const onPointerDown = (evt, nodeId) => {
    evt.stopPropagation();
    svgRef.current.setPointerCapture(evt.pointerId);
    const p = toGraph(evt);
    drag.current = nodeId ? { nodeId, moved: false } : { pan: true, sx: p.sx, sy: p.sy, vx: view.x, vy: view.y };
  };
  const onPointerMove = (evt) => {
    const d = drag.current;
    if (!d) return;
    const p = toGraph(evt);
    if (d.nodeId) {
      d.moved = true;
      setPos((old) => ({ ...old, [d.nodeId]: { x: p.x, y: p.y } }));
    } else {
      setView((v) => ({ ...v, x: d.vx + (p.sx - d.sx), y: d.vy + (p.sy - d.sy) }));
    }
  };
  const onPointerUp = () => {
    const d = drag.current;
    if (d?.nodeId && !d.moved) setSelected((s) => (s === d.nodeId ? null : d.nodeId));
    drag.current = null;
  };
  const zoom = (factor, cx = W / 2, cy = H / 2) =>
    setView((v) => {
      const k = Math.max(0.2, Math.min(3, v.k * factor));
      return { k, x: cx - ((cx - v.x) * k) / v.k, y: cy - ((cy - v.y) * k) / v.k };
    });

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return undefined;
    const onWheel = (evt) => {
      evt.preventDefault();
      const rect = el.getBoundingClientRect();
      zoom(evt.deltaY < 0 ? 1.12 : 1 / 1.12, ((evt.clientX - rect.left) / rect.width) * W, ((evt.clientY - rect.top) / rect.height) * H);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [data]);

  if (error) return <ErrorAlert message={error} onRetry={load} />;
  if (!data) return <Spinner label="Building knowledge graph…" />;
  if (data.stats.claims === 0) {
    return (
      <EmptyState icon={Network} title="The graph is empty so far">
        {active ? "Nodes appear as claims are extracted and verified." : "This research produced no claims to connect."}
      </EmptyState>
    );
  }

  const selectedNode = selected ? byId[selected] : null;
  const neighbors = selectedNode
    ? visibleEdges
        .filter((e) => e.source === selected || e.target === selected)
        .map((edge) => ({ edge, other: byId[edge.source === selected ? edge.target : edge.source] }))
    : [];

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <p className="text-sm text-slate-500">
          {data.stats.questions} questions · {data.stats.claims} claims · {data.stats.sources} sources ·{" "}
          {data.stats.edges.supports || 0} support and {data.stats.edges.contradicts || 0} contradiction links
          {data.stats.truncated && " (first 150 claims shown)"}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input w-56 py-2 pl-9" placeholder="Highlight nodes…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search nodes" />
          </div>
          {["question", "claim", "source"].map((t) => (
            <label key={t} className="flex cursor-pointer items-center gap-1.5 rounded-lg bg-surface px-2.5 py-1.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">
              <input type="checkbox" checked={types[t]} onChange={(e) => setTypes((s) => ({ ...s, [t]: e.target.checked }))} className="accent-indigo-600" />
              {t}s
            </label>
          ))}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <div className="card relative overflow-hidden">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${W} ${H}`}
            className="h-[520px] w-full cursor-grab touch-none select-none active:cursor-grabbing lg:h-[640px]"
            onPointerDown={(e) => onPointerDown(e, null)}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerLeave={onPointerUp}
            role="img"
            aria-label="Knowledge graph of questions, claims and sources"
          >
            <defs>
              <linearGradient id="topicGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#6366f1" />
                <stop offset="100%" stopColor="#d946ef" />
              </linearGradient>
            </defs>
            <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
              {visibleEdges.map((e) => {
                const a = pos[e.source];
                const b = pos[e.target];
                if (!a || !b) return null;
                const st = EDGE_STYLE[e.type];
                const faded = neighborIds && !(neighborIds.has(e.source) && neighborIds.has(e.target));
                return (
                  <line
                    key={`${e.source}-${e.target}-${e.type}`}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={st.stroke}
                    strokeWidth={st.width / Math.sqrt(view.k)}
                    strokeDasharray={st.dash}
                    opacity={faded ? 0.06 : 0.55}
                  />
                );
              })}
              {visibleNodes.map((n) => {
                const p = pos[n.id];
                if (!p) return null;
                const r = RADIUS[n.type];
                const faded = (neighborIds && !neighborIds.has(n.id)) || (matches && !matches.has(n.id));
                const showLabel = n.type === "topic" || n.type === "question" || n.id === focus || (matches && matches.has(n.id));
                return (
                  <g
                    key={n.id}
                    transform={`translate(${p.x},${p.y})`}
                    onPointerDown={(e) => onPointerDown(e, n.id)}
                    onPointerEnter={() => setHover(n.id)}
                    onPointerLeave={() => setHover(null)}
                    className="cursor-pointer"
                  >
                    <circle r={r + 6} fill="transparent" />
                    <NodeShape node={n} r={r} fill={nodeFill(n)} faded={faded} selected={selected === n.id} />
                    {showLabel && !faded && (
                      <text y={r + 14} textAnchor="middle" className="pointer-events-none fill-slate-700 text-[11px] font-medium" style={{ paintOrder: "stroke", stroke: "var(--color-surface)", strokeWidth: 3 }}>
                        {n.label.length > 48 ? `${n.label.slice(0, 46)}…` : n.label}
                      </text>
                    )}
                    <title>{n.label}</title>
                  </g>
                );
              })}
            </g>
          </svg>
          <div className="absolute right-3 bottom-3 flex flex-col gap-1">
            <button className="btn-secondary p-2" onClick={() => zoom(1.25)} aria-label="Zoom in"><Plus className="h-4 w-4" /></button>
            <button className="btn-secondary p-2" onClick={() => zoom(0.8)} aria-label="Zoom out"><Minus className="h-4 w-4" /></button>
            <button className="btn-secondary p-2" onClick={() => setView(fitView(pos, W, H))} aria-label="Fit graph to view"><Maximize2 className="h-4 w-4" /></button>
          </div>
        </div>

        <aside className="space-y-4">
          <div className="card">
            <Details node={selectedNode} onClose={() => setSelected(null)} neighbors={neighbors} />
          </div>
          <div className="card space-y-3 p-5 text-xs">
            <p className="font-bold tracking-wide text-slate-400 uppercase">Legend</p>
            <div className="space-y-1.5 text-slate-600">
              <p className="flex items-center gap-2"><span className="h-3 w-3 rotate-45 rounded-sm bg-indigo-500" /> Research question</p>
              {Object.entries(CLAIM_COLOR).map(([k, c]) => (
                <p key={k} className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: c }} /> Claim · {VERIFICATION[k].label.toLowerCase()}</p>
              ))}
              {Object.entries(SOURCE_COLOR).map(([k, c]) => (
                <p key={k} className="flex items-center gap-2"><span className="h-3 w-3 rounded-sm" style={{ background: c }} /> Source · {k} credibility</p>
              ))}
            </div>
            <div className="space-y-1.5 border-t border-slate-100 pt-3">
              {Object.entries(EDGE_STYLE).map(([k, st]) => (
                <label key={k} className="flex cursor-pointer items-center gap-2 text-slate-600">
                  <input type="checkbox" checked={edgeTypes[k]} onChange={(e) => setEdgeTypes((s) => ({ ...s, [k]: e.target.checked }))} className="accent-indigo-600" />
                  <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke={st.stroke} strokeWidth="2" strokeDasharray={st.dash} /></svg>
                  {st.label}
                </label>
              ))}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
