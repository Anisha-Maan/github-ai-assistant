# Architecture

## Runtime

```mermaid
flowchart LR
  UI[Next.js dashboard] --> API[FastAPI]
  API --> GH[GitHub API]
  API --> Queue[Redis and Celery]
  Queue --> Worker[Index worker]
  Worker --> GH
  Worker --> Parser[Python AST and Tree-sitter]
  Parser --> Graph[Static graph and source chunks]
  Graph --> SQLite[SQLite snapshots and revisions]
  Graph --> Embed[Embedding adapter]
  Embed --> Chroma[Chroma collections]
  API --> Retrieval[Hybrid retrieval]
  Retrieval --> Chroma
  Retrieval --> Agent[Bounded workflow]
  Agent --> LLM[Gemini or OpenAI adapter]
  LLM --> API
```

Local mode can index synchronously and use embedded Chroma. Compose uses a worker, Redis and a separate Chroma service. API and worker share the application data directory for snapshots and evaluation records.

## Indexing

```mermaid
sequenceDiagram
  participant API
  participant Worker
  participant GitHub
  participant Store
  API->>GitHub: Read repository and commit tree
  API->>Worker: Queue indexing job
  Worker->>Store: Read cached source hashes
  Worker->>GitHub: Fetch changed source files
  Worker->>Worker: Parse symbols and build graph
  Worker->>Store: Update changed vectors and snapshots
  API->>Worker: Poll job status through Redis
```

The indexer limits source files and file sizes. Python uses the standard AST. JavaScript, TypeScript, TSX and Java use Tree-sitter. Other supported files use line chunks. The graph records imports, approximate call targets, local assignment inputs, branch counts, detected routes and possible database operations. Literal frontend requests can be linked to matching backend routes. Dynamic dispatch, aliases and runtime behavior can be missed. Complete revisions save a graph and revision identifier. Partial source snapshots can also be cached.

## Retrieval and chat

```mermaid
flowchart TD
  Q[Question and recent context] --> Plan[Workflow selection]
  Plan --> Expand[Query variants]
  Expand --> Semantic[Semantic searches]
  Expand --> Lexical[BM25]
  Semantic --> Fuse[Rank fusion]
  Lexical --> Fuse
  Fuse --> Neighbors[Related files and parent chunks]
  Neighbors --> Rank[Optional cross encoder]
  Rank --> Context[Deduplication and context windows]
  Context --> Answer[LLM response]
  Answer --> Verify[Check citation ranges]
  Verify --> UI[Answer and evidence]
```

Retrieval is scoped to a repository collection filter. The workflow uses a bounded plan and records tool steps. It can inspect related files and retry an empty search. Citation verification checks path and line ranges against retrieved evidence. It does not prove that a claim follows from the cited code. The model can be asked to retry invalid citations once.

## Change intelligence

The change service compares the indexed revision to the current default branch and can summarize pull requests. Saved graphs can be compared by commit hash. Impact analysis follows observed reverse symbol calls to a bounded depth. It does not model all runtime dependencies.

## Main modules

| Module | Responsibility |
| --- | --- |
| `repository_indexer.py` | Fetch, reuse and index source |
| `syntax_analysis.py`, `code_graph.py` | Parse symbols and build static relationships |
| `code_chunker.py`, `vector_store.py` | Create and synchronize source chunks |
| `hybrid_retrieval.py` | Rank and compress retrieved context |
| `agent_workflow.py`, `chat_rag.py` | Coordinate evidence gathering and answers |
| `llm.py` | Provider calls and usage reporting |
| `source_snapshot.py`, `impact_analysis.py` | Persist and compare graphs |
| `evaluation_store.py` | Read recorded benchmark results |

## Boundaries

Generated changes are proposals for inspection and download. The application does not execute generated tests or apply or push changes to GitHub. The static graph is approximate and bounded. Live provider calls, large repositories and deployment capacity require separate validation.

## End-to-end walkthrough

This guide follows the code from opening the website through indexing, searching, chatting and generating a proposal. The repository being analyzed lives on GitHub. Its source is fetched into the backend for analysis and stored in the index for later retrieval.

### 1. The user opens the dashboard

1. `frontend/app/page.tsx` renders the home page and `RepositoryForm`.
2. `frontend/components/RepositoryForm.tsx` checks the URL, saves it in browser session storage under `repositoryUrl`, and navigates to `/analyze`.
3. `frontend/app/analyze/page.tsx` reads that value and calls `analyzeRepository` from `frontend/services/api.ts`.
4. The API helper sends `POST /repository/analyze` with a JSON body containing `repository_url`.
5. The page shows loading, error or dashboard content based on the response.

