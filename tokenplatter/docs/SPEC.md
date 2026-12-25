# TokenPlatter.ai specification

## 1. Product

A premium AI SaaS web app. It accepts a research request, plans tasks, searches uploaded documents and the web, delegates to specialized agents, checks claims and produces cited reports. Show the name exactly as "TokenPlatter.ai" in the logo, titles and reports.

## 2. Honesty rules

- Every visible control works. Hide features from later phases.
- Logs, statuses and progress come only from real events.
- Never invent sources, excerpts, page numbers or results.
- A failed call is recorded as failed. A missing integration shows "Unavailable" and what to configure.

## 3. Stack and layout

frontend/: Angular 22, TypeScript strict, Tailwind, markdown renderer with code highlighting, a light chart library, Vitest, Playwright.
backend/: FastAPI, Pydantic, LangGraph, official groq Python SDK, FastEmbed, ChromaDB, SQLAlchemy, Alembic, PostgreSQL, pytest.
backend/app/{api,core,models,schemas,services,agents,tools,llm,rag,reports}, tests/, docs/, docker-compose.yml.
Generate the Angular TypeScript API client from FastAPI's OpenAPI schema.

## 4. Configuration (.env.example)

GROQ_API_KEY (required)
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FAST_MODEL=openai/gpt-oss-20b
GROQ_RPM=30, GROQ_RPD=1000, GROQ_TPM=8000, GROQ_TPD=200000 (per model)
MAX_REQUEST_TOKENS=6000
MAX_RUN_TOKENS=40000
MAX_RUN_MODEL_CALLS=20
DAILY_RUN_LIMIT=4
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSIONS=384
RERANK_MODEL=Xenova/ms-marco-MiniLM-L-6-v2
TAVILY_API_KEY (optional)
DATABASE_URL, CHROMA_HOST, CHROMA_PORT
FIREBASE_PROJECT_ID, GOOGLE_APPLICATION_CREDENTIALS
ALLOWED_EMAILS, CORS_ORIGINS, MAX_UPLOAD_MB=10
Verify model IDs against Groq's models endpoint at startup. The Firebase web config is public client configuration; the service account file and API keys are secret.

## 5. LLM layer (backend/app/llm)

One LLMProvider interface with a Groq implementation using AsyncGroq. Nothing else calls Groq.
Model routing: 20b for planning, query rewriting, summarizing sources and titles; 120b for analysis, verification, reports and final answers. Routes are configurable.
Rate limiter: per model, track requests and tokens per minute and per day, persisted across restarts. Estimate input plus max completion tokens before sending; keep each request within MAX_REQUEST_TOKENS. Queue instead of failing. Read Groq's rate limit headers and retry-after. Chat takes priority over background runs.
When waiting, show "Waiting for rate limit" with the reset time. When a daily limit is reached, save the run and offer to resume later. Never silently switch models; record the model used for every call.
Reasoning: set reasoning_effort low for planning and rewriting, medium for analysis and verification, high only if the user selects it. Reasoning uses output tokens, so leave headroom. Do not display hidden reasoning.
Structured output: use response_format json_schema with strict true. Every property is required, additionalProperties is false, optional values are nullable. Still validate with Pydantic and allow one repair attempt. Groq does not support streaming or tool use in a structured output request, so keep these as separate calls.
Streaming: only for plain-text answers and report prose.
Log model, input and output tokens, latency and finish reason for every call, and show usage on the dashboard.

## 6. Security

Google sign-in through Firebase. FastAPI verifies the ID token on every protected request and derives the user ID from it. Enforce ownership, the allowlist, rate limits and daily limits. Check file extension, MIME type, signature, size and name; store uploads outside the web root under generated names. Treat document and web text as untrusted data that cannot trigger tools. Never execute user code or fetch arbitrary URLs. Errors are {code, message, retryable, requestId} with no stack traces.

## 7. Data model

