"""
工具函数单元测试
覆盖：context_manager (trim/count)、output_parser、observation 格式化
不需要 LLM 或 Docker
"""

import sys
import os
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from src.utils.context_manager import count_tokens, count_messages_tokens, trim_messages
from src.agent.output_parser import ReActOutputParser
from src.agent.react_agent import _format_observation, _number_code, _HEADER_LINE_COUNT
from src.sandbox.models import ExecutionResult


# ─────────────────────────────────────────────────────────
# context_manager
# ─────────────────────────────────────────────────────────


class TestCountTokens(unittest.TestCase):

    def test_empty_string(self):
        self.assertEqual(count_tokens(""), 0)

    def test_nonempty_returns_positive(self):
        self.assertGreater(count_tokens("hello world"), 0)

    def test_longer_text_more_tokens(self):
        self.assertGreater(count_tokens("a" * 100), count_tokens("a" * 10))

    def test_messages_overhead(self):
        """消息列表 token 数 > 单纯内容 token 数（有 role 和结构开销）"""
        msgs = [{"role": "user", "content": "hello"}]
        self.assertGreater(count_messages_tokens(msgs), count_tokens("hello"))


class TestTrimMessages(unittest.TestCase):

    def _make_msgs(self, n_iterations: int) -> list[dict]:
        """生成 2 + n_iterations*2 条消息（system + user + n轮 assistant/user 对）"""
        msgs = [
            {"role": "system", "content": "You are an expert."},
            {"role": "user", "content": "Solve this problem: " + "x" * 500},
        ]
        for i in range(n_iterations):
            msgs.append(
                {
                    "role": "assistant",
                    "content": f"Thought: iter {i}\n```python\npass\n```",
                }
            )
            msgs.append({"role": "user", "content": f"Observation {i}: 1/3 passed"})
        return msgs

    def test_no_trim_when_within_budget(self):
        """未超出预算时原样返回"""
        msgs = self._make_msgs(2)
        result = trim_messages(msgs, context_window=131072, max_output_tokens=16384)
        self.assertEqual(result, msgs)

    def test_always_keeps_first_two(self):
        """system 和初始 user 永远保留"""
        msgs = self._make_msgs(10)
        # 极小窗口，强制裁剪
        result = trim_messages(msgs, context_window=400, max_output_tokens=100)
        self.assertEqual(result[0], msgs[0])
        self.assertEqual(result[1], msgs[1])

    def test_length_decreases_when_over_budget(self):
        """超出预算后消息数量减少（所有消息 ~385 token，预算设 300 确保必然超出）"""
        msgs = self._make_msgs(10)
        result = trim_messages(msgs, context_window=400, max_output_tokens=100)
        self.assertLess(len(result), len(msgs))

    def test_keeps_at_least_min_pairs(self):
        """至少保留最近 2 轮（4 条），加上固定的 2 条 = 6 条"""
        msgs = self._make_msgs(10)
        result = trim_messages(msgs, context_window=400, max_output_tokens=100)
        self.assertGreaterEqual(len(result), 6)  # 2 固定 + 2对*2

    def test_result_always_even_plus_two(self):
        """裁剪后消息数量始终为 2 + 偶数（成对裁剪）"""
        msgs = self._make_msgs(8)
        result = trim_messages(msgs, context_window=3000, max_output_tokens=1000)
        self.assertEqual((len(result) - 2) % 2, 0)


# ─────────────────────────────────────────────────────────
# output_parser
# ─────────────────────────────────────────────────────────


