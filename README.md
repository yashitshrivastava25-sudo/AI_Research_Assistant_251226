# TokenPlatter.ai

Autonomous Research & Knowledge Assistant built with **Angular**, **FastAPI**, **LangGraph**, **PostgreSQL**, **ChromaDB**, **FastEmbed**, **ReportLab**, and **Groq** (`openai/gpt-oss-120b` and `openai/gpt-oss-20b`).

All application code lives under [`tokenplatter/`](tokenplatter/). See [`tokenplatter/docs/architecture.md`](tokenplatter/docs/architecture.md) for system and LangGraph Mermaid diagrams.

---

## Functionality (How It Works in Action)

1. **Authentication & Dashboard**
   - Sign in with **Google (Firebase Auth)** on the Angular app. An HTTP interceptor attaches the Firebase ID token to every API call.
   - FastAPI verifies the ID token, derives the verified `user_id`, and enforces `ALLOWED_EMAILS`.
   - The **Dashboard** displays real counts from PostgreSQL (`total_tasks`, `completed_tasks`, `documents`, `reports`, `conversations`) and daily token usage per Groq model.

2. **Knowledge Base (Local RAG)**
   - Upload **PDF, DOCX, TXT, CSV, or Markdown** files (up to 10 MB) via drag-and-drop or file picker.
   - Validates extension, MIME type, magic-byte signature, size, filename, and SHA-256 hash (blocking duplicates).
   - Extracts text (page-by-page for PDFs; scanned PDFs with no text fail clearly—OCR is out of scope) and chunks on headings/paragraphs (~1400 chars, 200 overlap, never across PDF pages, repeating CSV headers, capped at 512 tokens).
   - Embeds locally off the request thread with **FastEmbed** (`BAAI/bge-small-en-v1.5`, aimed at **English** text) and stores vectors in **ChromaDB** filtered by `user_id`.
   - Search rewrites follow-ups with `20b`, pulls 20 ChromaDB candidates, reranks locally (`Xenova/ms-marco-MiniLM-L-6-v2`), and returns top `K` (default 4). Supports chunk preview, re-indexing (build new version, then switch), and deletion from both stores.

3. **Autonomous Research Pipeline (LangGraph)**
   - **Planner (`openai/gpt-oss-20b`, low reasoning):** Produces a structured JSON plan with up to 4 subtasks, source flags, and estimated tokens.
   - **Orchestrator (deterministic, no LLM):** Enforces pause/cancel checks, token/call budgets, and pauses for **approval** before sending document-informed queries to external web search.
   - **Knowledge & Research (parallel):** Queries uploaded documents via `vector_search` and/or the web via **Tavily** (max 5 results/query, summarized with `20b`). Partial branch failure finishes as `completed_with_gaps`.
   - **Analysis (`openai/gpt-oss-120b`, medium reasoning):** Synthesizes claims linked to evidence IDs, comparisons, pros/cons, and gaps.
   - **Verification (`120b`):** Checks claims in batches (`supported`, `partly_supported`, `unsupported`, `conflicting`), removes `unsupported` claims, and labels results as a **model-based verification (not proof)**.
   - **Report Writer (`120b`):** Generates Executive Summary, Detailed Analysis, and Recommendations, merges them with the real Methodology (models used), Comparison Table, and References, and saves a versioned **Report**.

4. **Reports & Exports**
   - Preview versioned Markdown reports, delete them, or export as **Markdown** or server-side **ReportLab PDF** (with wrapped tables, page numbers, and clickable reference links).

5. **Streaming Chat with Citations**
   - Create, rename, and delete conversations.
   - In **Knowledge Mode**, answers stream via SSE over `fetch` (with stop button and `"Waiting for rate limit"` status). Unknown `[N]` citation markers are stripped and flagged; valid citations render document name, page, excerpt, and similarity score.

