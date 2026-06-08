"""
沙盒执行结果数据类
记录 Docker 容器运行 Python 代码后的全部输出信息
"""

from dataclasses import dataclass


@dataclass
class ExecutionResult:
    """Docker 沙盒执行结果"""
    stdout: str       # 标准输出内容（print 输出）
    stderr: str       # 标准错误内容（Traceback、报错）
    exit_code: int    # 进程退出码，0 表示正常退出
    timed_out: bool   # 是否因超时被强制终止
    execution_ms: int # 实际执行耗时（毫秒）

    def is_success(self) -> bool:
        """判断执行是否成功（无超时且退出码为 0）"""
        return not self.timed_out and self.exit_code == 0

    def all_tests_passed(self) -> bool:
        """
        判断所有测试用例是否通过
        依据测试框架输出的最后一行格式：N/N passed
        且输出中不包含失败标记 ✗
        """
        if not self.is_success():
            return False
        return "✗" not in self.stdout and "passed" in self.stdout
