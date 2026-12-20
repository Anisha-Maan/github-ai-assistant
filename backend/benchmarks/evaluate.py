"""Evaluate retrieval against the checked-in repository questions."""
import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))


def metrics(expected: set[str], results: list[dict], k: int) -> dict[str, float]:
    """Measure file retrieval. Duplicate chunks do not earn extra credit."""
    if k < 1:
        raise ValueError("k must be positive")
    paths = [item["path"] for item in results[:k]]
    hits = len(expected.intersection(paths))
    return {
        "precision_at_k": hits / k,
        "recall_at_k": hits / len(expected) if expected else 0.0,
        "mrr_at_k": next((1 / rank for rank, path in enumerate(paths, 1) if path in expected), 0.0),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--mode", choices=["vector", "hybrid"], default="hybrid")
    parser.add_argument("--embedding-model", default=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
    parser.add_argument("--output", type=Path, help="Append the result to a JSONL file")
    parser.add_argument("--llm-provider", choices=["gemini", "openai"], help="Provider for generated answers")
    parser.add_argument("--answers-output", type=Path, help="Generate answers and append annotation records to JSONL")
    parser.add_argument("--resume", action="store_true", help="Skip questions already present in the answer output")
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be positive")
    if args.llm_provider:
        os.environ["LLM_PROVIDER"] = args.llm_provider
    os.environ["EMBEDDING_MODEL"] = args.embedding_model
    os.environ["CHROMA_HOST"] = ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.environ["CHROMA_PERSIST_DIRECTORY"] = directory
        from app.core.config import RERANK_ENABLED
        from app.services.code_chunker import chunk_source, is_indexable
        from app.services.hybrid_retrieval import hybrid_retrieve
        from app.services.vector_store import retrieve, sync_repository
        if args.answers_output:
            from app.core.config import GEMINI_API_KEY, OPENAI_API_KEY, LLM_PROVIDER
            if not (OPENAI_API_KEY if LLM_PROVIDER == "openai" else GEMINI_API_KEY):
                parser.error("The selected LLM provider has no configured API key")

        chunks = []
        bases = (BACKEND / "app", ROOT / "frontend/components", ROOT / "frontend/services")
        for base in bases:
            for file in sorted(base.rglob("*")):
                path = file.relative_to(ROOT).as_posix()
                if file.is_file() and is_indexable(path):
                    chunks.extend(chunk_source(path, file.read_text(encoding="utf-8")))
        available = {chunk["path"] for chunk in chunks}
        questions = json.loads(Path(__file__).with_name("questions.json").read_text(encoding="utf-8"))
        questions = [q for q in questions if set(q["expected"]).issubset(available)]
        if not questions:
            parser.error("No benchmark questions match the available source files")
        sync_repository("benchmark/local", chunks)
        scores, latencies = [], []
        answered = set()
        if args.resume and args.answers_output and args.answers_output.exists():
            answered = {json.loads(line)["question"] for line in args.answers_output.read_text(encoding="utf-8").splitlines() if line.strip()}
        search = retrieve if args.mode == "vector" else hybrid_retrieve
        for question in questions:
            start = time.perf_counter()
            results = search("benchmark/local", question["question"], args.top_k)
            latencies.append(time.perf_counter() - start)
            scores.append(metrics(set(question["expected"]), results, args.top_k))
            if args.answers_output and question["question"] not in answered:
                from app.services.chat_rag import generate_chat_response
                from app.services.citation_verification import CITATION
                from app.services.llm import usage_records
                from app.services.evaluation_store import record_evaluation
                usage = []
                token = usage_records.set(usage)
                answer_start = time.perf_counter()
                try:
                    answer, evidence, _ = asyncio.run(generate_chat_response("benchmark/local", question["question"], []))
                finally:
                    usage_records.reset(token)
                elapsed = time.perf_counter() - answer_start
                def total(key):
                    values = [entry[key] for entry in usage if entry.get(key) is not None]
                    return sum(values) if values else None
                record_evaluation({
                    **question, "answer": answer, "provider": LLM_PROVIDER,
                    "embedding_model": args.embedding_model, "latency_seconds": elapsed,
                    "evidence": [{key: item[key] for key in ("path", "start_line", "end_line")} for item in evidence],
                    "citations": [{"path": m.group(1), "line": int(m.group(2))} for m in CITATION.finditer(answer)],
                    "input_tokens": total("input_tokens"), "output_tokens": total("output_tokens"),
                    "estimated_cost": total("estimated_cost"),
                }, args.answers_output)
        result = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mode": args.mode, "embedding_model": args.embedding_model,
            "rerank_enabled": RERANK_ENABLED and args.mode == "hybrid",
            "questions": len(scores), "k": args.top_k,
            "corpus_files": len(available),
            **{key: sum(score[key] for score in scores) / len(scores) for key in scores[0]},
            "mean_latency_seconds": sum(latencies) / len(latencies),
        }
        if args.output:
            from app.services.evaluation_store import record_evaluation
            record_evaluation(result, args.output)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
