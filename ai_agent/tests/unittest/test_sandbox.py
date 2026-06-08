"""
沙盒执行单元测试
需要 Docker 处于运行状态，且已构建 react-agent-sandbox 镜像
运行：python tests/test_sandbox.py
"""

import sys
import os
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from src.sandbox.executor import SandboxExecutor
from src.sandbox.models import ExecutionResult


def _try_init_sandbox():
    """尝试初始化沙盒，返回 (executor, error_msg)"""
    try:
        return SandboxExecutor(timeout=10), None
    except Exception as e:
        return None, str(e)


_SANDBOX, _SANDBOX_ERR = _try_init_sandbox()


class TestExecutionResult(unittest.TestCase):
    """ExecutionResult 数据类逻辑，不需要 Docker"""

    def test_is_success_true(self):
        r = ExecutionResult(
            stdout="ok", stderr="", exit_code=0, timed_out=False, execution_ms=10
        )
        self.assertTrue(r.is_success())

    def test_is_success_false_on_nonzero_exit(self):
        r = ExecutionResult(
            stdout="", stderr="err", exit_code=1, timed_out=False, execution_ms=10
        )
        self.assertFalse(r.is_success())

    def test_is_success_false_on_timeout(self):
        r = ExecutionResult(
            stdout="", stderr="", exit_code=-1, timed_out=True, execution_ms=10000
        )
        self.assertFalse(r.is_success())

    def test_all_tests_passed_true(self):
        r = ExecutionResult(
            stdout="5/5 passed",
            stderr="",
            exit_code=0,
            timed_out=False,
            execution_ms=10,
        )
        self.assertTrue(r.all_tests_passed())

    def test_all_tests_passed_false_with_failure_mark(self):
        r = ExecutionResult(
            stdout="✗ Case 1: wrong\n3/5 passed",
            stderr="",
            exit_code=0,
            timed_out=False,
            execution_ms=10,
        )
        self.assertFalse(r.all_tests_passed())

    def test_all_tests_passed_false_without_passed_keyword(self):
        r = ExecutionResult(
            stdout="some output",
            stderr="",
            exit_code=0,
            timed_out=False,
            execution_ms=10,
        )
        self.assertFalse(r.all_tests_passed())

    def test_all_tests_passed_false_on_error(self):
        r = ExecutionResult(
            stdout="", stderr="NameError", exit_code=1, timed_out=False, execution_ms=10
        )
        self.assertFalse(r.all_tests_passed())


@unittest.skipIf(_SANDBOX is None, f"Docker 不可用，跳过沙盒测试：{_SANDBOX_ERR}")
class TestSandboxExecutor(unittest.TestCase):
    """真实 Docker 执行测试，需要 Docker 运行"""

    def test_hello_world(self):
        """简单 print 能正确返回 stdout"""
        result = _SANDBOX.run('print("hello sandbox")')
        self.assertEqual(result.exit_code, 0)
        self.assertIn("hello sandbox", result.stdout)
        self.assertEqual(result.stderr, "")
        self.assertFalse(result.timed_out)

    def test_syntax_error_captured_in_stderr(self):
        """语法错误应出现在 stderr"""
        result = _SANDBOX.run("def broken(:\n    pass")
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("SyntaxError", result.stderr)

    def test_runtime_error_captured_in_stderr(self):
        """运行时异常应出现在 stderr"""
        result = _SANDBOX.run("x = 1 / 0")
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("ZeroDivisionError", result.stderr)

    def test_name_error_captured(self):
        result = _SANDBOX.run("print(undefined_variable)")
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("NameError", result.stderr)

    def test_timeout(self):
        """死循环应触发超时"""
        sandbox = SandboxExecutor(timeout=2)
        result = sandbox.run("while True: pass")
        self.assertTrue(result.timed_out)
        self.assertEqual(result.exit_code, -1)

    def test_stdout_and_stderr_separate(self):
        """stdout 和 stderr 应分开捕获"""
        code = "import sys\nprint('out')\nprint('err', file=sys.stderr)"
        result = _SANDBOX.run(code)
        self.assertIn("out", result.stdout)
        self.assertIn("err", result.stderr)
        self.assertNotIn("err", result.stdout)

    def test_no_network_access(self):
        """容器内应无法访问网络"""
        code = (
            "import socket\n"
            "try:\n"
            "    socket.create_connection(('8.8.8.8', 53), timeout=1)\n"
            "    print('CONNECTED')\n"
            "except Exception:\n"
            "    print('NO_NETWORK')\n"
        )
        result = _SANDBOX.run(code)
        self.assertIn("NO_NETWORK", result.stdout)

    def test_execution_ms_positive(self):
        """执行时间应为正数"""
        result = _SANDBOX.run("pass")
        self.assertGreater(result.execution_ms, 0)

    def test_two_sum_solution(self):
        """完整的 Two Sum 解题代码应该正确执行"""
        code = """
from typing import List

class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        seen = {}
        for i, v in enumerate(nums):
            if target - v in seen:
                return [seen[target - v], i]
            seen[v] = i

sol = Solution()

def check(result, expected, desc):
    if sorted(result) == sorted(expected):
        print(f"✓ {desc}")
    else:
        print(f"✗ {desc}: expected={expected} actual={result}")

check(sol.twoSum([2, 7, 11, 15], 9),  [0, 1], "basic case")
check(sol.twoSum([3, 2, 4], 6),        [1, 2], "no index 0")
check(sol.twoSum([3, 3], 6),           [0, 1], "duplicates")
print("3/3 passed")
"""
        result = _SANDBOX.run(code)
        self.assertEqual(result.exit_code, 0)
        self.assertIn("3/3 passed", result.stdout)
        self.assertNotIn("✗", result.stdout)
        self.assertTrue(result.all_tests_passed())


if __name__ == "__main__":
    unittest.main(verbosity=2)