PostgreSQL tables: users, settings, documents, chunks, conversations, messages, research_tasks, agent_executions, tool_executions, llm_calls, events, reports, sources.
Key fields: every owned row has user_id and timestamps. documents have status, content_hash, page_count, index_version. chunks have document_id, ordinal, text, page (nullable), embedding_model, index_version. research_tasks have objective, plan, status, tokens_used. llm_calls have task_id, model, input_tokens, output_tokens, status. events have task_id and sequence. sources have kind (document|web), chunk_id or url, title, excerpt, score, retrieved_at.
Add foreign keys with cascade rules and indexes on (user_id, created_at), (user_id, status), (task_id, sequence) and (document_id, index_version).
ChromaDB holds vectors keyed by chunk ID with user_id, document_id, type, date and index_version metadata.

## 8. Tools

web_search (Tavily), vector_search, get_document_chunk, list_documents, query_research_history, generate_pdf, export_markdown. Each has Pydantic input and output, timeout, retry policy, permitted agents and availability check. Call tools directly where the workflow is fixed, which saves tokens. Where the model must choose (chat), use Groq tool calling: validate arguments, inject user ID on the server, cap rounds at 3, retry a malformed tool call once, log every execution. Do not use Groq's built-in browser search or code execution.

## 9. RAG

PDF, DOCX, TXT, CSV and Markdown by drag-and-drop or picker. Extract with pypdf (page by page), python-docx, the csv module and UTF-8 decoding. Page numbers exist only for PDFs. A scanned PDF with no text fails with a clear message; OCR is out of scope.
Chunk on headings and paragraphs, about 1400 characters with 200 overlap, never across PDF pages. CSV chunks repeat headers. Check each chunk with the embedding tokenizer so none exceeds its 512-token limit.
Embed locally with FastEmbed in batches, off the request thread. Use its query method for questions and passage method for chunks. Download models during the Docker build. This embedding model is aimed at English; say so in the README.
Search: rewrite follow-ups, filter by user and metadata, take 20 candidates from ChromaDB with cosine distance, rerank locally, keep top K (default 4).
Answer: supply numbered chunks within the token budget and ask for markers like [1]. After streaming, the server removes and flags unknown markers and renders citations from stored metadata. If evidence is insufficient, say "I could not find this in your documents." Calibrate the minimum score with test questions.
Show document name, excerpt, page if available, similarity score and source link. Support text preview, delete from both stores, re-index (build new, then switch) and duplicate detection.

## 10. Agents

One LangGraph graph with typed shared state: task_id, user_id, objective, plan, document_evidence, web_evidence, findings, verification, report_id, errors, budget. Use reducers for lists written in parallel. State holds IDs and short summaries, not full documents.
Planner (20b): objective and capabilities in; JSON plan out {goal, subtasks[{id, title, agent, depends_on, queries}], needs_web, needs_documents, clarifying_question}. At most 4 subtasks.
Orchestrator: deterministic code with no model call; handles dependencies, budget, timeouts, approvals and failures.
Research: runs if web is needed and available; at most 5 results per query; 20b summarizes each source into short notes keeping URL, title and retrieved_at.
Knowledge: runs if documents are needed; returns chunks with citations.
Analysis (120b): processes evidence in small batches, then merges: claims with evidence IDs, comparisons, trends, pros and cons, gaps.
Verification (120b): always runs in research; checks claims in batches and marks each supported, partly_supported, unsupported or conflicting with a reason. One extra retrieval round at most. Unsupported claims are removed. Label this a model-based check, not proof.
Report (120b): writes one section per call, only from verified findings and existing source IDs.
Routing: Planner, then Research and/or Knowledge in parallel, Analysis, Verification, Report. LLM calls still pass through the shared queue.
Retry 429 after retry-after; retry 5xx and timeouts up to 3 times with backoff; never retry an invalid key. If one evidence branch fails, finish as "Completed with gaps". With no evidence, fail.
Use the LangGraph PostgreSQL checkpointer and interrupt for approvals. Require approval before sending document-derived queries to web search or exceeding budget. Run tasks independently of the browser connection, in a worker that reloads unfinished runs after a restart. Pause and cancel apply between nodes. Retry resumes from the last checkpoint. One active execution per task.

