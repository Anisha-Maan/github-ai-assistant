"use client";

import { useState } from "react";
import { AnswerEvaluation, EvaluationRun, getEvaluations } from "../services/api";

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
    }
    catch (err) { setError(err instanceof Error ? err.message : "Could not load evaluations."); }
    finally { setLoading(false); }
  }
  return <section className="dashboard-section">
    <h2 className="section-title">Retrieval evaluations</h2>
    <div className="glass-card p-5 space-y-3">
      <p className="text-secondary">Recorded benchmark runs across the configured application data directory.</p>
      <button className="btn-secondary" onClick={load} disabled={loading}>{loading ? "Loading…" : "Load benchmark results"}</button>
      {error && <p className="form-error">{error}</p>}
      {runs?.length === 0 && <p>No runs recorded yet. Use the benchmark command in the README.</p>}
      {runs?.map((run, index) => <div key={`${run.timestamp}-${index}`} className="border rounded p-3">
        <p>{run.mode} · {run.embedding_model} · {new Date(run.timestamp).toLocaleString()}</p>
        <p className="text-secondary">{run.questions} questions · {run.corpus_files} files · K={run.k} · rerank {run.rerank_enabled ? "on" : "off"}</p>
        <p>Precision {(run.precision_at_k * 100).toFixed(1)}% · Recall {(run.recall_at_k * 100).toFixed(1)}% · MRR {run.mrr_at_k.toFixed(3)} · {run.mean_latency_seconds.toFixed(2)}s</p>
      </div>)}
      {answers.map((run, index) => <div key={`answer-${run.timestamp}-${index}`} className="border rounded p-3">
        <p>{run.provider} · {run.model} · {run.answers} answers</p>
        <p> Citation accuracy {run.citation_accuracy === null ? "unavailable" : `${(run.citation_accuracy * 100).toFixed(1)}%`} · latency {run.mean_latency_seconds?.toFixed(2) ?? "unavailable"}s</p>
        <p className="text-secondary">Faithfulness {run.faithfulness === null ? "awaiting annotations" : run.faithfulness.toFixed(3)} · mean tokens {run.mean_input_tokens ?? "unknown"} in / {run.mean_output_tokens ?? "unknown"} out</p>
      </div>)}
    </div>
  </section>;
}
