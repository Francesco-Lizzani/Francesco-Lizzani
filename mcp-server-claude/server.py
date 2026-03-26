"""
MCP Server - Claude Models for OpenAI Agent Builder

Espone tutti i modelli Claude tramite il protocollo MCP,
consentendo l'integrazione con OpenAI Agent Builder.

Supporta:
- Tutti i modelli Claude (Opus, Sonnet, Haiku)
- Chat completions (singole e streaming)
- Conversazioni multi-turno
- System prompts
- Temperature e parametri di generazione
- Vision (immagini inline)
"""

import os
import json
import base64
import logging
from typing import Any

from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import run_stdio
from mcp.types import Tool, TextContent
import anthropic

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mcp-claude")

CLAUDE_MODELS = {
    "claude-opus-4": {
        "id": "claude-opus-4-20250514",
        "name": "Claude Opus 4",
        "description": "Il modello più potente e capace. Ideale per ragionamento complesso, analisi approfondita, coding avanzato e task creativi.",
        "context_window": 200000,
        "max_output": 32000,
    },
    "claude-sonnet-4": {
        "id": "claude-sonnet-4-20250514",
        "name": "Claude Sonnet 4",
        "description": "Equilibrio ottimale tra potenza e velocità. Eccellente per la maggior parte dei task professionali.",
        "context_window": 200000,
        "max_output": 16000,
    },
    "claude-haiku-3.5": {
        "id": "claude-haiku-3-5-20241022",
        "name": "Claude Haiku 3.5",
        "description": "Il modello più veloce ed economico. Perfetto per task rapidi, classificazione e risposte brevi.",
        "context_window": 200000,
        "max_output": 8192,
    },
    "claude-opus-4.6": {
        "id": "claude-opus-4-6",
        "name": "Claude Opus 4.6",
        "description": "Ultima generazione Opus. Massime capacità di ragionamento, coding e analisi.",
        "context_window": 200000,
        "max_output": 32000,
    },
    "claude-sonnet-4.6": {
        "id": "claude-sonnet-4-6",
        "name": "Claude Sonnet 4.6",
        "description": "Ultima generazione Sonnet. Ottimo rapporto qualità-prezzo per task complessi.",
        "context_window": 200000,
        "max_output": 16000,
    },
    "claude-haiku-4.5": {
        "id": "claude-haiku-4-5-20251001",
        "name": "Claude Haiku 4.5",
        "description": "Ultima generazione Haiku. Veloce, economico e sorprendentemente capace.",
        "context_window": 200000,
        "max_output": 8192,
    },
}

server = Server("claude-mcp-server")


def get_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY non configurata. "
            "Impostala come variabile d'ambiente o nel file .env"
        )
    return anthropic.Anthropic(api_key=api_key)


def convert_messages(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """Converte messaggi dal formato OpenAI al formato Anthropic."""
    system_prompt = None
    anthropic_messages = []

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")

        if role == "system":
            system_prompt = content
            continue

        if role == "assistant":
            anthropic_role = "assistant"
        else:
            anthropic_role = "user"

        # Gestisci contenuto multimodale (immagini)
        if isinstance(content, list):
            anthropic_content = []
            for part in content:
                if part.get("type") == "text":
                    anthropic_content.append({
                        "type": "text",
                        "text": part["text"]
                    })
                elif part.get("type") == "image_url":
                    image_url = part.get("image_url", {}).get("url", "")
                    if image_url.startswith("data:"):
                        # Base64 inline image
                        media_type, b64_data = _parse_data_uri(image_url)
                        anthropic_content.append({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": b64_data,
                            }
                        })
                    else:
                        # URL image
                        anthropic_content.append({
                            "type": "image",
                            "source": {
                                "type": "url",
                                "url": image_url,
                            }
                        })
            anthropic_messages.append({
                "role": anthropic_role,
                "content": anthropic_content
            })
        else:
            anthropic_messages.append({
                "role": anthropic_role,
                "content": content
            })

    return system_prompt, anthropic_messages


def _parse_data_uri(data_uri: str) -> tuple[str, str]:
    """Estrae media type e dati base64 da un data URI."""
    header, data = data_uri.split(",", 1)
    media_type = header.split(";")[0].split(":")[1]
    return media_type, data


def format_response_openai(
    model: str,
    content: str,
    usage: dict | None = None,
    finish_reason: str = "stop",
) -> dict:
    """Formatta la risposta in formato OpenAI-compatible."""
    import time
    return {
        "id": f"chatcmpl-claude-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": finish_reason,
            }
        ],
        "usage": usage or {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }


