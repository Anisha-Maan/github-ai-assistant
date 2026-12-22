# GitHub Repository Intelligence System

Next.js and FastAPI application for source analysis, hybrid retrieval, cited chat, and reviewable developer artifacts. See the [architecture guide](docs/architecture.md) for Mermaid diagrams and module responsibilities.

## Architecture

```text
Browser → Next.js → FastAPI → GitHub REST API
                       ├─ Redis / Celery worker → source snapshots and code graph
                       │                         → embeddings → Chroma
                       ├─ hybrid retrieval ← Chroma
                       │    semantic + BM25 → rank fusion → graph neighbors → cross encoder
                       └─ LLM adapter → Gemini or OpenAI
```

The worker fetches a commit-pinned tree and reuses source snapshots when Git blob hashes match. Python uses AST parsing. JavaScript, TypeScript, TSX and Java use Tree-sitter symbol chunks. Other files use bounded line chunks. The graph records observed imports, approximate symbol calls, local assignment inputs, branch counts, route decorators, possible database interactions, and literal frontend requests matching Python routes. It is a partial static graph and cannot resolve dynamic behavior. Coverage is displayed when a supported committed report is found.

Chat and search use repository scoped query variants, semantic and BM25 rankings, reciprocal rank fusion, related modules, and an optional cross encoder. If the cross encoder cannot load, the service logs the failure and uses the fused ranking. Context windows preserve line ranges for citation checks. A bounded workflow gathers evidence and can retry an empty search. Reanalyzing refreshes changed embeddings and removes deleted entries when the snapshot is complete. The dashboard can compare saved graphs, explore symbol impact, compare the indexed commit with the current default branch and request a review of a pull request diff.

Developer workflows generate source explanations, quality review suggestions, tests, documentation, and refactor proposals. Review findings with unmatched source excerpts are discarded. Proposed changes are displayed as diffs and can be approved for download. The application does not push changes or execute generated tests.

## Docker

