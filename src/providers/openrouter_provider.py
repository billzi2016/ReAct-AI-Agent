"""
OpenRouter Provider
对接 OpenRouter 中转服务（可路由到任意主流 OSS 模型）
OpenRouter 完全兼容 OpenAI 接口，只需替换 base_url 和 api_key
"""

import time
from typing import Callable
from openai import OpenAI

from src.providers.base import BaseLLMProvider, LLMResponse
from src.config import ProviderConfig

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider(BaseLLMProvider):
    """OpenRouter 中转 Provider"""

    def __init__(self, config: ProviderConfig):
        self.model_name = config.model
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        base_url = config.base_url or OPENROUTER_BASE_URL
        self.client = OpenAI(base_url=base_url, api_key=config.api_key)

    def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        think_level: str | None = None,  # OpenRouter 不支持 think 参数，忽略
        max_tokens: int | None = None,
        on_chunk: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        kwargs = dict(
            model=self.model_name,
            messages=messages,
            temperature=temperature if temperature is not None else self.temperature,
            max_tokens=max_tokens if max_tokens is not None else self.max_tokens,
        )

        start = time.time()

        if on_chunk is not None:
            kwargs["stream"] = True
            kwargs["stream_options"] = {"include_usage": True}
            content_parts: list[str] = []
            input_tokens = 0
            output_tokens = 0
            for chunk in self.client.chat.completions.create(**kwargs):
                if chunk.choices and chunk.choices[0].delta.content:
                    delta = chunk.choices[0].delta.content
                    content_parts.append(delta)
                    on_chunk(delta)
                if getattr(chunk, "usage", None):
                    input_tokens = getattr(chunk.usage, "prompt_tokens", 0)
                    output_tokens = getattr(chunk.usage, "completion_tokens", 0)
            latency_ms = int((time.time() - start) * 1000)
            return LLMResponse(
                content="".join(content_parts),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
            )

        resp = self.client.chat.completions.create(**kwargs)
        latency_ms = int((time.time() - start) * 1000)
        usage = resp.usage or {}
        return LLMResponse(
            content=resp.choices[0].message.content or "",
            input_tokens=getattr(usage, "prompt_tokens", 0),
            output_tokens=getattr(usage, "completion_tokens", 0),
            latency_ms=latency_ms,
        )