The browser talks to FastAPI through the base URL configured by `NEXT_PUBLIC_API_URL`. The default is `http://127.0.0.1:8000`.

### 2. FastAPI collects repository information

`backend/app/main.py` creates the application and registers the routers. The analysis handler is in `backend/app/routes/repository.py`.

1. `parse_repository_url` extracts the owner and repository name.
2. `GitHubClient` fetches repository metadata, the latest default-branch commit, language statistics, the Git tree and the README.
3. The handler limits the tree to `MAX_FILES` entries and marks the response partial when appropriate.
4. `calculate_statistics` counts files and directories. `build_file_tree` turns the flat Git tree into nested nodes for the UI.
5. `enrich_technology_stack` uses GitHub language data, file names, dependency files and detector functions to build the stack. README mentions are returned separately.
6. `calculate_health_score` computes a rule-based score from documentation, organization, testing, dependencies and CI/CD indicators.
7. The handler starts indexing synchronously or queues a background job, depending on `BACKGROUND_INDEXING`.
8. A `RepositoryAnalysisResponse` returns metadata, the file tree, statistics, health, stack, indexing status and available graph or AI insights.

The graph and AI insights may initially be empty in background mode. The dashboard then polls the job.

### 3. The indexer turns source into searchable records

`backend/app/services/repository_indexer.py` coordinates the following steps.

1. Select indexable files, filter by size and apply `MAX_INDEX_FILES`.
2. Read cached source hashes from `source_snapshot.py`. Reuse content when the Git blob hash matches. Fetch changed files through `GitHubClient` at the selected commit.
3. Call `build_code_graph` in `code_graph.py`. It collects source files, imports, approximate calls, routes, model classes and possible database interactions.
4. `syntax_analysis.py` uses Python AST or Tree-sitter for JavaScript, TypeScript, TSX and Java. It records symbols, calls, local assignment inputs and branch counts. Cross-file resolution follows observed imports where a target is unambiguous.
5. `code_chunker.py` creates chunks carrying source text, path, symbol, language and line range. Other supported file types use line-based chunks.
6. The indexer attaches related paths and relationship descriptions to chunks.
7. `vector_store.sync_repository` compares file fingerprints, replaces changed records and removes missing records when the snapshot is complete. The embedding adapter converts chunk text into vectors for Chroma.
8. `save_snapshot` writes source content to SQLite. A complete revision also saves its commit and graph. Partial source snapshots can be cached without replacing the saved complete revision.

For a repository named `owner/project`, the index uses the lowercase identifier `owner/project`. Chroma records include this identifier as metadata. A different embedding model uses a separate collection.

### 4. Background jobs and progress

When background indexing is enabled, the API submits `index_job` from `backend/app/worker.py` to Celery. Redis carries job messages and results.

The worker obtains a per-repository job lock, runs the indexer, and reports progress after files are processed. It can retry an indexing error twice. Cancellation is cooperative and checked during progress updates. A concurrent job for the same repository can return `busy`.

`frontend/components/IndexProgress.tsx` polls `GET /repository/jobs/{id}`. The cancel button calls `POST /repository/jobs/{id}/cancel`. When the job completes, `analyze/page.tsx` updates the graph, indexing status and AI insights.

### 5. Architecture diagrams and symbol exploration

There are two sources of diagrams.

- `DependencyGraph` and `SymbolExplorer` build Mermaid diagrams from static graph edges returned by the indexer. Selecting a symbol shows its observed callers and callees.
- `ai_summary.py` sends repository metadata, a README excerpt and bounded graph evidence to the selected LLM. It requests a summary and Mermaid diagram. The response is displayed through `MermaidDiagram`.

The symbol explorer can call `GET /repository/impact`. `impact_analysis.py` follows reverse symbol-call edges to a bounded depth. This is a static estimate. Dynamic dispatch and unresolved imports may be absent.

### 6. Semantic search

```mermaid
sequenceDiagram
  participant UI as Search panel
  participant API as FastAPI
  participant R as Hybrid retrieval
  participant C as Chroma
  UI->>API: POST /repository/search
  API->>R: Repository, query and filters
  R->>C: Semantic queries and source chunks
  R->>R: BM25, rank fusion and optional reranking
  R-->>API: Ranked source excerpts
  API-->>UI: Paths, symbols, lines and scores
```

`frontend/components/SemanticSearch.tsx` calls `searchRepository` in the API helper. `backend/app/routes/chat.py` handles the request and invokes `hybrid_retrieve`.

1. `expand_queries` creates a small set of query variants.
2. Chroma returns semantic matches. BM25 ranks text using paths, symbols and source content.
3. Reciprocal rank fusion combines rankings. Related files and parent chunks can be included as candidates.
4. An optional cross encoder reranks candidates. If it fails to load, the fused ranking is retained.
5. Overlapping results are removed. Long source windows may be compressed while preserving line ranges.
6. The response contains source excerpts and scores. `CodeExcerpt` highlights the displayed code.

