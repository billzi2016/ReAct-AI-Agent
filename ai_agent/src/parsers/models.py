"""
题目数据模型
定义统一的 Problem 数据类，屏蔽 LeetCode 和 Codeforces 的格式差异
"""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Example:
    """单个示例测试用例"""
    input: str   # 输入内容（字符串形式）
    output: str  # 期望输出（字符串形式）


@dataclass
class Problem:
    """
    统一题目数据类
    兼容 LeetCode 和 Codeforces 两种来源
    """
    source: Literal["leetcode", "codeforces"]  # 题目来源
    problem_id: str      # 题目唯一标识（LeetCode 用 frontend_id，CF 用 852/A）
    title: str           # 题目标题
    difficulty: str      # 难度（LeetCode: Easy/Medium/Hard；CF: rating 数字字符串）
    description: str     # 题目描述正文
    examples: list[Example]  # 示例测试用例列表
    tags: list[str]      # 算法标签列表

    # LeetCode 专有字段
    code_snippet: str | None = None  # Python3 class 代码模板（直接从 JSON 取）
    constraints: str | None = None   # 约束条件描述

    # Codeforces 专有字段
    input_format: str | None = None   # 输入格式说明
    output_format: str | None = None  # 输出格式说明
    note: str | None = None           # 补充说明

    def to_prompt_string(self) -> str:
        """
        将题目转换为适合发给 LLM 的完整字符串
        保留所有必要信息，格式清晰易读
        """
        if self.source == "leetcode":
            return self._leetcode_prompt()
        else:
            return self._codeforces_prompt()

    def _leetcode_prompt(self) -> str:
        lines = [
            f"【LeetCode #{self.problem_id}】{self.title} ({self.difficulty})",
            f"标签：{', '.join(self.tags) if self.tags else '无'}",
            "",
            "题目描述：",
            self.description or "（无描述）",
        ]

        if self.examples:
            lines.append("")
            lines.append("示例：")
            for i, ex in enumerate(self.examples, 1):
                lines.append(f"示例 {i}：")
                lines.append(f"  Input:  {ex.input}")
                lines.append(f"  Output: {ex.output}")

        if self.constraints:
            lines.append("")
            lines.append("约束条件：")
            lines.append(self.constraints)

        return "\n".join(lines)

    def _codeforces_prompt(self) -> str:
        lines = [
            f"【Codeforces {self.problem_id}】{self.title} (Rating: {self.difficulty})",
            f"标签：{', '.join(self.tags) if self.tags else '无'}",
            "",
            "题目描述：",
            self.description or "（无描述）",
        ]

        if self.input_format:
            lines.append("")
            lines.append("输入格式：")
            lines.append(self.input_format)

        if self.output_format:
            lines.append("")
            lines.append("输出格式：")
            lines.append(self.output_format)

        if self.examples:
            lines.append("")
            lines.append("示例：")
            for i, ex in enumerate(self.examples, 1):
                lines.append(f"示例 {i}：")
                lines.append(f"  Input:\n{self._indent(ex.input)}")
                lines.append(f"  Output:\n{self._indent(ex.output)}")

        if self.note:
            lines.append("")
            lines.append("说明：")
            lines.append(self.note)

        return "\n".join(lines)

    @staticmethod
    def _indent(text: str, prefix: str = "    ") -> str:
        """给多行文本每行加缩进"""
        return "\n".join(prefix + line for line in text.splitlines())
