"""
Ollama Provider
对接本地 Ollama 服务（gpt-oss:120b、gpt-oss:20b 等本地模型）
Ollama 支持 OpenAI 兼容接口，只需设置不同的 base_url
"""

import time
from typing import Callable
from openai import OpenAI

from src.providers.base import BaseLLMProvider, LLMResponse
from src.config import ProviderConfig

OLLAMA_DEFAULT_BASE_URL = "http://localhost:11434/v1"


class OllamaProvider(BaseLLMProvider):
    """本地 Ollama 模型 Provider"""

    def __init__(self, config: ProviderConfig):
        self.model_name = config.model
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        base_url = config.base_url or OLLAMA_DEFAULT_BASE_URL
        api_key = config.api_key if config.api_key else "ollama"
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        think_level: str | None = None,
        max_tokens: int | None = None,
        on_chunk: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        kwargs = dict(
            model=self.model_name,
            messages=messages,
            temperature=temperature if temperature is not None else self.temperature,
            max_tokens=max_tokens if max_tokens is not None else self.max_tokens,
        )

        # gpt-oss 专属：通过 extra_body 将 think 参数透传给 Ollama API
        if think_level is not None:
            kwargs["extra_body"] = {"think": True, "think_level": think_level}

        start = time.time()

        if on_chunk is not None:
            return self._stream(kwargs, on_chunk, start)

        # 非流式
        resp = self.client.chat.completions.create(**kwargs)
        latency_ms = int((time.time() - start) * 1000)
        msg = resp.choices[0].message
        usage = resp.usage or {}
        return LLMResponse(
            content=msg.content or "",
            input_tokens=getattr(usage, "prompt_tokens", 0),
            output_tokens=getattr(usage, "completion_tokens", 0),
            latency_ms=latency_ms,
            reasoning=getattr(msg, "reasoning", "") or "",
        )

    def _stream(
        self, kwargs: dict, on_chunk: Callable[[str], None], start: float
    ) -> LLMResponse:
        """流式请求：reasoning token 先到，content token 后到，分别回调"""
        kwargs["stream"] = True
        reasoning_parts: list[str] = []
        content_parts: list[str] = []
        input_tokens = 0
        output_tokens = 0
        reasoning_open = False  # 是否已打开 <think> 标记

        for chunk in self.client.chat.completions.create(**kwargs):
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta is None:
                continue

            r = getattr(delta, "reasoning", None) or ""
            c = delta.content or ""

            if r:
                if not reasoning_open:
                    on_chunk("<think>\n")
                    reasoning_open = True
                reasoning_parts.append(r)
                on_chunk(r)

            if c:
                if reasoning_open:
                    on_chunk("\n</think>\n")
                    reasoning_open = False
                content_parts.append(c)
                on_chunk(c)

            if getattr(chunk, "usage", None):
                input_tokens = getattr(chunk.usage, "prompt_tokens", 0)
                output_tokens = getattr(chunk.usage, "completion_tokens", 0)

        if reasoning_open:
            on_chunk("\n</think>\n")

        latency_ms = int((time.time() - start) * 1000)
        return LLMResponse(
            content="".join(content_parts),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            reasoning="".join(reasoning_parts),
        )
