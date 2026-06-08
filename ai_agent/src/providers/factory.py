"""
Provider 工厂
根据 config.txt 中的 PROVIDER_TYPE 创建对应的 LLM Provider 实例
新增 Provider 只需在此注册，上层代码无需修改
"""

from src.config import ProviderConfig
from src.providers.base import BaseLLMProvider


def create_provider(config: ProviderConfig) -> BaseLLMProvider:
    """
    根据配置创建 LLM Provider 实例
    :param config: ProviderConfig 对象
    :return: BaseLLMProvider 子类实例
    """
    from src.providers.openai_provider import OpenAIProvider
    from src.providers.ollama_provider import OllamaProvider
    from src.providers.openrouter_provider import OpenRouterProvider

    provider_type = config.type.lower()

    if provider_type == "openai":
        return OpenAIProvider(config)

    elif provider_type == "ollama":
        return OllamaProvider(config)

    elif provider_type == "openrouter":
        return OpenRouterProvider(config)

    elif provider_type == "custom":
        # custom 类型：使用 Ollama Provider 的逻辑（OpenAI 兼容接口）
        # 只需在 config.txt 中配置 base_url 和 api_key 即可
        return OllamaProvider(config)

    else:
        raise ValueError(
            f"不支持的 Provider 类型：{provider_type}，"
            f"可选值：openai | ollama | openrouter | custom"
        )
