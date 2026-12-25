# TokenPlatter.ai Architecture

## System Architecture

```mermaid
flowchart LR
    UI["Angular Frontend"] -->|REST & fetch SSE + Firebase ID Token| API["FastAPI Backend"]
    API --> AUTH["Firebase Token Verify & Allowlist"]
    API --> LLM["Shared Groq LLMProvider & Rate Limiter"]
    LLM --> GROQ["Groq API (gpt-oss-120b / 20b)"]
    API --> RAG["RAG Pipeline (FastEmbed + Reranker)"]
    RAG --> CHROMA["ChromaDB"]
    API --> PG["PostgreSQL"]
    API --> TAVILY["Tavily Web Search API (optional)"]
    API --> PDF["ReportLab PDF & Markdown Exporters"]
```

## LangGraph Research Pipeline

```mermaid
flowchart TD
    START([Start]) --> P["Planner (20b, low reasoning)"]
    P --> O["Orchestrator (deterministic, approvals & pause/cancel)"]
    O -->|needs_documents| K["Knowledge Agent (vector_search)"]
    O -->|needs_web| R["Research Agent (Tavily + 20b summaries)"]
    O -->|waiting_approval / paused / cancelled| END([End])
    K --> A["Analysis Agent (120b, medium reasoning)"]
    R --> A
    A --> V["Verification Agent (120b, model-based check)"]
    V --> W["Report Writer (120b, versioned report)"]
    W --> END
```