Copy `backend/.env.example` to `backend/.env`, then set a GitHub token and a Gemini or OpenAI key. Run `docker compose up --build` from the project root. Open [localhost:3000](http://localhost:3000) or [the API docs](http://localhost:8000/docs).

Compose starts the frontend, API, Celery worker, Redis, and Chroma. Named volumes retain Chroma data, source snapshots, queue state, and model caches. The first run downloads embedding and reranking models. Indexing progress and cancellation appear in the dashboard. Cancellation is cooperative between files.

## Local development

The default local mode uses embedded Chroma and synchronous indexing. From `backend/` on Python 3.11 or later

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

From `frontend/` using Node 20 or later

```powershell
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
npm run dev
```

For local background jobs, start Redis and Chroma, set `BACKGROUND_INDEXING=true`, `REDIS_URL`, `CHROMA_HOST`, and `CHROMA_PORT`, then start `celery -A app.worker:celery_app worker --loglevel=info`. Run the worker and API with the same snapshot directory and model settings.

## Free-tier deployment (Render + Vercel)

- **Backend (Render Free):** Deploy using the included [render.yaml](render.yaml) (Python runtime, `backend/requirements-render.txt`, `BACKGROUND_INDEXING=false`, `RERANK_ENABLED=false`, `MAX_INDEX_FILES=100`, `CORS_ORIGIN_REGEX=https://.*\.vercel\.app`). Set `GITHUB_TOKEN` and `GEMINI_API_KEY` (or `OPENAI_API_KEY`) in Render's environment settings. Free instances sleep after inactivity and use ephemeral disk, so indexed repositories reset on restart/redeploy.
- **Frontend (Vercel Free):** Import the repo with Root Directory `frontend` and set `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com`. For a custom domain, add it to `CORS_ORIGINS` on Render.

## Configuration

| Variable | Default or purpose |
| --- | --- |
| `GITHUB_TOKEN` | GitHub API token, optional |
| `LLM_PROVIDER` | `gemini` or `openai` |
| `GEMINI_API_KEY`, `OPENAI_API_KEY` | Provider credentials |
| `GEMINI_MODEL`, `OPENAI_MODEL` | Provider model names |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` |
| `RERANK_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| `RERANK_ENABLED` | `true` |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATES` | `6`, `30` |
| `CHROMA_PERSIST_DIRECTORY` | `./data/chroma`, also stores source snapshots |
| `CHROMA_HOST`, `CHROMA_PORT` | Remote Chroma host and port, port defaults to `8000` |
| `BACKGROUND_INDEXING`, `REDIS_URL` | `false`, `redis://localhost:6379/0` |
| `CORS_ORIGINS`, `CORS_ORIGIN_REGEX` | Comma-separated allowed origins (defaults to localhost) and optional regex |
| `MAX_FILES`, `MAX_INDEX_FILES` | `1000` tree entries, `300` source files |
| `MAX_FILE_SIZE`, `MAX_CHUNK_CHARS` | `100000` bytes, `5000` characters |
| `INDEX_CONCURRENCY` | `6` concurrent GitHub source fetches during indexing |
| `INPUT_COST_PER_MILLION`, `OUTPUT_COST_PER_MILLION` | Optional provider prices for estimated usage cost logs |

Custom Sentence Transformers embedding models can be selected with `EMBEDDING_MODEL`. Model changes use a separate Chroma collection. Reanalyze to populate it.

## API

- `POST /repository/analyze` starts analysis and indexing.
- `POST /repository/search` accepts `repository_url`, `query`, optional `top_k`, `file_path`, `language`, and `chunk_type`.
- `POST /repository/chat` accepts a query and conversation history.
- `POST /repository/artifacts` accepts a workflow kind, source path, and instructions. Use `__repository__` as the path for repository documentation.
- `GET /repository/changes?repository_url=...` compares the indexed revision with the current branch.
- `GET /repository/impact` accepts `repository_url`, `file_path` and `symbol` and follows observed reverse calls.
- `GET /repository/architecture-changes` accepts `repository_url`, `base` and `head` commit hashes. Both revisions must have saved complete graphs.
- `GET /repository/evaluations` returns recorded retrieval benchmark runs.
- `GET /repository/evaluations/compare?baseline_index=1&candidate_index=0` returns metric deltas between two recorded benchmark runs.
- `POST /repository/pull-requests/{number}/review?repository_url=...` reviews available textual patches with surrounding indexed context and dependent modules.
- `GET /repository/jobs/{id}` and `POST /repository/jobs/{id}/cancel` manage background indexing.

## Verification

From `backend/`, run `python -m unittest discover -s tests -v`. Set `RUN_RAG_INTEGRATION=1` to include the real Chroma integration test. Run `npm run lint`, `npx tsc --noEmit`, and `npm run build` from `frontend/`.

From `backend/`, record retrieval runs with

```powershell
python benchmarks/evaluate.py --mode vector --top-k 5 --output benchmarks/results.jsonl
python benchmarks/evaluate.py --mode hybrid --top-k 5 --output benchmarks/results.jsonl
python benchmarks/evaluate.py --mode hybrid --embedding-model sentence-transformers/all-MiniLM-L12-v2 --output benchmarks/results.jsonl
```

The dashboard reads the bundled results and `evaluations.jsonl` in the application data directory. To record directly in the latter, pass its path to `--output`. Set `RERANK_ENABLED=false` to disable reranking. Use `--corpus-dir <path>` to evaluate against a different corpus size or directory. The evaluator records Precision@K, Recall@K, MRR@K, NDCG@K, HitRate@K, symbol recall (when `expected_symbols` is present), and mean latency. Precision counts distinct relevant files in the first K chunks divided by K, so repeated chunks do not add credit.

The bundled local runs use 48 files and eight questions. MiniLM L6 vector retrieval achieved Precision@5 0.200, Recall@5 0.9375 and MRR@5 0.8542 with mean latency 0.76 seconds. Hybrid with reranking achieved 0.225, 1.0 and 0.9375 respectively with mean latency 11.17 seconds. Latency includes model startup where applicable. These results are too small to establish general performance.

Hybrid without reranking achieved Recall@5 1.0 and MRR@5 0.9167 with L6, and 1.0 and 0.9375 with L12. These runs occurred at different times and latency is sensitive to model startup and machine load.

Use `--llm-provider gemini --answers-output benchmarks/answers-gemini.jsonl` to generate answers with the configured provider. This sends retrieved source excerpts to that provider and may incur charges. Repeat with `openai` when configured. `benchmarks/evaluate_answers.py <records.jsonl>` scores records with human relevance and supported-claim annotations, cited paths and lines, retrieved evidence ranges, and optional usage and latency fields. Missing annotations are reported as null. Human judgment is needed for claim support and relevance. Provider usage is logged when returned by the provider.

Add `--resume` to continue an interrupted answer run. Use `--output benchmarks/answer-results.jsonl --provider gemini --model gemini-3.5-flash-lite` with the answer evaluator to publish its summary to the dashboard. The bundled eight-answer Gemini run measured 92.9% citation range accuracy and 13.84 seconds mean latency. Mean input and output tokens were 2727 and 607. Faithfulness, relevance, hallucination rate and cost were unmeasured because annotations and token prices were unavailable. OpenAI was not evaluated because no key was configured.

## Limits

Indexing and pull request review have file and context limits. GitHub comparisons can truncate file lists. Graph links and database indicators are heuristic. Citation checks validate ranges, not the truth of claims. Generated code and review findings need human inspection. Test execution and automatic application of changes are not provided. Live provider responses depend on credentials and network access. Production capacity and operations have not been validated.
