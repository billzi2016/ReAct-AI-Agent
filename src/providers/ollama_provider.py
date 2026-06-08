"""
Ollama Provider
对接本地 Ollama 服务（gpt-oss:120b、gpt-oss:20b 等本地模型）
Ollama 支持 OpenAI 兼容接口，只需设置不同的 base_url
"""

import time
from langchain_openai import ChatOpenAI

from src.providers.base import BaseLLMProvider, LLMResponse
from src.providers.openai_provider import _to_langchain_messages
from src.config import ProviderConfig

# Ollama 的 OpenAI 兼容接口默认地址
OLLAMA_DEFAULT_BASE_URL = "http://localhost:11434/v1"


class OllamaProvider(BaseLLMProvider):
    """本地 Ollama 模型 Provider"""

    def __init__(self, config: ProviderConfig):
        self.model_name = config.model
        base_url = config.base_url or OLLAMA_DEFAULT_BASE_URL

        # Ollama 的 OpenAI 兼容接口要求 api_key 非空，但内容任意
        api_key = config.api_key if config.api_key else "ollama"

        # 复用 LangChain ChatOpenAI，指向本地 Ollama 端点
        self.llm = ChatOpenAI(
            model=config.model,
            base_url=base_url,
            api_key=api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )

    def chat(self, messages: list[dict]) -> LLMResponse:
        lc_messages = _to_langchain_messages(messages)

        start = time.time()
        response = self.llm.invoke(lc_messages)
        latency_ms = int((time.time() - start) * 1000)

        # Ollama 的 token 统计放在 usage_metadata 或 response_metadata 中
        usage = response.usage_metadata or {}
        # 部分 Ollama 版本将统计放在 response_metadata
        if not usage and hasattr(response, "response_metadata"):
            meta = response.response_metadata or {}
            usage = {
                "input_tokens": meta.get("prompt_eval_count", 0),
                "output_tokens": meta.get("eval_count", 0),
            }

        return LLMResponse(
            content=response.content,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            latency_ms=latency_ms,
        )
