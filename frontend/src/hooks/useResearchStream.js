import { useEffect, useRef, useState } from "react";
import { API_BASE, researchService } from "../services/researchService";

const MAX_SSE_FAILURES = 4;
const POLL_MS = 3000;

/**
 * Live research updates.
 *
 * Primary channel: Server-Sent Events (/events). The browser's EventSource cannot
 * send headers, so a short-lived, project-scoped stream token is fetched first.
 * If the stream keeps failing (old proxy, network), it falls back to polling the
 * lightweight /progress and /logs endpoints. Either way only REAL server state is
 * shown: nothing here simulates progress.
 *
 * Returns { progress, logs, mode } where mode is "sse" | "polling" | "idle".
 */
export function useResearchStream(id, enabled, initialLogs = [], onChange) {
  const [progress, setProgress] = useState(null);
  const [logs, setLogs] = useState(initialLogs);
  const [mode, setMode] = useState("idle");
  const lastLogId = useRef(0);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    setLogs(initialLogs);
    lastLogId.current = initialLogs.length ? initialLogs[initialLogs.length - 1].id : 0;
    // initialLogs is only a seed when the project (re)loads
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, initialLogs.length && initialLogs[initialLogs.length - 1].id]);

  useEffect(() => {
    if (!enabled) {
      setMode("idle");
      return undefined;
    }
    let source = null;
    let timer = null;
    let stopped = false;
    let failures = 0;
    let lastStage = null;

    const addLogs = (items) => {
      if (!items.length) return;
      lastLogId.current = items[items.length - 1].id;
      setLogs((prev) => {
        const seen = new Set(prev.map((l) => l.id));
        return [...prev, ...items.filter((l) => !seen.has(l.id))];
      });
    };
    const handleProgress = (p) => {
      setProgress(p);
      const key = `${p.status}|${p.current_stage}|${p.counts.sources}|${p.counts.claims}|${p.counts.verified}`;
      if (key !== lastStage) {
        lastStage = key;
        onChangeRef.current?.(p);
      }
    };

    const poll = async () => {
      if (stopped) return;
      try {
        const [p, newLogs] = await Promise.all([researchService.progress(id), researchService.logs(id, lastLogId.current)]);
        addLogs(newLogs);
        handleProgress(p);
        if (["completed", "failed", "cancelled", "awaiting_approval"].includes(p.status)) return;
      } catch {
        /* transient error: try again on the next tick */
      }
      timer = setTimeout(poll, POLL_MS);
    };

    const connect = async () => {
      if (stopped) return;
      if (typeof EventSource === "undefined" || failures >= MAX_SSE_FAILURES) {
        setMode("polling");
        poll();
        return;
      }
      try {
        const { token } = await researchService.streamToken(id);
        if (stopped) return;
        const url = `${API_BASE}/api/research/${id}/events?token=${encodeURIComponent(token)}&after=${lastLogId.current}`;
        source = new EventSource(url);
        source.onopen = () => {
          failures = 0;
          setMode("sse");
        };
        source.addEventListener("logs", (e) => addLogs(JSON.parse(e.data)));
        source.addEventListener("progress", (e) => handleProgress(JSON.parse(e.data)));
        source.addEventListener("done", () => {
          source.close();
          setMode("idle");
        });
        source.addEventListener("reconnect", () => {
          source.close();
          connect();
        });
        source.onerror = () => {
          source.close();
          failures += 1;
          timer = setTimeout(connect, Math.min(1000 * 2 ** failures, 8000));
        };
      } catch {
        failures += 1;
        timer = setTimeout(connect, 2000);
      }
    };

    connect();
    return () => {
      stopped = true;
      source?.close();
      clearTimeout(timer);
    };
  }, [id, enabled]);

  return { progress, logs, mode };
}