## 11. Screens

Sidebar: Dashboard, AI Research, Knowledge Base, Agent Workspace, Reports, Chat History, Settings, user profile.
Dashboard: welcome, New Research, total and completed tasks, documents, recent reports and conversations, agent activity, tokens used today per model, quick actions, all from real queries.
Research: objective, source choice, editable plan with Start, estimated tokens, task list, current agent and tool, completed-over-total progress, event log, pause, resume, cancel, retry, sources panel, output.
Chat: history, rename, delete, streaming markdown, code copy, stop, citations. Knowledge Mode uses documents only. Research Mode runs the graph. Keep recent messages plus a short summary within the token budget.
Agent Workspace: role, model, current task, status (Idle, Planning, Running, Waiting for rate limit, Waiting for approval, Completed, Failed), times, tools, errors, logs and a graph view.
Settings: integration status without secret values, model per route, reasoning effort, temperature, chunk size, overlap, top K, minimum score, theme, data deletion with confirmation.

## 12. Reports

Title, Executive Summary, Research Objectives, Methodology (from what actually ran, including models used), Key Findings, Detailed Analysis, Comparison Tables, Recommendations, Limitations, References. Preview, versions, Markdown export and server-side PDF (ReportLab) with wrapped tables, page numbers and clickable references.

## 13. API

GET /api/health, /api/capabilities, /api/dashboard, /api/usage
POST|GET /api/documents; GET|DELETE /api/documents/{id}; POST /api/documents/{id}/reindex; POST /api/search
POST|GET /api/conversations; PATCH|DELETE /api/conversations/{id}; GET|POST /api/conversations/{id}/messages
POST|GET /api/research; GET /api/research/{id}; POST /api/research/{id}/plan|run|pause|cancel|retry|approve; GET /api/research/{id}/events
GET /api/reports; GET|DELETE /api/reports/{id}; GET /api/reports/{id}/export
GET /api/agents/activity; GET|PUT /api/settings; DELETE /api/data
Stream with server-sent events read through fetch so the auth header can be sent. Events carry sequence numbers for replay: plan_ready, node_started, rate_limit_wait, tool_started, tool_finished, node_finished, approval_required, token, error, done.

## 14. Design

Original, dark-first enterprise look with a light theme: navy and charcoal, restrained blue and violet, clean type, sparing glass, rounded cards, soft shadows, reduced-motion support. Right panel for status and sources, collapsing to drawers on small screens. Skeletons, empty and error states, toasts, confirmations, keyboard access, visible focus and readable contrast.

## 15. Demo mode

A read-only sample workspace, permanently labeled "SAMPLE DATA – not live research", replaying "Compare RAG and fine-tuning for enterprise AI applications" over two fictional documents. It uses no Groq quota. No invented real-looking sources or statistics. Excluded from dashboard totals. "Run this live" starts a real run.

## 16. Phases

1. Monorepo, Docker Compose, database migrations, sign-in, Angular shell, themes, dashboard with real empty counts.
2. LLM layer with rate limiter, model check, streaming chat, history and usage.
3. Ingestion, local embeddings, ChromaDB, search, Knowledge Mode with citations.
4. Tools, agent graph, research screen, events, controls, approvals, monitor.
5. Verification, reports and exports.
6. Settings completion, demo mode, security review, end-to-end tests, Dockerfiles, CI with GitHub Actions, README, docs/architecture.md with Mermaid diagrams.

## 17. Done means

Builds, lint, type checks and tests were run and results reported. The app starts from a clean clone using the README. No secrets are committed.
