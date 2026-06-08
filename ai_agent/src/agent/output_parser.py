"""
ReAct 输出解析器
从 LLM 响应文本中提取 Thought 和 Python 代码块
"""

import re


class ReActOutputParser:
    """
    解析 LLM 按 ReAct 格式输出的文本
    期望格式：
        Thought: <推理文本>
        Action: write_code
        ```python
        <代码>
        ```
    """

    def parse(self, text: str) -> tuple[str, str]:
        """
        解析 LLM 输出
        :param text: LLM 返回的原始文本
        :return: (thought, code)，若解析失败则对应字段为空字符串
        """
        thought = self._extract_thought(text)
        code = self._extract_code(text)
        return thought, code

    def has_code(self, text: str) -> bool:
        """判断 LLM 输出中是否包含代码块"""
        return bool(self._extract_code(text))

    # ── 内部方法 ─────────────────────────────────────────────────

    @staticmethod
    def _extract_thought(text: str) -> str:
        """提取 Thought: 后面的推理文本（到 Action: 行之前）"""
        match = re.search(r"Thought:\s*(.*?)(?=\nAction:|\Z)", text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return ""

    @staticmethod
    def _extract_code(text: str) -> str:
        """
        提取 ```python ... ``` 代码块
        若有多个代码块，取最后一个（通常是最新修改的版本）
        """
        # 匹配 ```python 或 ``` 包裹的代码块
        pattern = r"```(?:python)?\s*\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL)
        if matches:
            return matches[-1].strip()
        return ""
