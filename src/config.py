"""
配置读取模块
从 config.txt 解析所有配置项，返回结构化的配置对象
后续 Django 接入时只需替换本模块的读取来源即可
"""

import os
from dataclasses import dataclass, field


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
    temperature: float  # 生成温度，越低越稳定
    max_tokens: int     # 单次最大输出 token 数


@dataclass
class AgentConfig:
    """ReAct Agent 行为配置"""
    max_iterations: int     # 最大迭代轮次，超过则放弃
    sandbox_timeout: int    # 沙盒代码执行超时秒数
    log_dir: str            # 日志输出目录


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

def _parse_txt(path: str) -> dict[str, str]:
    """
    解析 key=value 格式的 txt 配置文件
    忽略以 # 开头的注释行和空行
    """
    result = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            # 跳过注释和空行
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, value = line.partition("=")
                result[key.strip()] = value.strip()
    return result


def load_config(config_path: str = None) -> AppConfig:
    """
    加载配置文件，返回 AppConfig 对象
    默认从项目根目录的 config.txt 读取
    """
    if config_path is None:
        # 自动定位到项目根目录的 config.txt
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        config_path = os.path.join(root, "config.txt")

    raw = _parse_txt(config_path)

    provider = ProviderConfig(
        type=raw.get("PROVIDER_TYPE", "ollama"),
        model=raw.get("PROVIDER_MODEL", "gpt-oss:120b"),
        base_url=raw.get("PROVIDER_BASE_URL", "http://localhost:11434/v1"),
        api_key=raw.get("PROVIDER_API_KEY", ""),
        temperature=float(raw.get("PROVIDER_TEMPERATURE", "0.2")),
        max_tokens=int(raw.get("PROVIDER_MAX_TOKENS", "4096")),
    )

    agent = AgentConfig(
        max_iterations=int(raw.get("REACT_MAX_ITERATIONS", "8")),
        sandbox_timeout=int(raw.get("SANDBOX_TIMEOUT", "10")),
        log_dir=raw.get("LOG_DIR", "logs"),
    )

    # PROBLEM_IDS 以逗号分隔，去除空格后转为列表
    ids_raw = raw.get("PROBLEM_IDS", "1")
    problem_ids = [pid.strip() for pid in ids_raw.split(",") if pid.strip()]

    problem = ProblemConfig(
        source=raw.get("PROBLEM_SOURCE", "leetcode"),
        problem_ids=problem_ids,
    )

    return AppConfig(provider=provider, agent=agent, problem=problem)
