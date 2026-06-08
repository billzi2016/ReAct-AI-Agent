"""
OpenAI Provider
对接官方 OpenAI API（gpt-4o、gpt-4o-mini 等）
使用 LangChain 的 ChatOpenAI 封装
"""

import time
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from src.providers.base import BaseLLMProvider, LLMResponse
from src.config import ProviderConfig


class OpenAIProvider(BaseLLMProvider):
    """OpenAI 官方 API Provider"""

    def __init__(self, config: ProviderConfig):
        self.model_name = config.model
        # 使用 LangChain 的 ChatOpenAI，默认指向 OpenAI 官方端点
        self.llm = ChatOpenAI(
            model=config.model,
            api_key=config.api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )

    def chat(self, messages: list[dict]) -> LLMResponse:
        # 将 dict 格式消息转换为 LangChain 消息对象
        lc_messages = _to_langchain_messages(messages)

        start = time.time()
        response = self.llm.invoke(lc_messages)
        latency_ms = int((time.time() - start) * 1000)

        # 提取 token 用量（LangChain 封装在 usage_metadata 中）
        usage = response.usage_metadata or {}
        return LLMResponse(
            content=response.content,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            latency_ms=latency_ms,
        )


# ────────────────────────────────────────────
# 通用工具函数：dict 消息 → LangChain 消息对象
# ────────────────────────────────────────────

def _to_langchain_messages(messages: list[dict]):
    """将标准 dict 格式消息列表转换为 LangChain 消息对象列表"""
    result = []
    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        if role == "system":
            result.append(SystemMessage(content=content))
        elif role == "user":
            result.append(HumanMessage(content=content))
        elif role == "assistant":
            result.append(AIMessage(content=content))
    return result
