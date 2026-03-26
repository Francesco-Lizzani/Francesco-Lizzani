"""
OpenAI-Compatible REST API Proxy per Claude.

Questo server espone un endpoint compatibile con l'API OpenAI
(/v1/chat/completions) che traduce le richieste al formato Anthropic.

Perfetto per l'integrazione diretta con OpenAI Agent Builder
come "Custom Model Provider".

Uso:
    python openai_proxy.py

Configurazione in Agent Builder:
    Base URL: http://localhost:9090/v1
    API Key: la tua ANTHROPIC_API_KEY
    Model: claude-sonnet-4 (o qualsiasi altro modello supportato)
"""

import os
import json
import time
import logging
from typing import AsyncGenerator

from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route
from starlette.middleware.cors import CORSMiddleware
import anthropic
import uvicorn

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("openai-proxy")

CLAUDE_MODELS = {
    "claude-opus-4": "claude-opus-4-20250514",
    "claude-sonnet-4": "claude-sonnet-4-20250514",
    "claude-haiku-3.5": "claude-haiku-3-5-20241022",
    "claude-opus-4.6": "claude-opus-4-6",
    "claude-sonnet-4.6": "claude-sonnet-4-6",
    "claude-haiku-4.5": "claude-haiku-4-5-20251001",
    # Alias OpenAI-style
    "gpt-4": "claude-opus-4-20250514",
    "gpt-4o": "claude-sonnet-4-20250514",
    "gpt-4o-mini": "claude-haiku-3-5-20241022",
    "gpt-3.5-turbo": "claude-haiku-3-5-20241022",
}

MODEL_INFO = {
    "claude-opus-4-20250514": {
        "context_window": 200000,
        "max_output": 32000,
    },
    "claude-sonnet-4-20250514": {
        "context_window": 200000,
        "max_output": 16000,
    },
    "claude-haiku-3-5-20241022": {
        "context_window": 200000,
        "max_output": 8192,
    },
    "claude-opus-4-6": {
        "context_window": 200000,
        "max_output": 32000,
    },
    "claude-sonnet-4-6": {
        "context_window": 200000,
        "max_output": 16000,
    },
    "claude-haiku-4-5-20251001": {
        "context_window": 200000,
        "max_output": 8192,
    },
}


def get_client(api_key: str | None = None) -> anthropic.Anthropic:
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY mancante")
    return anthropic.Anthropic(api_key=key)


def resolve_model(model_name: str) -> str:
    """Risolvi il nome del modello al model ID Anthropic."""
    if model_name in CLAUDE_MODELS:
        return CLAUDE_MODELS[model_name]
    # Se è già un model ID completo, usalo direttamente
    if model_name.startswith("claude-"):
        return model_name
    # Fallback a Sonnet
    logger.warning(f"Modello sconosciuto '{model_name}', uso claude-sonnet-4")
    return "claude-sonnet-4-20250514"


def extract_api_key(request: Request) -> str | None:
    """Estrai l'API key dall'header Authorization."""
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


def convert_openai_messages(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """Converti messaggi OpenAI -> Anthropic."""
    system = None
    result = []

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")

        if role == "system":
            if isinstance(content, list):
                system = " ".join(
                    p.get("text", "") for p in content if p.get("type") == "text"
                )
            else:
                system = content
            continue

        anthropic_role = "assistant" if role == "assistant" else "user"

        if isinstance(content, list):
            parts = []
            for part in content:
                if part.get("type") == "text":
                    parts.append({"type": "text", "text": part["text"]})
                elif part.get("type") == "image_url":
                    url = part.get("image_url", {}).get("url", "")
                    if url.startswith("data:"):
                        header, data = url.split(",", 1)
                        media_type = header.split(";")[0].split(":")[1]
                        parts.append({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": data,
                            }
                        })
                    else:
                        parts.append({
                            "type": "image",
                            "source": {"type": "url", "url": url}
                        })
            result.append({"role": anthropic_role, "content": parts})
        else:
            result.append({"role": anthropic_role, "content": content or ""})

    return system, result


def convert_tools_openai_to_anthropic(tools: list[dict]) -> list[dict]:
    """Converti tool definitions da formato OpenAI a formato Anthropic."""
    anthropic_tools = []
    for tool in tools:
        if tool.get("type") == "function":
            func = tool["function"]
            anthropic_tools.append({
                "name": func["name"],
                "description": func.get("description", ""),
                "input_schema": func.get("parameters", {"type": "object", "properties": {}}),
            })
    return anthropic_tools


def convert_tool_calls_to_openai(content_blocks: list) -> list[dict]:
    """Converti tool_use blocks Anthropic in tool_calls OpenAI."""
    tool_calls = []
    for block in content_blocks:
        if block.type == "tool_use":
            tool_calls.append({
                "id": block.id,
                "type": "function",
                "function": {
                    "name": block.name,
                    "arguments": json.dumps(block.input),
                },
            })
    return tool_calls


# --- API Endpoints ---

async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "claude-openai-proxy"})


async def list_models(request: Request) -> JSONResponse:
    """GET /v1/models - Elenca modelli disponibili."""
    models = []
    seen = set()
    for alias, model_id in CLAUDE_MODELS.items():
        if model_id not in seen:
            seen.add(model_id)
            models.append({
                "id": alias,
                "object": "model",
                "created": 1700000000,
                "owned_by": "anthropic",
                "permission": [],
                "root": model_id,
                "parent": None,
            })
    return JSONResponse({"object": "list", "data": models})


