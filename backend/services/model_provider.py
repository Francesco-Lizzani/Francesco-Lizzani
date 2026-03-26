"""Unified model provider for Claude and OpenAI APIs.

Supports calling both Anthropic Claude models and OpenAI models
with a consistent interface, including vision capabilities.
"""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class ModelProvider(str, Enum):
    CLAUDE = "claude"
    OPENAI = "openai"


class ModelID(str, Enum):
    # Claude models
    CLAUDE_OPUS = "claude-opus-4-20250514"
    CLAUDE_SONNET = "claude-sonnet-4-20250514"
    # OpenAI models
    GPT_4O = "gpt-4o"
    GPT_O3 = "o3"
    GPT_4_1 = "gpt-4.1"


PROVIDER_MAP = {
    ModelID.CLAUDE_OPUS: ModelProvider.CLAUDE,
    ModelID.CLAUDE_SONNET: ModelProvider.CLAUDE,
    ModelID.GPT_4O: ModelProvider.OPENAI,
    ModelID.GPT_O3: ModelProvider.OPENAI,
    ModelID.GPT_4_1: ModelProvider.OPENAI,
}

MODEL_LABELS = {
    ModelID.CLAUDE_OPUS: "Claude Opus 4",
    ModelID.CLAUDE_SONNET: "Claude Sonnet 4",
    ModelID.GPT_4O: "GPT-4o",
    ModelID.GPT_O3: "o3",
    ModelID.GPT_4_1: "GPT-4.1",
}


@dataclass
class ImageAttachment:
    """An image to include in the prompt (for vision-capable models)."""
    data: bytes
    media_type: str  # e.g. "image/jpeg", "image/png"
    filename: str = ""


@dataclass
class ModelResponse:
    """Unified response from any model."""
    text: str
    model_used: str
    input_tokens: int = 0
    output_tokens: int = 0


def _get_claude_client():
    from anthropic import Anthropic
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY non configurata.")
    return Anthropic(api_key=api_key)


def _get_openai_client():
    from openai import OpenAI
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise ValueError("OPENAI_API_KEY non configurata.")
    return OpenAI(api_key=api_key)


def _call_claude(
    model_id: str,
    system_prompt: str,
    user_message: str,
    images: list[ImageAttachment] | None = None,
    max_tokens: int = 16384,
    temperature: float = 0.2,
) -> ModelResponse:
    """Call Anthropic Claude API."""
    client = _get_claude_client()

    # Build content blocks
    content = []

    # Add images if present (Claude vision)
    if images:
        for img in images:
            b64 = base64.b64encode(img.data).decode("utf-8")
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": img.media_type,
                    "data": b64,
                },
            })

    content.append({"type": "text", "text": user_message})

    response = client.messages.create(
        model=model_id,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": content}],
        temperature=temperature,
    )

    return ModelResponse(
        text=response.content[0].text,
        model_used=model_id,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def _call_openai(
    model_id: str,
    system_prompt: str,
    user_message: str,
    images: list[ImageAttachment] | None = None,
    max_tokens: int = 16384,
    temperature: float = 0.2,
) -> ModelResponse:
    """Call OpenAI API."""
    client = _get_openai_client()

    messages = [{"role": "system", "content": system_prompt}]

    # Build user content
    if images:
        content = []
        for img in images:
            b64 = base64.b64encode(img.data).decode("utf-8")
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{img.media_type};base64,{b64}",
                    "detail": "high",
                },
            })
        content.append({"type": "text", "text": user_message})
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": user_message})

    kwargs = {
        "model": model_id,
        "messages": messages,
    }

    # o3 uses reasoning_effort instead of temperature
    if model_id == ModelID.GPT_O3:
        kwargs["reasoning_effort"] = "high"
    else:
        kwargs["temperature"] = temperature
        kwargs["max_tokens"] = max_tokens

    response = client.chat.completions.create(**kwargs)

    return ModelResponse(
        text=response.choices[0].message.content or "",
        model_used=model_id,
        input_tokens=response.usage.prompt_tokens if response.usage else 0,
        output_tokens=response.usage.completion_tokens if response.usage else 0,
    )


def call_model(
    model_id: str | ModelID,
    system_prompt: str,
    user_message: str,
    images: list[ImageAttachment] | None = None,
    max_tokens: int = 16384,
    temperature: float = 0.2,
) -> ModelResponse:
    """Call any supported model through a unified interface.

    Args:
        model_id: The model identifier (e.g. "claude-opus-4-20250514", "gpt-4o")
        system_prompt: System-level instructions
        user_message: The user prompt
        images: Optional list of image attachments for vision
        max_tokens: Maximum output tokens
        temperature: Sampling temperature (ignored for o3)

    Returns:
        ModelResponse with the generated text and usage info
    """
    if isinstance(model_id, ModelID):
        model_str = model_id.value
    else:
        model_str = model_id

    # Determine provider
    provider = None
    for mid, prov in PROVIDER_MAP.items():
        if mid.value == model_str:
            provider = prov
            break

    if provider is None:
        # Try to infer from prefix
        if model_str.startswith("claude"):
            provider = ModelProvider.CLAUDE
        elif model_str.startswith(("gpt", "o1", "o3", "o4")):
            provider = ModelProvider.OPENAI
        else:
            raise ValueError(f"Modello non supportato: {model_str}")

    logger.info("Calling model %s (provider: %s)", model_str, provider.value)

    if provider == ModelProvider.CLAUDE:
        return _call_claude(
            model_str, system_prompt, user_message,
            images=images, max_tokens=max_tokens, temperature=temperature,
        )
    else:
        return _call_openai(
            model_str, system_prompt, user_message,
            images=images, max_tokens=max_tokens, temperature=temperature,
        )


def get_available_models() -> list[dict]:
    """Return list of available models with metadata."""
    models = []
    for mid in ModelID:
        provider = PROVIDER_MAP[mid]
        # Check if API key is configured
        if provider == ModelProvider.CLAUDE:
            available = bool(os.environ.get("ANTHROPIC_API_KEY"))
        else:
            available = bool(os.environ.get("OPENAI_API_KEY"))

        models.append({
            "id": mid.value,
            "label": MODEL_LABELS[mid],
            "provider": provider.value,
            "available": available,
        })
    return models
