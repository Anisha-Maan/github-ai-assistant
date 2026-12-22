"use client";

import { useEffect, useState } from "react";
import { cancelIndexJob, getIndexJob, IndexJob, RepositoryAnalysis } from "../services/api";

const TERMINAL_STATES = new Set(["complete", "error", "cancelled", "busy"]);
const PHASE_LABELS: Record<string, string> = {
  fetching: "Fetching source files",
  analyzing: "Building code graph",
  embedding: "Generating embeddings",
  saving: "Saving index snapshot",
  insights: "Generating architecture summary",
};

export default function IndexProgress({
  jobId,
  onComplete,
  onRetry,
}: {
  jobId: string;
  onComplete: (result: Partial<RepositoryAnalysis>) => void;
  onRetry?: () => void;
}) {
  const [job, setJob] = useState<IndexJob>({ state: "pending" });
  const [error, setError] = useState("");
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    let active = true;
    let consecutiveErrors = 0;
    let timer: ReturnType<typeof setTimeout>;

    async function poll() {
      try {
        const next = await getIndexJob(jobId);
        if (!active) return;
        consecutiveErrors = 0;
        setJob(next);
        setError("");
        if (TERMINAL_STATES.has(next.state)) {
          if (next.state === "complete" && next.result) {
            onComplete(next.result);
          } else if (next.state === "cancelled" || next.state === "busy" || next.state === "error") {
            setCancelling(false);
            if (next.result?.indexing) onComplete(next.result);
          }
          return;
        }
      } catch (err) {
        consecutiveErrors += 1;
        if (active) {
          setError(err instanceof Error ? err.message : "Progress unavailable.");
        }
        if (consecutiveErrors >= 5) return;
      }
      if (active) {
        const delay = consecutiveErrors > 0 ? Math.min(10000, 2000 * consecutiveErrors) : 2000;
        timer = setTimeout(poll, delay);
      }
    }

    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [jobId, onComplete]);

  async function cancel() {
    if (cancelling) return;
    setCancelling(true);
    try {
      await cancelIndexJob(jobId);
    } catch (err) {
      setCancelling(false);
      setError(err instanceof Error ? err.message : "Cancellation failed.");
    }
  }

  const isTerminal = TERMINAL_STATES.has(job.state);
  const progress = job.progress;
  const pct = progress && progress.total > 0 ? Math.min(100, Math.round((progress.done / progress.total) * 100)) : null;
  const pillClass =
    job.state === "complete"
      ? "status-pill ok"
      : job.state === "error"
      ? "status-pill danger"
      : job.state === "cancelled" || job.state === "busy"
      ? "status-pill warn"
      : "status-pill info";
  const displayState = cancelling && !isTerminal ? "cancelling" : job.state;

  return (
    <div className="mt-3 space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className={pillClass}>{displayState}</span>
        {progress?.phase && !isTerminal && (
          <span className="text-secondary">{PHASE_LABELS[progress.phase] || progress.phase}</span>
        )}
        {progress && progress.total > 0 && (
          <span className="text-secondary">
            {progress.done}/{progress.total} files{pct !== null ? ` (${pct}%)` : ""}
          </span>
        )}
        {typeof progress?.failed_files === "number" && progress.failed_files > 0 && (
          <span className="text-xs text-red-300">{progress.failed_files} failed</span>
        )}
        {typeof progress?.skipped_files === "number" && progress.skipped_files > 0 && (
          <span className="text-xs text-secondary">{progress.skipped_files} skipped</span>
        )}
      </div>

      {!isTerminal && pct !== null && (
        <div className="progress-track" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="progress-fill" style={{ width: `${pct}%` }} />
        </div>
      )}

      {progress?.current_file && !isTerminal && (
        <p className="text-xs text-secondary truncate">Processing: {progress.current_file}</p>
      )}

      <div className="flex flex-wrap gap-2">
        {!isTerminal && (
          <button className="btn-secondary" disabled={cancelling} onClick={cancel}>
            {cancelling ? "Cancellation requested..." : "Cancel indexing"}
          </button>
        )}
        {(job.state === "error" || job.state === "cancelled") && onRetry && (
          <button className="btn-secondary" onClick={onRetry}>
            Retry indexing
          </button>
        )}
      </div>

      {(job.error || job.result?.error) && job.state !== "complete" && (
        <p className="form-error">{job.error || job.result?.error}</p>
      )}
      {error && <p className="form-error">{error}</p>}
    </div>
  );
}
