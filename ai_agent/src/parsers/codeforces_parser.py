"""
Codeforces 题目解析器
从 problems/codeforces_problems.json 中读取题目，转换为统一 Problem 对象
"""

import json
import os
import random
from src.parsers.models import Problem, Example


_PROBLEMS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "problems",
    "codeforces_problems.json",
)

# 模块级缓存，避免重复读取
_cache: dict[str, dict] | None = None


def _load_data() -> dict[str, dict]:
    """加载 JSON 并以 id 字段为 key 建立索引"""
    global _cache
    if _cache is not None:
        return _cache

    with open(_PROBLEMS_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)

    problems = raw.get("problems", [])
    # id 字段格式如 "852/A"，直接作为 key
    _cache = {str(p["id"]): p for p in problems if p.get("id")}
    return _cache


def parse(problem_id: str) -> Problem:
    """
    按 id 解析一道 Codeforces 题目
    :param problem_id: 题目 ID，如 "852/A"
    :return: Problem 对象
    :raises KeyError: 题目不存在时抛出
    """
    data = _load_data()
    if problem_id not in data:
        raise KeyError(f"Codeforces 题目 {problem_id} 不存在于本地数据集")

    p = data[problem_id]

    # ── 解析示例 ──────────────────────────────────────────────────
    examples = _parse_examples(p.get("examples"))

    # ── 难度：rating 转字符串，None 则标为 "Unrated" ────────────────
    rating = p.get("rating")
    difficulty = str(int(rating)) if rating else "Unrated"

    # ── 标签列表 ──────────────────────────────────────────────────
    tags_raw = p.get("tags", [])
    tags = [str(t) for t in tags_raw] if tags_raw else []

    return Problem(
        source="codeforces",
        problem_id=str(p.get("id", problem_id)),
        title=p.get("title", ""),
        difficulty=difficulty,
        description=p.get("description") or "",
        examples=examples,
        tags=tags,
        input_format=p.get("input_format"),
        output_format=p.get("output_format"),
        note=p.get("note"),
    )


def list_random(limit: int = 10) -> list[Problem]:
    """随机返回指定数量的题目（用于测试）"""
    data = _load_data()
    keys = random.sample(list(data.keys()), min(limit, len(data)))
    return [parse(k) for k in keys]


def list_by_rating_range(min_r: int, max_r: int, limit: int = 10) -> list[Problem]:
    """按难度区间筛选题目"""
    data = _load_data()
    results = []
    for p in data.values():
        r = p.get("rating")
        if r and min_r <= r <= max_r:
            results.append(parse(str(p["id"])))
            if len(results) >= limit:
                break
    return results


# ────────────────────────────────────────────
# 内部辅助函数
# ────────────────────────────────────────────


def _parse_examples(raw) -> list[Example]:
    """
    将原始 examples 字段转换为 Example 列表
    CF examples 格式：[{"input": "...", "output": "..."}]
    """
    if not raw:
        return []
    result = []
    for item in raw:
        if isinstance(item, dict):
            inp = str(item.get("input", "")).strip()
            out = str(item.get("output", "")).strip()
            result.append(Example(input=inp, output=out))
    return result