class TestReActOutputParser(unittest.TestCase):

    def setUp(self):
        self.parser = ReActOutputParser()

    def test_parse_standard_format(self):
        """标准 ReAct 格式正确解析"""
        text = (
            "Thought: 使用哈希表，O(n) 复杂度\n"
            "Action: write_code\n"
            "```python\n"
            "class Solution:\n"
            "    def twoSum(self, nums, target):\n"
            "        seen = {}\n"
            "        for i, v in enumerate(nums):\n"
            "            if target - v in seen:\n"
            "                return [seen[target - v], i]\n"
            "            seen[v] = i\n"
            "```"
        )
        thought, code = self.parser.parse(text)
        self.assertIn("哈希表", thought)
        self.assertIn("class Solution", code)
        self.assertIn("def twoSum", code)

    def test_no_code_block_returns_empty(self):
        thought, code = self.parser.parse("Thought: thinking...\nAction: write_code")
        self.assertEqual(code, "")

    def test_no_thought_returns_empty_thought(self):
        text = "```python\nprint('hi')\n```"
        thought, code = self.parser.parse(text)
        self.assertEqual(thought, "")
        self.assertIn("print", code)

    def test_multiple_code_blocks_takes_last(self):
        """多个代码块时取最后一个（最新版本）"""
        text = (
            "Thought: first try\n```python\npass\n```\n"
            "Thought: second try\n```python\nreturn 42\n```"
        )
        _, code = self.parser.parse(text)
        self.assertIn("return 42", code)
        self.assertNotIn("pass", code)

    def test_has_code_true(self):
        self.assertTrue(self.parser.has_code("```python\npass\n```"))

    def test_has_code_false(self):
        self.assertFalse(self.parser.has_code("no code here"))

    def test_code_stripped_of_whitespace(self):
        text = "```python\n\n  class Solution:\n      pass\n\n```"
        _, code = self.parser.parse(text)
        self.assertFalse(code.startswith("\n"))
        self.assertFalse(code.endswith("\n"))


# ─────────────────────────────────────────────────────────
# observation 格式化 & 行号
# ─────────────────────────────────────────────────────────


def _make_result(stdout="", stderr="", exit_code=0, timed_out=False) -> ExecutionResult:
    return ExecutionResult(
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        timed_out=timed_out,
        execution_ms=100,
    )


class TestFormatObservation(unittest.TestCase):

    def test_all_passed_contains_status(self):
        r = _make_result(stdout="5/5 passed")
        obs = _format_observation(1, r)
        self.assertIn("全部通过", obs)
        self.assertIn("5/5 passed", obs)

    def test_all_passed_no_line_numbers(self):
        """测试通过时不应附带代码（节省 token）"""
        r = _make_result(stdout="3/3 passed")
        obs = _format_observation(1, r, solution_code="class Solution: pass")
        self.assertNotIn("你的代码", obs)

    def test_error_contains_stderr(self):
        r = _make_result(stderr="NameError: name 'x' is not defined", exit_code=1)
        obs = _format_observation(1, r, solution_code="x = undefined_var")
        self.assertIn("NameError", obs)
        self.assertIn("运行出错", obs)

    def test_error_contains_line_numbers(self):
        """报错时应附带带行号的代码"""
        code = "class Solution:\n    def solve(self): pass"
        r = _make_result(stderr="SyntaxError", exit_code=1)
        obs = _format_observation(1, r, solution_code=code)
        self.assertIn("你的代码", obs)
        self.assertIn("|", obs)  # 行号分隔符

    def test_timeout_contains_message(self):
        r = _make_result(timed_out=True, exit_code=-1)
        obs = _format_observation(1, r)
        self.assertIn("超时", obs)
        self.assertIn("TimeoutError", obs)

    def test_partial_pass_not_all_passed(self):
        r = _make_result(stdout="✗ Case 2: expected=5 actual=3\n3/5 passed")
        obs = _format_observation(1, r)
        self.assertIn("测试未全通过", obs)

    def test_always_has_elapsed_time(self):
        r = _make_result(stdout="1/1 passed")
        obs = _format_observation(1, r)
        self.assertIn("执行耗时", obs)


class TestNumberCode(unittest.TestCase):

    def test_first_line_offset(self):
        """第一行行号应等于 header 行数 + 1"""
        code = "class Solution:\n    pass"
        numbered = _number_code(code)
        first_line_num = int(numbered.split("|")[0].strip())
        self.assertEqual(first_line_num, _HEADER_LINE_COUNT + 1)

    def test_line_count_matches(self):
        """行号总数与代码行数一致"""
        code = "line1\nline2\nline3"
        numbered = _number_code(code)
        self.assertEqual(numbered.count("|"), 3)

    def test_sequential_line_numbers(self):
        """行号连续递增"""
        code = "\n".join(f"x = {i}" for i in range(5))
        numbered = _number_code(code)
        nums = [int(line.split("|")[0].strip()) for line in numbered.split("\n")]
        expected = list(range(_HEADER_LINE_COUNT + 1, _HEADER_LINE_COUNT + 6))
        self.assertEqual(nums, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
