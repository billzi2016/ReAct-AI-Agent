"""
解题会话日志记录器
将整个解题过程（LLM 输入/输出、代码、执行结果）完整写入 JSON 文件
每次解题生成一个独立文件，供教学展示和后续 Django 接入使用
"""

import json
import os
import uuid
from datetime import datetime, timezone

from src.parsers.models import Problem
from src.providers.base import LLMResponse
from src.sandbox.models import ExecutionResult
from src.config import ProviderConfig


class SessionLogger:
    """
    解题会话日志记录器
    在 main.py 创建实例，贯穿整个解题流程，最后调用 save() 写入文件
    """

    def __init__(self, problem: Problem, provider_config: ProviderConfig, log_dir: str = "logs"):
        self.session_id = str(uuid.uuid4())
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.log_dir = log_dir

        # 初始化日志结构（与 PRD 中 JSON schema 完全对应）
        self._data = {
            "session_id": self.session_id,
            "created_at": self.created_at,
            "problem": {
                "source": problem.source,
                "problem_id": problem.problem_id,
                "title": problem.title,
                "difficulty": problem.difficulty,
                "tags": problem.tags,
                # 发给 LLM 的完整题目文本，教学时展示"AI 看到的是什么"
                "full_text": problem.to_prompt_string(),
            },
            "provider": {
                "type": provider_config.type,
                "model": provider_config.model,
                "base_url": provider_config.base_url,
                "temperature": provider_config.temperature,
            },
            # Phase 1 测试用例生成记录
            "phase1_test_generation": None,
            # Phase 2 每轮 ReAct 迭代记录
            "phase2_react_iterations": [],
            # 最终汇总
            "final_result": None,
        }

        # token 累计统计
        self._total_input_tokens = 0
        self._total_output_tokens = 0
        self._total_latency_ms = 0

    def log_phase1(
        self,
        messages: list[dict],
        response: LLMResponse,
        test_runner_code: str,
    ) -> None:
        """
        记录 Phase 1（测试用例生成）的 LLM 调用详情
        :param messages: 发给 LLM 的完整消息列表
        :param response: LLM 响应对象
        :param test_runner_code: 生成的测试框架代码
        """
        self._data["phase1_test_generation"] = {
            "llm_call": {
                "messages": messages,          # 完整对话，含 system + user
                "response": response.content,  # LLM 原始输出
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "latency_ms": response.latency_ms,
            },
            "test_runner_code": test_runner_code,
        }
        self._total_input_tokens += response.input_tokens
        self._total_output_tokens += response.output_tokens
        self._total_latency_ms += response.latency_ms

    def log_iteration(
        self,
        iteration: int,
        messages: list[dict],
        response: LLMResponse,
        thought: str,
        solution_code: str,
        full_executed_code: str,
        sandbox_result: ExecutionResult,
    ) -> None:
        """
        记录 Phase 2 的一轮 ReAct 迭代
        :param iteration: 当前轮次（从 1 开始）
        :param messages: 本轮发给 LLM 的完整消息列表（含历史）
        :param response: LLM 响应对象
        :param thought: 从 LLM 输出中解析出的推理文本
        :param solution_code: 解析出的纯解题代码
        :param full_executed_code: 实际送入沙盒的完整代码（解题 + 测试框架）
        :param sandbox_result: 沙盒执行结果
        """
        record = {
            "iteration": iteration,
            "llm_call": {
                # 完整对话历史（每轮累积），教学时可逐步回放
                "messages": messages,
                "response": response.content,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "latency_ms": response.latency_ms,
            },
            # 从 LLM 输出解析出的推理文本
            "parsed_thought": thought,
            # 解析出的纯解题代码（不含测试框架）
            "parsed_code": solution_code,
            # 实际送入沙盒执行的完整代码
            "full_executed_code": full_executed_code,
            # 沙盒执行结果
            "sandbox_result": {
                "stdout": sandbox_result.stdout,
                "stderr": sandbox_result.stderr,
                "exit_code": sandbox_result.exit_code,
                "timed_out": sandbox_result.timed_out,
                "execution_ms": sandbox_result.execution_ms,
            },
            # 是否全部测试通过
            "all_tests_passed": sandbox_result.all_tests_passed(),
        }
        self._data["phase2_react_iterations"].append(record)

        self._total_input_tokens += response.input_tokens
        self._total_output_tokens += response.output_tokens
        self._total_latency_ms += response.latency_ms

    def finalize(self, status: str, final_code: str) -> None:
        """
        记录最终结果并准备写入文件
        :param status: "success" | "max_iterations_reached" | "error"
        :param final_code: 最后一版解题代码
        """
        self._data["final_result"] = {
            "status": status,
            "total_iterations": len(self._data["phase2_react_iterations"]),
            "final_code": final_code,
            "total_input_tokens": self._total_input_tokens,
            "total_output_tokens": self._total_output_tokens,
            "total_latency_ms": self._total_latency_ms,
        }

    def save(self) -> str:
        """
        将日志写入 JSON 文件
        文件名：{source}_{problem_id}_{timestamp}.json
        :return: 写入的文件路径
        """
        os.makedirs(self.log_dir, exist_ok=True)

        # 生成文件名（problem_id 中的 / 替换为 _ 避免路径问题）
        source = self._data["problem"]["source"]
        pid = self._data["problem"]["problem_id"].replace("/", "_")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{source}_{pid}_{timestamp}.json"
        filepath = os.path.join(self.log_dir, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

        return filepath
