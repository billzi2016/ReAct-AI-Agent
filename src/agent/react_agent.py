"""
ReAct 解题 Agent 主循环
Phase 2：Thought → write_code → 沙盒执行 → Observation → 循环
"""

from dataclasses import dataclass

from src.parsers.models import Problem
from src.providers.base import BaseLLMProvider
from src.sandbox.executor import SandboxExecutor
from src.sandbox.models import ExecutionResult
from src.logger.session_logger import SessionLogger
from src.config import ProviderConfig, AgentConfig
from src.templates.prompts import REACT_SYSTEM, REACT_INITIAL_USER, REACT_OBSERVATION_USER
from src.agent.output_parser import ReActOutputParser


@dataclass
class SolveResult:
    """解题最终结果"""
    status: str        # success | max_iterations_reached | error
    code: str          # 最终版本的解题代码
    iterations: int    # 实际消耗的迭代轮次
    log_path: str      # 日志 JSON 文件路径


class ReActAgent:
    """
    ReAct 解题 Agent
    对每道题执行：Phase 1（生成测试框架）→ Phase 2（ReAct 循环解题）
    """

    def __init__(
        self,
        provider: BaseLLMProvider,
        provider_config: ProviderConfig,
        agent_config: AgentConfig,
    ):
        self.provider = provider
        self.provider_config = provider_config
        self.max_iterations = agent_config.max_iterations
        self.log_dir = agent_config.log_dir

        self.sandbox = SandboxExecutor(timeout=agent_config.sandbox_timeout)
        self.output_parser = ReActOutputParser()
        # verbose=False 时静默内部日志，供进度条模式使用
        self.verbose = True

    def solve(self, problem: Problem, test_runner: str, phase1_response, phase1_messages) -> SolveResult:
        """
        对一道题执行 ReAct 解题循环
        :param problem: 题目对象
        :param test_runner: Phase 1 生成的测试框架代码
        :param phase1_response: Phase 1 的 LLM 响应（用于日志）
        :param phase1_messages: Phase 1 的消息列表（用于日志）
        :return: SolveResult
        """
        # 初始化日志记录器
        logger = SessionLogger(problem, self.provider_config, self.log_dir)
        logger.log_phase1(phase1_messages, phase1_response, test_runner)

        # 构建初始消息列表
        initial_user = REACT_INITIAL_USER.format(
            problem_text=problem.to_prompt_string(),
            test_runner=test_runner,
        )
        messages = [
            {"role": "system", "content": REACT_SYSTEM},
            {"role": "user",   "content": initial_user},
        ]

        final_code = ""
        status = "max_iterations_reached"

        for i in range(1, self.max_iterations + 1):
            if self.verbose: print(f"\n[ReAct] 第 {i}/{self.max_iterations} 轮推理...")

            # ── Step 1：调用 LLM 获取 Thought + Code ─────────────
            response = self.provider.chat(messages)
            thought, code = self.output_parser.parse(response.content)

            # 若 LLM 未输出代码块，追加一条纠正消息并重试（不消耗迭代次数）
            if not code:
                if self.verbose: print(f"[ReAct] 警告：第 {i} 轮未检测到代码块，要求模型重新格式化")
                messages.append({"role": "assistant", "content": response.content})
                messages.append({
                    "role": "user",
                    "content": "你的输出缺少代码块。请严格按照格式输出，必须包含 ```python 代码块。",
                })
                continue

            final_code = code
            if self.verbose: print(f"[ReAct] Thought: {thought[:80]}...")

            # ── Step 2：拼接完整执行代码（解题 + 测试框架）────────
            full_code = _assemble_full_code(code, test_runner, problem.source)

            # ── Step 3：沙盒执行 ──────────────────────────────────
            if self.verbose: print(f"[ReAct] 执行代码（超时 {self.sandbox.timeout}s）...")
            exec_result = self.sandbox.run(full_code)

            # ── Step 4：格式化 Observation ────────────────────────
            observation = _format_observation(i, exec_result)
            if self.verbose: print(f"[ReAct] 观察结果：\n{observation}")

            # ── Step 5：记录本轮日志 ──────────────────────────────
            logger.log_iteration(
                iteration=i,
                messages=messages,
                response=response,
                thought=thought,
                solution_code=code,
                full_executed_code=full_code,
                sandbox_result=exec_result,
            )

            # ── Step 6：更新消息历史 ──────────────────────────────
            # 追加 assistant 的输出和本轮 Observation
            # 注意：不传 Thought 作为上下文，只传执行结果
            messages.append({"role": "assistant", "content": response.content})
            messages.append({
                "role": "user",
                "content": REACT_OBSERVATION_USER.format(
                    iteration=i,
                    observation=observation,
                ),
            })

            # ── Step 7：判断是否全部通过 ──────────────────────────
            if exec_result.all_tests_passed():
                if self.verbose: print(f"\n[ReAct] 全部测试通过！共 {i} 轮")
                status = "success"
                break

        logger.finalize(status, final_code)
        log_path = logger.save()
        if self.verbose: print(f"[ReAct] 日志已保存：{log_path}")

        return SolveResult(
            status=status,
            code=final_code,
            iterations=i,
            log_path=log_path,
        )


# ────────────────────────────────────────────
# 模块级工具函数
# ────────────────────────────────────────────

def _assemble_full_code(solution_code: str, test_runner: str, source: str) -> str:
    """
    将解题代码与测试框架拼接为完整可执行代码
    解题代码在前（定义 Solution 类或 solve 函数），测试框架在后（调用它）
    """
    # 添加 typing 等常用导入，防止 LeetCode 题目因缺少 List 等类型报错
    header = (
        "from typing import List, Optional, Dict, Tuple, Set, Any\n"
        "from collections import defaultdict, Counter, deque\n"
        "import heapq, math, sys\n\n"
    )
    return f"{header}{solution_code}\n\n\n# ===== 测试框架 =====\n{test_runner}"


def _format_observation(iteration: int, result: ExecutionResult) -> str:
    """
    将沙盒执行结果格式化为详细的 Observation 字符串
    这是喂给 LLM 的关键信息：报错细节 + 测试结果
    """
    lines = []

    if result.timed_out:
        # 情形 C：超时
        lines += [
            "[状态] 执行超时（> 限制时间）",
            "",
            "[Python 错误]",
            "TimeoutError: 代码执行超过时间限制，可能存在死循环或算法复杂度过高",
            "",
            "[测试结果]",
            "未能完成测试",
            "0/? passed",
        ]

    elif result.exit_code != 0 or result.stderr.strip():
        # 情形 A：有 Python 报错（语法错误、运行时异常等）
        lines += [
            "[状态] 运行出错",
            "",
            "[Python 错误]",
            result.stderr.strip() or "（无详细错误信息）",
            "",
            "[测试结果]",
            result.stdout.strip() or "未执行任何测试用例",
        ]

    else:
        # 情形 B：代码运行，检查测试结果
        all_passed = result.all_tests_passed()
        status_label = "全部通过 ✓" if all_passed else "测试未全通过"
        lines += [
            f"[状态] {status_label}",
            "",
            "[Python 错误]",
            "无",
            "",
            "[测试结果]",
            result.stdout.strip() or "（无输出）",
        ]

    lines.append(f"\n[执行耗时] {result.execution_ms}ms")

    return "\n".join(lines)
