"""
配置读取模块
从项目根目录的 .env 文件加载配置，返回结构化的配置对象
使用 python-dotenv 读取，后续 Django 接入时只需替换本模块的读取来源即可
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv


# ────────────────────────────────────────────
# 配置数据类定义
# ────────────────────────────────────────────

@dataclass
class ProviderConfig:
    """LLM Provider 相关配置"""
    type: str           # 供应商类型：ollama | openai | openrouter | custom
    model: str          # 模型名称，如 gpt-oss:120b
    base_url: str       # API 基础地址
    api_key: str        # API 密钥（Ollama 本地可留空）
    temperature: float   # 生成温度，越低越稳定
    max_tokens: int      # 单次最大输出 token 数
    context_window: int  # 模型上下文窗口总大小（token 数）


@dataclass
class AgentConfig:
    """ReAct Agent 行为配置"""
    max_iterations: int  # 最大迭代轮次，超过则放弃
    sandbox_timeout: int # 沙盒代码执行超时秒数
    log_dir: str         # 日志输出目录
    max_output: int      # 每次 LLM 调用最大输出 token（同时作为 trim 预算）


@dataclass
class ProblemConfig:
    """题目选择配置"""
    source: str             # 题目来源：leetcode | codeforces
    problem_ids: list[str]  # 题目 ID 列表


@dataclass
class AppConfig:
    """应用全局配置（组合所有子配置）"""
    provider: ProviderConfig
    agent: AgentConfig
    problem: ProblemConfig


# ────────────────────────────────────────────
# 配置读取函数
# ────────────────────────────────────────────

def load_config(env_path: str = None) -> AppConfig:
    """
    从 .env 文件加载配置，返回 AppConfig 对象
    优先级：env_path 参数 > 项目根目录 .env > 系统环境变量
    """
    if env_path is None:
        # 自动定位到项目根目录的 .env
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env_path = os.path.join(root, ".env")

    # 加载 .env 文件（override=False：不覆盖已有的系统环境变量）
    load_dotenv(env_path, override=False)

    provider = ProviderConfig(
        type=os.getenv("PROVIDER_TYPE", "ollama"),
        model=os.getenv("PROVIDER_MODEL", "gpt-oss:120b"),
        base_url=os.getenv("PROVIDER_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.getenv("PROVIDER_API_KEY", ""),
        temperature=float(os.getenv("PROVIDER_TEMPERATURE", "0.2")),
        max_tokens=int(os.getenv("REACT_MAX_OUTPUT", "32768")),
        context_window=int(os.getenv("PROVIDER_CONTEXT_WINDOW", "128000")),
    )

    agent = AgentConfig(
        max_iterations=int(os.getenv("REACT_MAX_ITERATIONS", "8")),
        sandbox_timeout=int(os.getenv("SANDBOX_TIMEOUT", "10")),
        log_dir=os.getenv("LOG_DIR", "logs"),
        max_output=int(os.getenv("REACT_MAX_OUTPUT", "32768")),
    )

    # PROBLEM_IDS 以逗号分隔，去除空格后转为列表
    ids_raw = os.getenv("PROBLEM_IDS", "1")
    problem_ids = [pid.strip() for pid in ids_raw.split(",") if pid.strip()]

    problem = ProblemConfig(
        source=os.getenv("PROBLEM_SOURCE", "leetcode"),
        problem_ids=problem_ids,
    )

    return AppConfig(provider=provider, agent=agent, problem=problem)
