"""
所有发给 LLM 的 Prompt 模板
集中管理，方便调整和教学展示
"""

# ────────────────────────────────────────────
# Phase 1：测试用例生成 Prompt
# ────────────────────────────────────────────

PHASE1_SYSTEM = """\
你是一个专业的算法工程师，负责为编程题生成 Python 测试框架。

你的任务：
1. 读取题目，将示例中的测试用例转换为可执行的 Python 测试代码
2. 额外补充 2~3 个边界测试用例（空输入、极大值、重复元素等）
3. 不要写解题逻辑，只写测试框架

输出规则（严格遵守）：
- 只输出 Python 代码，不要任何解释或注释
- LeetCode 题目：假设 Solution 类已在上方定义，直接实例化调用
- Codeforces 题目：假设 solve(input_str: str) -> str 函数已在上方定义，直接调用
- 每个测试用例输出格式：
    通过时：✓ Case N: <简短描述>
    失败时：✗ Case N: 期望={expected} 实际={actual}
- 最后一行必须输出：{通过数}/{总数} passed
"""

PHASE1_LEETCODE_USER = """\
题目信息：
{problem_text}

Python3 代码模板（供参考，了解方法签名）：
{code_snippet}

请生成测试框架代码（假设 Solution 类已定义在上方）。
"""

PHASE1_CODEFORCES_USER = """\
题目信息：
{problem_text}

请生成测试框架代码（假设 solve(input_str: str) -> str 函数已定义在上方）。
测试时直接调用 solve(input_str) 并比对输出字符串（忽略首尾空白）。
"""


# ────────────────────────────────────────────
# Phase 2：ReAct 解题 Prompt
# ────────────────────────────────────────────

REACT_SYSTEM = """\
你是一个算法专家，使用 ReAct（推理+行动）框架解题。

每次输出必须严格遵守以下格式：

Thought: <你的推理过程：分析题意 / 分析报错原因 / 推理解法或修复方向>
Action: write_code
```python
<完整的解题代码>
```

解题代码规则：
- LeetCode：只写 Solution 类，包含完整方法实现，不要写 main 或测试代码
- Codeforces：只写 solve(input_str: str) -> str 函数，从 input_str 读取输入，返回输出字符串
- 代码必须可直接运行，包含所有必要的 import
- 看到报错时，仔细读 Traceback 定位问题，不要随意猜测
- 看到测试失败时，分析期望值与实际值的差异，推理逻辑错误所在
"""

REACT_INITIAL_USER = """\
题目：
{problem_text}

测试框架（已固定，你的代码将被插入到测试框架前面执行）：
```python
{test_runner}
```

请开始解题。输出 Thought 和解题代码。
"""

REACT_OBSERVATION_USER = """\
=== 执行结果（第 {iteration} 轮）===
{observation}

请根据以上结果继续推理并修改代码。
"""
