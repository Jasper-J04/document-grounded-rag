import asyncio
import json
from contextlib import suppress

import httpx
from anyio import CancelScope
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .models import ChatClient, ServiceError


SYSTEM_PROMPT = "You are a helpful assistant for local model testing. Reply in the user's language."
INPUT_TOKENS = 7000
REPLY_TOKENS = 1024
HEARTBEAT_SECONDS = 10

router = APIRouter(tags=["Local model debug"])


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    user: str = Field(min_length=1, max_length=32000)
    assistant: str = Field(min_length=1, max_length=131072)


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=32000)
    history: list[Turn] = Field(default_factory=list, max_length=512)


async def prompt_tokens(upstream: httpx.AsyncClient, messages: list[dict]) -> int:
    rendered = await upstream.post("/apply-template", json={"messages": messages, "add_generation_prompt": True})
    prompt = rendered.raise_for_status().json()["prompt"]
    encoded = await upstream.post("/tokenize", json={"content": prompt, "add_special": True, "parse_special": True})
    return len(encoded.raise_for_status().json()["tokens"])


async def fit_context(upstream: httpx.AsyncClient, query: ChatInput, budget: int) -> tuple[list[dict], int, int]:
    total = len(query.history)
    low, high, count = 0, total, total
    best = None
    # The Qwen template adds role delimiters for every complete turn, so the token count grows with the suffix.
    while low <= high:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for turn in query.history[total - count:]:
            messages.extend(({"role": "user", "content": turn.user}, {"role": "assistant", "content": turn.assistant}))
        messages.append({"role": "user", "content": query.message})
        tokens = await prompt_tokens(upstream, messages)
        if tokens <= budget:
            best = (messages, count, tokens)
            low = count + 1
        else:
            high = count - 1
        count = (low + high) // 2
    if best is None:
        raise ServiceError("This message is too long for the local context. Split it into smaller messages.")
    return best


async def model_events(upstream: httpx.AsyncClient, local: ChatClient, query: ChatInput):
    try:
        response = await upstream.get("/props", timeout=5)
        properties = response.raise_for_status().json()
        if properties["model_alias"] != local.model:
            raise ServiceError("The running model uses a different alias from the configured local model.")
        context_size = properties["default_generation_settings"]["n_ctx"]
        reply_budget = min(REPLY_TOKENS, context_size // 4)
        input_budget = min(INPUT_TOKENS, context_size - reply_budget)
        messages, turns, tokens = await fit_context(upstream, query, input_budget)
        yield {"type": "context", "model": local.model, "history_turns": turns,
               "input_tokens": tokens, "input_budget": input_budget}

        body = {
            "model": local.model, "messages": messages, "stream": True,
            "temperature": 0, "max_tokens": reply_budget,
        }
        received_text = False
        finish_reason = None
        async with upstream.stream("POST", local.url + "/chat/completions", json=body) as completion:
            completion.raise_for_status()
            async for line in completion.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    if not received_text:
                        raise ServiceError("The local model returned an empty reply.")
                    yield {"type": "done", "finish_reason": finish_reason}
                    return
                item = json.loads(data)
                if "error" in item:
                    raise ServiceError("The local model stopped with an error. Try again.")
                choices = item["choices"]
                if choices:
                    choice = choices[0]
                    finish_reason = choice.get("finish_reason") or finish_reason
                    text = choice.get("delta", {}).get("content")
                    if text:
                        received_text = received_text or bool(text.strip())
                        yield {"type": "delta", "text": text}
        raise ServiceError("The connection closed before the local model finished its reply.")
    except ServiceError as error:
        yield {"type": "error", "message": str(error)}
    except httpx.TimeoutException:
        yield {"type": "error", "message": "The local model took too long to respond. Try a shorter message."}
    except httpx.RequestError:
        yield {"type": "error", "message": "The local model is offline. Start the model service and try again."}
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        yield {"type": "error", "message": f"The local model returned HTTP {code}. Check the model service and try again."}
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        yield {"type": "error", "message": "The local model returned an unreadable response."}


async def chat_stream(local: ChatClient, query: ChatInput):
    upstream = httpx.AsyncClient(
        base_url=local.url.removesuffix("/v1"), trust_env=False, timeout=httpx.Timeout(360, connect=4),
    )
    events = model_events(upstream, local, query)
    pending = None
    try:
        while True:
            pending = asyncio.create_task(anext(events, None))
            while not pending.done():
                done, _ = await asyncio.wait((pending,), timeout=HEARTBEAT_SECONDS)
                if not done:
                    yield ": keep-alive\n\n"
            event = pending.result()
            if event is None:
                return
            yield f"data: {json.dumps(event, ensure_ascii=False, separators=(',', ':'))}\n\n"
    finally:
        with CancelScope(shield=True):
            if pending is not None and not pending.done():
                pending.cancel()
                with suppress(asyncio.CancelledError):
                    await pending
            await events.aclose()
            await upstream.aclose()


@router.get("/api/chat/status")
def chat_status(request: Request):
    local = request.app.state.local_chat_model
    return {"model": local.model if local else None, "ready": bool(local and local.ready())}


@router.post("/api/chat")
def chat(query: ChatInput, request: Request):
    local = request.app.state.local_chat_model
    if local is None:
        raise HTTPException(503, "The local model service is unavailable.")
    return StreamingResponse(chat_stream(local, query), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
    })
