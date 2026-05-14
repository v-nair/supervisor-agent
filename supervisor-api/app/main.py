import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import OpenAIError

from models import ChatRequest, ClearSessionResponse
from services.agent_service import clear_session, get_graph, stream_supervisor_response

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set")
    get_graph()
    logger.info("supervisor-api ready — graph compiled with MemorySaver checkpointer")
    yield
    logger.info("Shutting down supervisor-api")


app = FastAPI(title="Supervisor Agent API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "supervisor-agent"}


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    try:
        return StreamingResponse(
            stream_supervisor_response(req.session_id, req.message),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    except OpenAIError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.exception("Unexpected error in /chat/stream")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    clear_session(session_id)
    return ClearSessionResponse(cleared=True, session_id=session_id)
