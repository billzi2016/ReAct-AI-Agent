"""
LLM Provider 抽象基类
所有 Provider 实现都继承此类，保证上层调用接口统一
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class LLMResponse:
    """LLM 单次调用的完整响应"""
    content: str        # 模型最终回答（不含思考过程）
    input_tokens: int   # 输入消耗的 token 数（部分 Provider 可能返回 0）
    output_tokens: int  # 输出消耗的 token 数
    latency_ms: int     # 从发起请求到收到完整响应的耗时（毫秒）
    reasoning: str = field(default="")  # 模型思考过程（gpt-oss reasoning 字段）


class BaseLLMProvider(ABC):
    """
    LLM Provider 抽象基类
    子类实现 chat() 方法，接收标准 OpenAI 格式的消息列表，返回 LLMResponse
    """

    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        think_level: str | None = None,
        max_tokens: int | None = None,
        on_chunk: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        """
        发送对话请求
        :param messages: 消息列表，格式为 [{"role": "system"|"user"|"assistant", "content": "..."}]
        :param temperature: 覆盖默认温度（None 则使用配置值）
        :param think_level: 思考强度（仅 gpt-oss 支持）: "low" | "medium" | "high"
                            None 表示不传该参数，模型使用默认值（medium）
        :param on_chunk: 流式回调，每收到一个文本片段即调用（reasoning 和 content 都会触发）
                         None 则使用非流式请求
        :return: LLMResponse，content 为最终回答，reasoning 为思考过程
        """
        pass
