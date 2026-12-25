---
trigger: glob
globs: backend/**
---

- Python 3.11.4 or newer (confirm library support), type hints everywhere, ruff and mypy clean.
- Routes stay thin. Logic lives in services, agents, tools, llm and rag packages.
- Pydantic models for every request, response and model output.
- Only the llm package imports the Groq SDK.
- Every database and vector query is filtered by the verified user ID.
- SQLAlchemy 2 with Alembic migrations. Pin dependencies with a lock file.
- Mock Groq and Tavily in tests. Live tests are opt-in because they use daily quota.
