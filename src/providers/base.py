"""
LLM Provider 抽象基类
所有 Provider 实现都继承此类，保证上层调用接口统一
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class LLMResponse:
    """LLM 单次调用的完整响应"""
    content: str        # 模型返回的文本内容
    input_tokens: int   # 输入消耗的 token 数（部分 Provider 可能返回 0）
    output_tokens: int  # 输出消耗的 token 数
    latency_ms: int     # 从发起请求到收到完整响应的耗时（毫秒）


class BaseLLMProvider(ABC):
    """
    LLM Provider 抽象基类
    子类实现 chat() 方法，接收标准 OpenAI 格式的消息列表，返回 LLMResponse
    """

    @abstractmethod
    def chat(self, messages: list[dict]) -> LLMResponse:
        """
        发送对话请求
        :param messages: 消息列表，格式为 [{"role": "system"|"user"|"assistant", "content": "..."}]
        :return: LLMResponse 包含响应内容和 token 统计
        """
        pass