async def chat_completions(request: Request) -> JSONResponse | StreamingResponse:
    """POST /v1/chat/completions - Endpoint principale."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"error": {"message": "Invalid JSON", "type": "invalid_request_error"}},
            status_code=400,
        )

    model_name = body.get("model", "claude-sonnet-4")
    messages = body.get("messages", [])
    temperature = body.get("temperature", 0.7)
    max_tokens = body.get("max_tokens") or body.get("max_completion_tokens", 4096)
    stream = body.get("stream", False)
    tools = body.get("tools")
    tool_choice = body.get("tool_choice")
    top_p = body.get("top_p", 1.0)
    stop = body.get("stop")

    if not messages:
        return JSONResponse(
            {"error": {"message": "messages is required", "type": "invalid_request_error"}},
            status_code=400,
        )

    model_id = resolve_model(model_name)
    api_key = extract_api_key(request)

    try:
        client = get_client(api_key)
    except ValueError as e:
        return JSONResponse(
            {"error": {"message": str(e), "type": "authentication_error"}},
            status_code=401,
        )

    system, anthropic_messages = convert_openai_messages(messages)

    if not anthropic_messages:
        return JSONResponse(
            {"error": {"message": "No user/assistant messages", "type": "invalid_request_error"}},
            status_code=400,
        )

    kwargs: dict = {
        "model": model_id,
        "messages": anthropic_messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if system:
        kwargs["system"] = system
    if top_p < 1.0:
        kwargs["top_p"] = top_p
    if stop:
        kwargs["stop_sequences"] = stop if isinstance(stop, list) else [stop]
    if tools:
        kwargs["tools"] = convert_tools_openai_to_anthropic(tools)
        if tool_choice:
            if tool_choice == "auto":
                kwargs["tool_choice"] = {"type": "auto"}
            elif tool_choice == "none":
                kwargs["tool_choice"] = {"type": "none"}
            elif tool_choice == "required":
                kwargs["tool_choice"] = {"type": "any"}
            elif isinstance(tool_choice, dict) and tool_choice.get("type") == "function":
                kwargs["tool_choice"] = {
                    "type": "tool",
                    "name": tool_choice["function"]["name"],
                }

    if stream:
        return StreamingResponse(
            _stream_response(client, kwargs, model_name),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Non-streaming
    try:
        response = client.messages.create(**kwargs)
    except anthropic.AuthenticationError:
        return JSONResponse(
            {"error": {"message": "Invalid API key", "type": "authentication_error"}},
            status_code=401,
        )
    except anthropic.RateLimitError:
        return JSONResponse(
            {"error": {"message": "Rate limit exceeded", "type": "rate_limit_error"}},
            status_code=429,
        )
    except anthropic.BadRequestError as e:
        return JSONResponse(
            {"error": {"message": str(e), "type": "invalid_request_error"}},
            status_code=400,
        )

    # Costruisci risposta OpenAI
    text_content = ""
    tool_calls = []
    for block in response.content:
        if block.type == "text":
            text_content += block.text
        elif block.type == "tool_use":
            tool_calls.append({
                "id": block.id,
                "type": "function",
                "function": {
                    "name": block.name,
                    "arguments": json.dumps(block.input),
                },
            })

    finish_reason = "stop"
    if response.stop_reason == "max_tokens":
        finish_reason = "length"
    elif response.stop_reason == "tool_use":
        finish_reason = "tool_calls"

    message_data: dict = {"role": "assistant", "content": text_content or None}
    if tool_calls:
        message_data["tool_calls"] = tool_calls

    result = {
        "id": f"chatcmpl-{response.id}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model_name,
        "choices": [
            {
                "index": 0,
                "message": message_data,
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": response.usage.input_tokens,
            "completion_tokens": response.usage.output_tokens,
            "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
        },
    }

    return JSONResponse(result)


async def _stream_response(
    client: anthropic.Anthropic,
    kwargs: dict,
    model_name: str,
) -> AsyncGenerator[str, None]:
    """Genera eventi SSE compatibili con il formato OpenAI streaming."""
    response_id = f"chatcmpl-{int(time.time())}"

    # Primo chunk: ruolo
    first_chunk = {
        "id": response_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model_name,
        "choices": [
            {
                "index": 0,
                "delta": {"role": "assistant", "content": ""},
                "finish_reason": None,
            }
        ],
    }
    yield f"data: {json.dumps(first_chunk)}\n\n"

    try:
        with client.messages.stream(**kwargs) as stream:
            for text in stream.text_stream:
                chunk = {
                    "id": response_id,
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model_name,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": text},
                            "finish_reason": None,
                        }
                    ],
                }
                yield f"data: {json.dumps(chunk)}\n\n"

        # Chunk finale
        final_chunk = {
            "id": response_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model_name,
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop",
                }
            ],
        }
        yield f"data: {json.dumps(final_chunk)}\n\n"
        yield "data: [DONE]\n\n"

    except Exception as e:
        error_chunk = {
            "error": {"message": str(e), "type": "server_error"}
        }
        yield f"data: {json.dumps(error_chunk)}\n\n"
        yield "data: [DONE]\n\n"


# --- App Setup ---

routes = [
    Route("/", health),
    Route("/health", health),
    Route("/v1/models", list_models, methods=["GET"]),
    Route("/v1/chat/completions", chat_completions, methods=["POST"]),
]

app = Starlette(routes=routes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 9090))
    logger.info(f"Server OpenAI-compatible proxy in avvio su porta {port}")
    logger.info(f"Base URL: http://localhost:{port}/v1")
    logger.info(f"Modelli: {list(set(CLAUDE_MODELS.values()))}")
    uvicorn.run(app, host="0.0.0.0", port=port)
