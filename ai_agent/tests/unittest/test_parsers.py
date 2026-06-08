"""
Parser 单元测试
覆盖 LeetCode / Codeforces 题目解析逻辑，不需要 LLM 或 Docker
"""

import sys
import os
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from src.parsers.leetcode_parser import _parse_examples, _extract_field
from src.parsers.models import Problem, Example


class TestExtractField(unittest.TestCase):
    """测试 example_text 字段提取"""

    def test_format_a_colon(self):
        """格式 A：Input: value（常规题目）"""
        text = "Input: stones = [-1,2,-3,4,-5]\r\nOutput: 5\r\nExplanation: ..."
        self.assertEqual(_extract_field(text, "Input"), "stones = [-1,2,-3,4,-5]")
        self.assertEqual(_extract_field(text, "Output"), "5")

    def test_format_b_newline(self):
        """格式 B：Input 单独一行（设计题 / 交互题）"""
        text = (
            'Input\n["BookMyShow", "gather"]\n[[2, 5], [4, 0]]\n'
            "Output\n[null, [0, 0]]\n"
            "Explanation\nsome explanation"
        )
        inp = _extract_field(text, "Input")
        out = _extract_field(text, "Output")
        self.assertIn("BookMyShow", inp)
        self.assertIn("[null", out)

    def test_missing_field_returns_empty(self):
        """字段不存在时返回空字符串"""
        self.assertEqual(_extract_field("Output: 5", "Input"), "")

    def test_multiline_input(self):
        """多行输入（Codeforces 风格）"""
        text = "Input: \nnums = [1,2,3]\ntarget = 6\nOutput: true"
        out = _extract_field(text, "Output")
        self.assertEqual(out, "true")


class TestParseExamples(unittest.TestCase):
    """测试 _parse_examples 整体流程"""

    def test_example_text_format(self):
        """从 example_text 正确解析出 input/output"""
        raw = [
            {
                "example_num": 1,
                "example_text": "Input: stones = [-1,2,-3,4,-5]\r\nOutput: 5\r\nExplanation: foo",
                "images": [],
            }
        ]
        examples = _parse_examples(raw)
        self.assertEqual(len(examples), 1)
        self.assertEqual(examples[0].input, "stones = [-1,2,-3,4,-5]")
        self.assertEqual(examples[0].output, "5")

    def test_direct_fields(self):
        """少数题目直接有 input/output 字段"""
        raw = [{"input": "nums = [1,2]", "output": "3"}]
        examples = _parse_examples(raw)
        self.assertEqual(len(examples), 1)
        self.assertEqual(examples[0].output, "3")

    def test_empty_raw(self):
        self.assertEqual(_parse_examples([]), [])
        self.assertEqual(_parse_examples(None), [])

    def test_skips_empty_example_text(self):
        """没有任何 input/output 内容的条目不应产生 Example"""
        raw = [{"example_num": 1, "example_text": "Explanation only", "images": []}]
        examples = _parse_examples(raw)
        self.assertEqual(len(examples), 0)


class TestLeetCodeParserIntegration(unittest.TestCase):
    """集成测试：真实从 JSON 文件解析，需要 problems/ 目录存在"""

    @classmethod
    def setUpClass(cls):
        problems_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "problems",
            "leetcode_problems.json",
        )
        cls.skip = not os.path.exists(problems_path)
        if not cls.skip:
            import src.parsers.leetcode_parser as lp

            lp._cache = None  # 清除缓存，保证测试独立

    def setUp(self):
        if self.skip:
            self.skipTest("problems/leetcode_problems.json 不存在，跳过集成测试")

    def test_1872_examples_not_empty(self):
        """1872 Stone Game VIII 之前 examples 是空的，修复后应有 3 个"""
        from src.parsers.leetcode_parser import parse

        p = parse("1872")
        self.assertEqual(len(p.examples), 3)
        self.assertEqual(p.examples[0].input, "stones = [-1,2,-3,4,-5]")
        self.assertEqual(p.examples[0].output, "5")

    def test_1872_basic_fields(self):
        from src.parsers.leetcode_parser import parse

        p = parse("1872")
        self.assertEqual(p.title, "Stone Game VIII")
        self.assertEqual(p.difficulty, "Hard")
        self.assertIsNotNone(p.code_snippet)
        self.assertIn("stoneGameVIII", p.code_snippet)

    def test_2286_examples_design_format(self):
        """2286 是设计题（格式 B），examples 应能解析到"""
        from src.parsers.leetcode_parser import parse

        p = parse("2286")
        self.assertGreater(len(p.examples), 0)
        self.assertIn("BookMyShow", p.examples[0].input)

    def test_nonexistent_problem_raises(self):
        from src.parsers.leetcode_parser import parse

        with self.assertRaises(KeyError):
            parse("99999999")


class TestProblemToPromptString(unittest.TestCase):
    """测试 Problem.to_prompt_string() 输出格式"""

    def _make_problem(self, source="leetcode"):
        return Problem(
            source=source,
            problem_id="1",
            title="Two Sum",
            difficulty="Easy",
            description="Given an array of integers...",
            examples=[Example(input="nums=[2,7], target=9", output="[0,1]")],
            tags=["Array", "Hash Table"],
            code_snippet="class Solution:\n    def twoSum(self, nums, target): pass",
            constraints="2 <= nums.length <= 10^4",
        )

    def test_leetcode_prompt_contains_key_fields(self):
        p = self._make_problem()
        s = p.to_prompt_string()
        self.assertIn("Two Sum", s)
        self.assertIn("Easy", s)
        self.assertIn("nums=[2,7]", s)
        self.assertIn("[0,1]", s)
        self.assertIn("Hash Table", s)

    def test_prompt_string_is_nonempty_string(self):
        p = self._make_problem()
        self.assertIsInstance(p.to_prompt_string(), str)
        self.assertGreater(len(p.to_prompt_string()), 50)


if __name__ == "__main__":
    unittest.main(verbosity=2)