Search can filter by file path, language or chunk type. The confidence value is a heuristic and is not a calibrated probability.

### 7. Chat and cited answers

```mermaid
sequenceDiagram
  participant UI as ChatInterface
  participant API as Chat route
  participant A as Evidence workflow
  participant R as Hybrid retrieval
  participant L as LLM adapter
  UI->>API: Question and recent history
  API->>A: Select workflow and gather evidence
  A->>R: Retrieve relevant chunks
  A->>A: Inspect related modules or retry empty search
  A-->>API: Evidence and steps
  API->>L: Generate grounded answer
  L-->>API: Answer with citations
  API->>API: Check citation paths and lines
  API-->>UI: Answer, evidence and citation status
```

`ChatInterface.tsx` sends the query and history through `sendChatMessage`. The chat route calls `generate_chat_response` in `chat_rag.py`.

`workflow_router.py` selects an intent such as architecture, dependencies or test design. `agent_workflow.py` keeps a shared state containing the plan, evidence and step results. It searches, optionally inspects related files and can retry an empty search using prior context. The current workflow uses predefined tools and bounded routing.

`chat_rag.py` builds a prompt from the retrieved source and conversation. `llm.py` selects Gemini or OpenAI using configuration. The response is checked for citations of the form `[path/file.py:42]`. Invalid ranges can trigger one model retry. The route removes remaining invalid citations and returns evidence metadata and workflow steps.

The UI displays links to GitHub source lines. Links currently use the repository's `HEAD`, which may have moved since indexing. A valid citation range confirms the line was retrieved, not that every claim is correct.

### 8. Developer proposals

`frontend/components/DeveloperWorkflows.tsx` lets the user select a source file and request a review, tests, a refactor or documentation. It calls `POST /repository/artifacts`.

`artifact_service.py` fetches the selected file from the default branch and retrieves related indexed evidence. It asks the configured model for structured output and validates the response with Pydantic. Review suggestions are retained when the quoted source can be located near the reported line.

For refactors and tests, the service builds a unified diff. The UI shows the proposal and requires approval before downloading the patch. Documentation and review reports can be downloaded as Markdown. The visible result history lasts for the current component session. Generated code is not executed or applied by the application.

### 9. Repository changes

`RepositoryChanges.tsx` calls `GET /repository/changes`. `change_intelligence.py` compares the saved indexed commit with the latest default-branch commit using GitHub's comparison response. It returns changed files, recent commits and related indexed modules.

The pull request action calls `POST /repository/pull-requests/{number}/review`. It requests available textual patches and asks the model for a bounded review. The response can be incomplete when GitHub omits patches or limits the file list.

The graph comparison form calls `GET /repository/architecture-changes`. Both commit hashes must already have complete saved graphs. The service compares observed edges and returns added and removed relationships. Reanalyzing a new commit updates the index.

### 10. Evaluation

`backend/benchmarks/questions.json` holds questions, expected files and symbols, reference answers and criteria for this project. `evaluate.py` builds a temporary local index and measures vector or hybrid retrieval using Precision@K, Recall@K, MRR and latency. The file-level metrics count distinct relevant paths in the first K chunks.

Optional answer generation records evidence ranges, citations, latency and provider usage. `evaluate_answers.py` calculates citation range accuracy and aggregates human annotations for relevance, faithfulness and hallucinations when present. Missing annotations produce null values.

`EvaluationDashboard.tsx` loads `GET /repository/evaluations`. `evaluation_store.py` reads bundled benchmark summaries and application data JSONL files. Results refer to the benchmark corpus, independent of the repository currently open in the dashboard.

## API reference

| Method and path | Input | Output |
| --- | --- | --- |
| `GET /` | None | API status |
| `POST /repository/analyze` | `repository_url` | Metadata, stack, tree, health and indexing status |
| `POST /repository/search` | `repository_url`, `query`, optional filters and `top_k` | Ranked code excerpts |
| `POST /repository/chat` | `repository_url`, `query`, optional `history` | Answer, citations and workflow steps |
| `GET /repository/index-status` | `repository_url` query parameter | Indexed file and chunk counts |
| `GET /repository/jobs/{id}` | Job UUID | Background state or result |
| `POST /repository/jobs/{id}/cancel` | Job UUID | Cancellation request status |
| `GET /repository/impact` | `repository_url`, `file_path`, `symbol` | Observed dependent symbols |
| `GET /repository/architecture-changes` | `repository_url`, `base`, `head` | Added and removed graph edges |
| `GET /repository/changes` | `repository_url` | Commit and file comparison |
| `POST /repository/pull-requests/{number}/review` | `repository_url` query parameter | Review of available patches |
| `POST /repository/artifacts` | Repository URL, kind, path and instructions | Proposed content, findings or diff |
| `GET /repository/evaluations` | None | Recorded benchmark summaries |