6. **Agent Workspace, Rate Limiter, Demo Mode & Settings**
   - **Agent Workspace** shows real status, model, task, tools, errors, logs, and pipeline graph edges for every agent.
   - All Groq calls go through a single per-model rate limiter (RPM, RPD, TPM, TPD) persisted in PostgreSQL, keeping requests within `MAX_REQUEST_TOKENS` and prioritizing chat over background runs.
   - **Demo Mode** provides a zero-quota read-only replay permanently labeled `SAMPLE DATA – not live research`, with a **"Run this live"** button.
   - **Settings** shows integration status (no secret values), persists model/RAG/theme preferences, and supports confirmed deletion of all user data (`DELETE /api/data`).

---

## Deployment Steps

### Prerequisites

- **Python 3.11.4+**
- **Node.js 22.12+** and **npm**
- **Docker** & **Docker Compose** (for PostgreSQL and ChromaDB, or full container builds)
- A **Groq API key** (required); optional **Tavily API key** for web search; **Firebase** project for Google Sign-In

### 1. Clone and Configure Environment

```bash
git clone https://github.com/yashitshrivastava25-sudo/AI_Research_Assistant_251226.git
cd AI_Research_Assistant_251226/tokenplatter
```

Create `tokenplatter/.env` with your environment variables (never commit `.env`, `.env.example`, or service account JSON files):

```env
GROQ_API_KEY=<your-groq-api-key>
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FAST_MODEL=openai/gpt-oss-20b
GROQ_RPM=30
GROQ_RPD=1000
GROQ_TPM=8000
GROQ_TPD=200000

MAX_REQUEST_TOKENS=6000
MAX_RUN_TOKENS=40000
MAX_RUN_MODEL_CALLS=20
DAILY_RUN_LIMIT=4

EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSIONS=384
RERANK_MODEL=Xenova/ms-marco-MiniLM-L-6-v2

TAVILY_API_KEY=<optional-tavily-api-key>

DATABASE_URL=postgresql+psycopg://tokenplatter:tokenplatter@localhost:5432/tokenplatter
CHROMA_HOST=localhost
CHROMA_PORT=8000

FIREBASE_PROJECT_ID=<your-firebase-project-id>
GOOGLE_APPLICATION_CREDENTIALS=<path-to-service-account.json>
ALLOWED_EMAILS=<comma-separated-allowed-emails>
CORS_ORIGINS=http://localhost:4200,http://127.0.0.1:4200
MAX_UPLOAD_MB=10
```

Configure the Firebase web client fields (`apiKey`, `authDomain`, `projectId`) in `tokenplatter/frontend/src/environments/environment.ts`.

### 2. Start PostgreSQL & ChromaDB

```bash
cd tokenplatter
docker compose up -d
```

- PostgreSQL: `localhost:5432`
- ChromaDB: `localhost:8000`

### 3. Run the Backend (FastAPI)

```bash
cd tokenplatter/backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

- API docs (OpenAPI/Swagger): `http://127.0.0.1:8001/api/docs`
- Health check: `http://127.0.0.1:8001/api/health`

### 4. Run the Frontend (Angular)

```bash
cd tokenplatter/frontend
npm install --legacy-peer-deps
npx ng serve --host 127.0.0.1 --port 4200
```

Open `http://127.0.0.1:4200` in your browser.

### 5. Docker Image Builds (Production)

Build the backend and frontend container images from `tokenplatter/`:

```bash
# Backend (pre-downloads BAAI/bge-small-en-v1.5 during build)
docker build -t tokenplatter-backend ./backend

# Frontend (multi-stage Angular build served by Nginx)
docker build -t tokenplatter-frontend ./frontend
```

Run them connected to your PostgreSQL and ChromaDB hosts:

```bash
docker run -d --name tokenplatter-backend \
  --env-file .env \
  -p 8001:8001 \
  tokenplatter-backend

docker run -d --name tokenplatter-frontend \
  -p 80:80 \
  tokenplatter-frontend
```

---

## Verification & CI

GitHub Actions CI (`.github/workflows/ci.yml`) runs these checks on every push and pull request to `main`:

- **Backend (`tokenplatter/backend`):**
  ```bash
  ruff check app tests
  mypy app
  pytest
  ```
- **Frontend (`tokenplatter/frontend`):**
  ```bash
  npm run build
  npx ng test --watch=false
  ```
