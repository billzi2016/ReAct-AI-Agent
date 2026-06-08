"""
LeetCode 题目解析器
从 problems/leetcode_problems.json 中读取题目，转换为统一 Problem 对象
"""

import json
import os
import re
from src.parsers.models import Problem, Example


# JSON 文件相对项目根目录的路径
_PROBLEMS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "problems",
    "leetcode_problems.json",
)

# 模块级缓存，避免重复读取大文件
_cache: dict[str, dict] | None = None


def _load_data() -> dict[str, dict]:
    """加载 JSON 并以 frontend_id 为 key 建立索引，结果缓存到模块变量"""
    global _cache
    if _cache is not None:
        return _cache

    with open(_PROBLEMS_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)

    questions = raw.get("questions", [])
    # 以 frontend_id（题号字符串）为 key，方便按题号查找
    _cache = {str(q["frontend_id"]): q for q in questions}
    return _cache


def parse(problem_id: str) -> Problem:
    """
    按 frontend_id（题号）解析一道 LeetCode 题目
    :param problem_id: 题目编号字符串，如 "1"、"42"
    :return: Problem 对象
    :raises KeyError: 题目不存在时抛出
    """
    data = _load_data()
    if problem_id not in data:
        raise KeyError(f"LeetCode 题目 #{problem_id} 不存在于本地数据集")

    q = data[problem_id]

    # ── 解析示例 ──────────────────────────────────────────────────
    examples = _parse_examples(q.get("examples", []))

    # ── 提取 Python3 代码模板 ──────────────────────────────────────
    # code_snippets 是各语言的模板列表，找 Python3 那一项
    code_snippet = _extract_python_snippet(q.get("code_snippets", []))

    # ── 标签列表 ──────────────────────────────────────────────────
    topics = q.get("topics", [])
    if isinstance(topics, list):
        tags = [t if isinstance(t, str) else t.get("name", "") for t in topics]
    else:
        tags = []

    # ── 约束条件 ──────────────────────────────────────────────────
    constraints_raw = q.get("constraints", "")
    if isinstance(constraints_raw, list):
        constraints = "\n".join(str(c) for c in constraints_raw)
    else:
        constraints = str(constraints_raw) if constraints_raw else None

    return Problem(
        source="leetcode",
        problem_id=str(q.get("frontend_id", problem_id)),
        title=q.get("title", ""),
        difficulty=q.get("difficulty", "Unknown"),
        description=q.get("description", ""),
        examples=examples,
        tags=[t for t in tags if t],
        code_snippet=code_snippet,
        constraints=constraints,
    )


def list_by_difficulty(difficulty: str, limit: int = 10) -> list[Problem]:
    """
    按难度筛选题目
    :param difficulty: "Easy" | "Medium" | "Hard"
    :param limit: 最多返回数量
    """
    data = _load_data()
    results = []
    for q in data.values():
        if q.get("difficulty", "").lower() == difficulty.lower():
            results.append(parse(str(q["frontend_id"])))
            if len(results) >= limit:
                break
    return results


# ────────────────────────────────────────────
# 内部辅助函数
# ────────────────────────────────────────────


def _parse_examples(raw: list | None) -> list[Example]:
    """将原始 examples 字段转换为 Example 列表"""
    if not raw:
        return []
    result = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        # 优先取直接字段（少数题目有）
        if item.get("input") or item.get("output"):
            result.append(
                Example(
                    input=str(item.get("input", "")),
                    output=str(item.get("output", "")),
                )
            )
            continue
        # 多数题目只有 example_text，格式为：
        # "Input: xxx\r\nOutput: yyy\r\nExplanation: ..."
        text = item.get("example_text", "")
        if text:
            inp = _extract_field(text, "Input")
            out = _extract_field(text, "Output")
            if inp or out:
                result.append(Example(input=inp, output=out))
    return result


def _extract_field(text: str, field: str) -> str:
    """
    从 example_text 中提取 Input / Output 的值，兼容两种格式：
      格式 A（带冒号）：'Input: stones = [-1,2,-3,4,-5]\\nOutput: 5'
      格式 B（换行）：  'Input\\n[...]\\nOutput\\n[...]'
    """
    # 格式 A：Input: value（到下一个 Input/Output/Explanation 或结尾）
    m = re.search(
        rf"{field}:\s*(.*?)(?=\r?\n(?:Input|Output|Explanation|Note):|$)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    # 格式 B：Input 单独一行，值在下一行到 Output/Explanation 之前
    m = re.search(
        rf"^{field}\s*\r?\n(.*?)(?=^(?:Input|Output|Explanation|Note)\s*\r?\n|$)",
        text,
        re.DOTALL | re.IGNORECASE | re.MULTILINE,
    )
    if m:
        return m.group(1).strip()
    return ""


def _extract_python_snippet(snippets) -> str | None:
    """
    从 code_snippets 中提取 Python3 的代码模板
    数据集中 code_snippets 为 dict（key=语言名），如 {"python3": "class Solution:..."}
    """
    if not snippets:
        return None
    # dict 格式：{"python3": "...", "cpp": "..."}
    if isinstance(snippets, dict):
        return snippets.get("python3") or snippets.get("python")
    # list 格式（备用）：[{"langSlug": "python3", "code": "..."}]
    for snippet in snippets:
        if isinstance(snippet, dict):
            lang = snippet.get("langSlug", "") or snippet.get("lang", "")
            if lang.lower() in ("python3", "python"):
                return snippet.get("code")
    return None