For example, an analysis request body looks like

```json
{
  "repository_url": "https://github.com/owner/project"
}
```

A chat request adds the question and optional conversation history.

```json
{
  "repository_url": "https://github.com/owner/project",
  "query": "How does the indexer work?",
  "history": []
}
```

FastAPI validates request shapes using the models in `backend/app/models/`. Interactive request examples are available at `/docs` when the API is running.

## Terms used in the flow

| Term | Meaning here |
| --- | --- |
| Chunk | A source excerpt with its file, symbol and line range |
| Embedding | A numeric representation used for similarity search |
| Static graph | Relationships inferred from source syntax |
| BM25 | A text ranking method based on matching terms |
| Rank fusion | Combining rankings from different searches |
| Reranking | Scoring a smaller set of candidates again |
| RAG | Retrieving source evidence before generating an answer |
| Snapshot | Saved source content and revision information |

## Where data lives

| Data | Location | Used for |
| --- | --- | --- |
| Current URL | Browser session storage | Selecting the repository |
| Analysis response | React state | Rendering the dashboard |
| Source snapshots and graphs | SQLite under `CHROMA_PERSIST_DIRECTORY` | Reuse and revision comparisons |
| Source chunks and vectors | Chroma | Semantic search and retrieval |
| Job state | Redis | Progress, cancellation and results |
| Benchmark summaries | `backend/benchmarks` and application data directory | Evaluation dashboard |

The API and worker need the same application data directory and embedding configuration. Compose provides shared application storage and separate Chroma and Redis volumes. Browser state is not the permanent source of the index.

## File map

| Area | Files to read first |
| --- | --- |
| Website | `frontend/app/page.tsx`, `frontend/app/analyze/page.tsx` |
| Browser requests | `frontend/services/api.ts` |
| UI features | `frontend/components/` |
| API setup | `backend/app/main.py` |
| HTTP handlers | `backend/app/routes/repository.py`, `chat.py`, `artifacts.py` |
| Request and response shapes | `backend/app/models/` |
| GitHub access | `backend/app/services/github_client.py`, `repository_url.py` |
| Stack and health | `repository_analyzer.py`, `technology_detector.py`, `health_scorer.py` |
| Parsing and indexing | `repository_indexer.py`, `syntax_analysis.py`, `code_graph.py`, `code_chunker.py` |
| Storage | `vector_store.py`, `embedding_service.py`, `source_snapshot.py` |
| Search and chat | `hybrid_retrieval.py`, `agent_workflow.py`, `workflow_router.py`, `chat_rag.py` |
| Model calls | `llm.py`, `ai_summary.py` |
| Changes and proposals | `change_intelligence.py`, `impact_analysis.py`, `artifact_service.py` |
| Jobs and configuration | `backend/app/worker.py`, `backend/app/core/config.py` |
| Deployment and tests | `docker-compose.yml`, both Dockerfiles, `backend/tests/` |

## Example request lifecycle

Suppose a user asks where repository indexing happens after analyzing a project.

1. The browser sends the question and repository URL to `/repository/chat`.
2. The route derives the repository identifier. The workflow retrieves matching chunks from that repository's index.
3. Retrieval may return `repository_indexer.py` and related code, ranked with their line ranges.
4. The LLM receives those excerpts and produces an explanation with file citations.
5. The backend checks citation ranges and returns the answer and evidence.
6. The chat window displays the answer and clickable source links.

This example illustrates the flow. Actual retrieved files and answers depend on the index, query and model.

## Running and checking the system

For Compose, copy `backend/.env.example` to `backend/.env`, configure the desired model provider, and run `docker compose up --build` from the project root. Open `http://localhost:3000` and the API documentation at `http://localhost:8000/docs`.

For local development, follow the setup in the README. Backend tests run with `python -m unittest discover -s tests` from `backend/`. Set `RUN_RAG_INTEGRATION=1` to include the Chroma integration test. Frontend checks use `npm run lint`, `npx tsc --noEmit` and `npm run build` from `frontend/`.

## Practical limits

- Tree and file limits can produce partial analysis.
- Source graphs use static observations and have bounded result sizes.
- Generated summaries and proposals require human inspection.
- A missing provider key can leave AI insights unavailable and chat unconfigured.
- Provider calls and model downloads depend on network availability.
- Generated tests are proposals and are not run by the application.
- The Docker deployment requires a working Docker engine for verification.
