import json
import time
from typing import AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from litellm import acompletion
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="RunbookCopilot", version="0.1.0")

class ChatRequest(BaseModel):
    query: str

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "runbook-copilot"}

async def stream_tokens(query: str) -> AsyncIterator[str]:
    start_time = time.perf_counter()
    first_token_time = None

    response = await acompletion(
        model="groq/llama-3.1-8b-instant",
        messages=[{"role": "user", "content": query}],
        stream=True,
    )

    async for chunk in response:
        token = chunk.choices[0].delta.content or ""
        if not token:
            continue

        if first_token_time is None:
            first_token_time = time.perf_counter()

        # Each data line is one Server-Sent Event.
        yield f"data: {json.dumps({'token': token})}\n\n"

    ttft_ms = None
    if first_token_time is not None:
        ttft_ms = round((first_token_time - start_time) * 1000, 2)

    yield f"data: {json.dumps({'done': True, 'ttft_ms': ttft_ms})}\n\n"


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    return StreamingResponse(
        stream_tokens(request.query),
        media_type="text/event-stream",
    )