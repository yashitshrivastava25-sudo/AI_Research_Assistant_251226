# TokenPlatter.ai

Autonomous Research & Knowledge Assistant powered by **FastAPI**, **LangGraph**, **PostgreSQL**, **ChromaDB**, **FastEmbed**, **Groq** (`openai/gpt-oss-120b` & `openai/gpt-oss-20b`), and **Angular**.

## Features

- **Dashboard**: Real-time workspace counts and daily token usage per model.
- **AI Research**: Objective planning (`20b`), parallel Knowledge & Web search (`Tavily`), Analysis (`120b`), model-based Verification (`120b`), and Report generation (`120b`) with approval interrupts, pause/resume/cancel/retry, and SSE event replay.
- **Knowledge Base**: PDF, DOCX, TXT, CSV, and Markdown upload with local embeddings (`BAAI/bge-small-en-v1.5`), ChromaDB storage, local reranking (`Xenova/ms-marco-MiniLM-L-6-v2`), duplicate detection, re-indexing, and chunk preview.
- **Agent Workspace**: Real status, models, tools, errors, logs, and pipeline graph view.
- **Reports**: Versioned Markdown preview with server-side **ReportLab PDF** and Markdown exports.
- **Chat History**: Streaming conversations with Knowledge Mode citation validation/stripping.
- **Settings & Demo Mode**: User preferences, integration status (no secret values), full data deletion, and a zero-quota read-only Demo Mode.

> **Embedding model note:** `BAAI/bge-small-en-v1.5` is primarily aimed at **English** text.

## Local Quickstart

1. **Start infrastructure (PostgreSQL + ChromaDB):**
   ```bash
   cd tokenplatter
   docker compose up -d
   ```

2. **Configure environment:**
   Create `tokenplatter/.env` with your `GROQ_API_KEY` (required), optional `TAVILY_API_KEY`, `DATABASE_URL`, `FIREBASE_PROJECT_ID`, and `ALLOWED_EMAILS`. Never commit `.env` or service account files.

3. **Run backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Activate venv, then:
   pip install -e ".[dev]"
   alembic upgrade head
   uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```

4. **Run frontend:**
   ```bash
   cd ../frontend
   npm install --legacy-peer-deps
   npx ng serve --host 127.0.0.1 --port 4200
   ```

5. **Run checks:**
   - Backend: `ruff check app tests`, `mypy app`, `pytest`
   - Frontend: `npm run build`, `npx ng test --watch=false`
