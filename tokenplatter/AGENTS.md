# TokenPlatter.ai

Autonomous Research & Knowledge Assistant. The full specification is docs/SPEC.md. Read it before planning any phase.

Stack: Angular 22 (frontend/), Python FastAPI (backend/), LangGraph, PostgreSQL, ChromaDB, Groq API (gpt-oss-120b and 20b), local embeddings.

Always

- The application's only LLM provider is Groq. Do not add Gemini or OpenAI API calls.
- Respect Groq token limits. Every LLM call goes through the shared rate-limited client.
- Work on one phase at a time. Produce an implementation plan and wait for my approval before editing.
- Never fake functionality, data, logs, citations or test results.
- Secrets stay in backend environment variables. Never read, print or commit .env values.
- Verify package and API usage against current official documentation.
- Run the relevant build and tests before saying a task is done, and report failures.
- Ask before deleting files or data, running destructive database commands, deploying, or adding a paid service.
