"""
OpenRouter Provider
对接 OpenRouter 中转服务（可路由到任意主流 OSS 模型）
OpenRouter 完全兼容 OpenAI 接口，只需替换 base_url 和 api_key
"""

import time
from langchain_openai import ChatOpenAI

from src.providers.base import BaseLLMProvider, LLMResponse
from src.providers.openai_provider import _to_langchain_messages
from src.config import ProviderConfig

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider(BaseLLMProvider):
    """OpenRouter 中转 Provider"""

    def __init__(self, config: ProviderConfig):
        self.model_name = config.model
        base_url = config.base_url or OPENROUTER_BASE_URL

        self.llm = ChatOpenAI(
            model=config.model,
            base_url=base_url,
            api_key=config.api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )

    def chat(self, messages: list[dict]) -> LLMResponse:
        lc_messages = _to_langchain_messages(messages)

        start = time.time()
        response = self.llm.invoke(lc_messages)
        latency_ms = int((time.time() - start) * 1000)

        usage = response.usage_metadata or {}
        return LLMResponse(
            content=response.content,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            latency_ms=latency_ms,
        )