@server.list_tools()
async def list_tools() -> list[Tool]:
    """Elenca tutti i tool disponibili."""
    return [
        Tool(
            name="list_models",
            description=(
                "Elenca tutti i modelli Claude disponibili con le loro "
                "caratteristiche (context window, max output, descrizione)."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="chat",
            description=(
                "Invia un messaggio a Claude e ricevi una risposta. "
                "Supporta conversazioni multi-turno, system prompts, "
                "immagini inline e tutti i modelli Claude. "
                "I messaggi seguono il formato OpenAI (role/content)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "model": {
                        "type": "string",
                        "description": (
                            "Modello Claude da usare. Valori: "
                            "claude-opus-4, claude-sonnet-4, claude-haiku-3.5, "
                            "claude-opus-4.6, claude-sonnet-4.6, claude-haiku-4.5"
                        ),
                        "default": "claude-sonnet-4",
                    },
                    "messages": {
                        "type": "array",
                        "description": (
                            "Array di messaggi in formato OpenAI. "
                            "Ogni messaggio ha 'role' (system/user/assistant) "
                            "e 'content' (stringa o array multimodale)."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "role": {
                                    "type": "string",
                                    "enum": ["system", "user", "assistant"],
                                },
                                "content": {
                                    "description": (
                                        "Testo del messaggio (stringa) o array di parti "
                                        "per contenuto multimodale [{type: 'text', text: '...'}, "
                                        "{type: 'image_url', image_url: {url: '...'}}]"
                                    ),
                                },
                            },
                            "required": ["role", "content"],
                        },
                    },
                    "temperature": {
                        "type": "number",
                        "description": "Temperatura di generazione (0.0-1.0). Default: 0.7",
                        "default": 0.7,
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "max_tokens": {
                        "type": "integer",
                        "description": "Numero massimo di token in output. Default: 4096",
                        "default": 4096,
                    },
                    "top_p": {
                        "type": "number",
                        "description": "Nucleus sampling (0.0-1.0). Default: 1.0",
                        "default": 1.0,
                    },
                    "stop_sequences": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Sequenze di stop opzionali.",
                    },
                },
                "required": ["messages"],
            },
        ),
        Tool(
            name="chat_stream",
            description=(
                "Come 'chat', ma restituisce la risposta completa indicando "
                "che supporta lo streaming. Utile per risposte lunghe."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "model": {
                        "type": "string",
                        "description": (
                            "Modello Claude da usare. Valori: "
                            "claude-opus-4, claude-sonnet-4, claude-haiku-3.5, "
                            "claude-opus-4.6, claude-sonnet-4.6, claude-haiku-4.5"
                        ),
                        "default": "claude-sonnet-4",
                    },
                    "messages": {
                        "type": "array",
                        "description": "Array di messaggi in formato OpenAI.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "role": {
                                    "type": "string",
                                    "enum": ["system", "user", "assistant"],
                                },
                                "content": {"description": "Contenuto del messaggio."},
                            },
                            "required": ["role", "content"],
                        },
                    },
                    "temperature": {
                        "type": "number",
                        "default": 0.7,
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "max_tokens": {
                        "type": "integer",
                        "default": 4096,
                    },
                },
                "required": ["messages"],
            },
        ),
        Tool(
            name="create_embedding_proxy",
            description=(
                "Nota: Claude non supporta embeddings nativi. "
                "Questo tool restituisce un messaggio informativo "
                "suggerendo alternative compatibili."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "input": {
                        "type": "string",
                        "description": "Testo per cui si vogliono gli embeddings.",
                    },
                },
                "required": ["input"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Gestisce le chiamate ai tool."""
    try:
        if name == "list_models":
            return _handle_list_models()
        elif name == "chat":
            return await _handle_chat(arguments)
        elif name == "chat_stream":
            return await _handle_chat(arguments, stream_mode=True)
        elif name == "create_embedding_proxy":
            return _handle_embedding_proxy(arguments)
        else:
            return [TextContent(
                type="text",
                text=json.dumps({"error": f"Tool sconosciuto: {name}"}, indent=2)
            )]
    except anthropic.AuthenticationError:
        return [TextContent(
            type="text",
            text=json.dumps({
                "error": "Autenticazione fallita",
                "message": "ANTHROPIC_API_KEY non valida. Verifica la chiave API.",
            }, indent=2)
        )]
    except anthropic.RateLimitError:
        return [TextContent(
            type="text",
            text=json.dumps({
                "error": "Rate limit raggiunto",
                "message": "Troppe richieste. Riprova tra qualche secondo.",
            }, indent=2)
        )]
    except Exception as e:
        logger.error(f"Errore nel tool {name}: {e}")
        return [TextContent(
            type="text",
            text=json.dumps({
                "error": str(e),
                "tool": name,
            }, indent=2)
        )]


def _handle_list_models() -> list[TextContent]:
    """Restituisce l'elenco dei modelli disponibili."""
    models_info = {
        "models": [
            {
                "id": info["id"],
                "name": info["name"],
                "description": info["description"],
                "context_window": info["context_window"],
                "max_output_tokens": info["max_output"],
                "openai_compatible_id": key,
            }
            for key, info in CLAUDE_MODELS.items()
        ],
        "default_model": "claude-sonnet-4",
        "note": (
            "Usa 'openai_compatible_id' come valore del parametro 'model' "
            "nei tool chat e chat_stream."
        ),
    }
    return [TextContent(type="text", text=json.dumps(models_info, indent=2))]


async def _handle_chat(
    arguments: dict[str, Any],
    stream_mode: bool = False,
) -> list[TextContent]:
    """Gestisce una richiesta di chat."""
    model_key = arguments.get("model", "claude-sonnet-4")
    messages = arguments.get("messages", [])
    temperature = arguments.get("temperature", 0.7)
    max_tokens = arguments.get("max_tokens", 4096)
    top_p = arguments.get("top_p", 1.0)
    stop_sequences = arguments.get("stop_sequences")

    if not messages:
        return [TextContent(
            type="text",
            text=json.dumps({"error": "Nessun messaggio fornito."}, indent=2)
        )]

    # Risolvi il model ID
    model_info = CLAUDE_MODELS.get(model_key)
    if not model_info:
        # Prova a usare il valore diretto come model ID
        model_id = model_key
    else:
        model_id = model_info["id"]

    # Converti messaggi
    system_prompt, anthropic_messages = convert_messages(messages)

    if not anthropic_messages:
        return [TextContent(
            type="text",
            text=json.dumps({
                "error": "Nessun messaggio utente/assistente trovato."
            }, indent=2)
        )]

    # Costruisci la richiesta
    client = get_client()
    kwargs: dict[str, Any] = {
        "model": model_id,
        "messages": anthropic_messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if top_p < 1.0:
        kwargs["top_p"] = top_p
    if system_prompt:
        kwargs["system"] = system_prompt
    if stop_sequences:
        kwargs["stop_sequences"] = stop_sequences

    if stream_mode:
        # Streaming: accumula il testo completo
        full_text = ""
        with client.messages.stream(**kwargs) as stream:
            for text in stream.text_stream:
                full_text += text
        usage_info = {
            "prompt_tokens": stream.response.usage.input_tokens if hasattr(stream, 'response') else 0,
            "completion_tokens": stream.response.usage.output_tokens if hasattr(stream, 'response') else 0,
            "total_tokens": (
                (stream.response.usage.input_tokens + stream.response.usage.output_tokens)
                if hasattr(stream, 'response') else 0
            ),
        }
        response_data = format_response_openai(
            model=model_id,
            content=full_text,
            usage=usage_info,
            finish_reason="stop",
        )
        response_data["stream_mode"] = True
    else:
        # Non-streaming
        response = client.messages.create(**kwargs)
        content_text = ""
        for block in response.content:
            if block.type == "text":
                content_text += block.text

        finish_reason = "stop"
        if response.stop_reason == "max_tokens":
            finish_reason = "length"
        elif response.stop_reason == "end_turn":
            finish_reason = "stop"

        usage_info = {
            "prompt_tokens": response.usage.input_tokens,
            "completion_tokens": response.usage.output_tokens,
            "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
        }
        response_data = format_response_openai(
            model=model_id,
            content=content_text,
            usage=usage_info,
            finish_reason=finish_reason,
        )

    return [TextContent(type="text", text=json.dumps(response_data, indent=2))]


def _handle_embedding_proxy(arguments: dict[str, Any]) -> list[TextContent]:
    """Informa che Claude non supporta embeddings nativi."""
    return [TextContent(
        type="text",
        text=json.dumps({
            "error": "Embeddings non supportati",
            "message": (
                "Claude non offre un endpoint embeddings nativo. "
                "Alternative consigliate: "
                "1) Voyage AI (partner Anthropic) - https://docs.voyageai.com "
                "2) OpenAI text-embedding-3-small/large "
                "3) Cohere embed-v3 "
                "4) Sentence-transformers (locale, gratuito)"
            ),
        }, indent=2)
    )]


async def main():
    """Avvia il server MCP via stdio."""
    logger.info("Avvio MCP Server Claude...")
    logger.info(f"Modelli disponibili: {list(CLAUDE_MODELS.keys())}")
    await run_stdio(server)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
