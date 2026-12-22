"use client";

import { useEffect, useState } from "react";
import { AnswerEvaluation, EvaluationRun, getEvaluations } from "../services/api";

function formatDelta(current?: number | null, previous?: number | null, percent = false): string | null {
  if (typeof current !== "number" || typeof previous !== "number") return null;
  const diff = current - previous;
  const sign = diff > 0 ? "+" : "";
  return percent ? `${sign}${(diff * 100).toFixed(1)}%` : `${sign}${diff.toFixed(3)}`;
}

export default function EvaluationDashboard() {
  const [runs, setRuns] = useState<EvaluationRun[] | null>(null);
  const [answers, setAnswers] = useState<AnswerEvaluation[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const result = await getEvaluations();
      setRuns(result.runs);
      setAnswers(result.answers);
    } catch (err) {
      setRuns(null);
      setAnswers([]);
      setError(err instanceof Error ? err.message : "Could not load evaluations.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getEvaluations()
      .then((result) => {
        if (!active) return;
        setRuns(result.runs);
        setAnswers(result.answers);
        setError("");
      })
      .catch((err) => {
        if (!active) return;
        setRuns(null);
        setAnswers([]);
        setError(err instanceof Error ? err.message : "Could not load evaluations.");
      });
    return () => {
      active = false;
    };
  }, []);

  const latest = runs && runs.length > 0 ? runs[0] : null;
  const baseline = runs && runs.length > 1 ? runs[1] : null;

  return (
    <section className="dashboard-section" id="evaluations">
      <h2 className="section-title">Retrieval evaluations</h2>
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-secondary text-sm">Recorded benchmark runs across the configured application data directory.</p>
          <button className="btn-secondary" onClick={load} disabled={loading}>
            {loading ? "Loading…" : "Refresh results"}
          </button>
        </div>

        {error && <p className="form-error">{error}</p>}

        {runs && runs.length === 0 && answers.length === 0 && (
          <p className="text-sm text-secondary">No benchmark runs recorded yet. Use the benchmark command in the README.</p>
        )}

        {latest && baseline && (
          <div className="glass-card p-3 text-sm space-y-1">
            <p className="font-semibold">Latest vs previous run</p>
            <p className="text-secondary">
              {latest.mode} ({latest.embedding_model}) vs {baseline.mode} ({baseline.embedding_model})
            </p>
            <p>
              Precision Δ {formatDelta(latest.precision_at_k, baseline.precision_at_k, true) ?? "n/a"} ·
              Recall Δ {formatDelta(latest.recall_at_k, baseline.recall_at_k, true) ?? "n/a"} ·
              MRR Δ {formatDelta(latest.mrr_at_k, baseline.mrr_at_k) ?? "n/a"}
              {formatDelta(latest.ndcg_at_k, baseline.ndcg_at_k)
                ? ` · NDCG Δ ${formatDelta(latest.ndcg_at_k, baseline.ndcg_at_k)}`
                : ""}
            </p>
          </div>
        )}

        {runs && runs.length > 0 && (
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Retrieval runs ({runs.length})</h3>
            {runs.map((run) => (
              <div
                key={`${run.timestamp}-${run.mode}-${run.embedding_model}-${run.k}`}
                className="border rounded p-3 text-sm space-y-1"
                style={{ borderColor: "var(--border-color)" }}
              >
                <p className="font-medium">
                  {run.mode} · {run.embedding_model} · {new Date(run.timestamp).toLocaleString()}
                </p>
                <p className="text-secondary text-xs">
                  {run.questions} questions · {run.corpus_files} files
                  {run.corpus_chunks ? ` (${run.corpus_chunks} chunks)` : ""} · K={run.k} · rerank {run.rerank_enabled ? "on" : "off"}
                </p>
                <p>
                  Precision {(run.precision_at_k * 100).toFixed(1)}% · Recall {(run.recall_at_k * 100).toFixed(1)}% · MRR {run.mrr_at_k.toFixed(3)}
                  {typeof run.ndcg_at_k === "number" ? ` · NDCG ${run.ndcg_at_k.toFixed(3)}` : ""}
                  {typeof run.hit_rate_at_k === "number" ? ` · HitRate ${(run.hit_rate_at_k * 100).toFixed(1)}%` : ""}
                  {" · "}{run.mean_latency_seconds.toFixed(2)}s
                </p>
              </div>
            ))}
          </div>
        )}

        {answers.length > 0 && (
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Answer evaluations ({answers.length})</h3>
            {answers.map((run) => (
              <div
                key={`answer-${run.timestamp}-${run.provider}-${run.model}`}
                className="border rounded p-3 text-sm space-y-1"
                style={{ borderColor: "var(--border-color)" }}
              >
                <p className="font-medium">
                  {run.provider} · {run.model} · {run.answers} answers · {new Date(run.timestamp).toLocaleString()}
                </p>
                <p>
                  Citation accuracy {run.citation_accuracy === null ? "unavailable" : `${(run.citation_accuracy * 100).toFixed(1)}%`}
                  {" · "}latency {run.mean_latency_seconds?.toFixed(2) ?? "unavailable"}s
                  {run.mean_estimated_cost !== null ? ` · est. cost $${run.mean_estimated_cost.toFixed(4)}` : ""}
                </p>
                <p className="text-secondary text-xs">
                  Faithfulness {run.faithfulness === null ? "awaiting annotations" : run.faithfulness.toFixed(3)}
                  {" · "}Hallucination rate {run.hallucination_rate === null ? "awaiting annotations" : `${(run.hallucination_rate * 100).toFixed(1)}%`}
                  {" · "}Relevance {run.answer_relevance === null ? "awaiting annotations" : run.answer_relevance.toFixed(3)}
                  {" · "}tokens {run.mean_input_tokens ?? "unknown"} in / {run.mean_output_tokens ?? "unknown"} out
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
