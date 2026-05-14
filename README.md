# Supervisor Agent

A LangGraph multi-agent system demonstrating the **supervisor routing pattern**, **LangGraph checkpointing**, and **reflection loops** — production patterns absent from simpler ReAct agents.

## What This Demonstrates

| Concept | Implementation |
| --- | --- |
| **Supervisor / Router pattern** | LLM decides which agent acts next via conditional edges |
| **LangGraph multi-agent graph** | `StateGraph` with `researcher` + `writer` + `supervisor` nodes |
| **Checkpointing** | `MemorySaver` — sessions persist across requests via `thread_id` |
| **Reflection / Self-Critique** | Writer drafts → critique LLM → refine in a 3-pass loop |
| **LangSmith observability** | Enable with `LANGCHAIN_TRACING_V2=true` in `.env` |
| **Streaming SSE** | `astream_events` v2 — routing, tool, token, reflection events |

## vs. Previous Projects

| Project | Orchestration | Memory | Streaming |
| --- | --- | --- | --- |
| research-agent (P4) | Manual `async` Python calls | In-memory dict | Yes |
| **supervisor-agent (P11)** | **LangGraph supervisor graph** | **Checkpointed (MemorySaver)** | **Yes + routing events** |

## Quick Start

```bash
# Backend
cd supervisor-api
cp .env.example .env  # add your OPENAI_API_KEY
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8009

# Frontend (new terminal)
cd supervisor-ui
npm install && npm run dev
```

Open `http://localhost:5173` and ask a research question.

## Project Structure

```text
supervisor-agent/
├── supervisor-api/        # FastAPI + LangGraph backend (port 8009)
│   └── app/
│       ├── config.py      # System prompts for all 3 LLM roles
│       ├── models.py      # Pydantic request/response models
│       └── services/
│           └── agent_service.py   # LangGraph graph + streaming
└── supervisor-ui/         # React + Vite frontend
    └── src/
        └── App.jsx        # Chat UI with agent activity sidebar
```

## How It Works

1. User sends a message → enters `supervisor` node
2. Supervisor LLM reads the conversation and outputs: `researcher` | `writer` | `FINISH`
3. If `researcher`: Wikipedia tool is called; result appended as `[Researcher]: …`
4. If `writer`: three LLM calls — draft → critique → refine; sends refined answer
5. Loop returns to supervisor; if writer has answered, supervisor outputs `FINISH`
6. All state persists via `MemorySaver` keyed by `thread_id` (session_id)
