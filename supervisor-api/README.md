# supervisor-api

FastAPI backend for the Supervisor Agent — a LangGraph multi-agent system with checkpointing and reflection.

## Architecture

```text
User message
    └─▶ Supervisor LLM (routes: researcher | writer | FINISH)
             ├─▶ Researcher Node — ReAct loop with Wikipedia tool
             │       └─▶ back to Supervisor
             └─▶ Writer Node — draft → critique → refine (reflection)
                     └─▶ Supervisor → FINISH
```

## Key Patterns

| Pattern | Implementation |
| --- | --- |
| Supervisor routing | LLM returns `researcher` / `writer` / `FINISH` |
| Multi-agent graph | `StateGraph` with conditional edges |
| Checkpointing | `MemorySaver` (swap to `SqliteSaver` for prod) |
| Reflection loop | Draft → Critique → Refine in `_writer_node` |
| LangSmith tracing | Set `LANGCHAIN_TRACING_V2=true` in `.env` |

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add OPENAI_API_KEY
uvicorn app.main:app --reload --port 8009
```

## Docker

```bash
docker-compose up --build
```

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `POST` | `/chat/stream` | SSE streaming chat |
| `DELETE` | `/session/{id}` | Clear checkpointed session |
