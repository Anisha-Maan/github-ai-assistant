"use client";

import { useEffect, useState } from "react";
import { cancelIndexJob, getIndexJob, IndexJob, RepositoryAnalysis } from "../services/api";

export default function IndexProgress({ jobId, onComplete }: {
  jobId: string; onComplete: (result: Partial<RepositoryAnalysis>) => void;
}) {
  const [job, setJob] = useState<IndexJob>({ state: "pending" });
  const [error, setError] = useState("");
  const [cancelling, setCancelling] = useState(false);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await getIndexJob(jobId);
        if (!active) return;
        setJob(next);
        setError("");
        if (next.state === "complete") {
          if (next.result?.indexing) onComplete(next.result);
          return;
        }
        if (next.state === "error") return;
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Progress unavailable.");
      }
      if (active) timer = setTimeout(poll, 2000);
    }
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [jobId, onComplete]);

  async function cancel() {
    try { await cancelIndexJob(jobId); setCancelling(true); }
    catch (err) { setError(err instanceof Error ? err.message : "Cancellation failed."); }
  }
  return <div className="mt-3 space-y-2">
    <p>Indexing job · {cancelling ? "cancellation requested" : job.state}
      {job.progress && ` · ${job.progress.done}/${job.progress.total} files`}</p>
    {job.state !== "complete" && job.state !== "error" && <button className="btn-secondary" disabled={cancelling} onClick={cancel}>Cancel indexing</button>}
    {job.result?.status === "cancelled" && <p>Indexing cancelled.</p>}
    {error && <p className="form-error">{error}</p>}
  </div>;
}
