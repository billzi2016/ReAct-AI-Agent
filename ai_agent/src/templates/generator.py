"""
Phase 1：测试用例生成器
调用 LLM 为题目生成 Python 测试框架代码
测试框架在 Phase 2 中固定不变，作为"验证工具"
"""

from typing import Callable

from src.parsers.models import Problem
from src.providers.base import BaseLLMProvider, LLMResponse
from src.templates.prompts import (
    PHASE1_SYSTEM,
    PHASE1_LEETCODE_USER,
    PHASE1_CODEFORCES_USER,
)


class TemplateGenerator:
    """
    测试框架生成器
    根据题目来源选择不同的 Prompt，调用 LLM 生成测试运行器代码
    """

    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    def generate(
        self,
        problem: Problem,
        on_chunk: Callable[[str], None] | None = None,
    ) -> tuple[str, str, LLMResponse]:
        """
        为题目生成测试框架代码，拆分为开放用例和隐藏用例两段
        :param problem: 题目对象
        :param on_chunk: 流式回调（None 则非流式）
        :return: (open_runner, hidden_runner, LLM 响应对象)
                 open_runner   — 样例用例，Phase 2 中展示给模型
                 hidden_runner — 边界用例，模型不可见，沙盒执行时拼接在后
        """
        messages = self._build_messages(problem)
        response = self.provider.chat(messages, think_level="high", on_chunk=on_chunk)

        code = _strip_code_fence(response.content)
        open_runner, hidden_runner = _split_runner(code)

        return open_runner, hidden_runner, response

    def _build_messages(self, problem: Problem) -> list[dict]:
        """根据题目来源构建 Phase 1 的消息列表"""
        if problem.source == "leetcode":
            user_content = PHASE1_LEETCODE_USER.format(
                problem_text=problem.to_prompt_string(),
                code_snippet=problem.code_snippet or "（无模板）",
            )
        else:
            user_content = PHASE1_CODEFORCES_USER.format(
                problem_text=problem.to_prompt_string(),
            )

        return [
            {"role": "system", "content": PHASE1_SYSTEM},
            {"role": "user",   "content": user_content},
        ]


# ────────────────────────────────────────────
# 工具函数
# ────────────────────────────────────────────

_HIDDEN_MARKER = "# ---HIDDEN---"


def _split_runner(code: str) -> tuple[str, str]:
    """
    按 # ---HIDDEN--- 分隔符拆分测试框架
    返回 (open_runner, hidden_runner)
    若 LLM 未输出分隔符，全部视为 open_runner
    """
    if _HIDDEN_MARKER in code:
        parts = code.split(_HIDDEN_MARKER, 1)
        return parts[0].rstrip(), parts[1].lstrip("\n")
    return code, ""


def _strip_code_fence(text: str) -> str:
    """
    去除 LLM 输出中的 Markdown 代码围栏
    ```python ... ``` 或 ``` ... ``` → 纯代码
    """
    text = text.strip()
    if text.startswith("```"):
        # 去掉第一行（```python 或 ```）
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        # 去掉最后的 ```
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()
