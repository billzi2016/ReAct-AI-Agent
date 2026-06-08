"""
主入口
读取 config.txt → 解析题目列表 → 依次执行 Phase 1 + Phase 2 → 输出结果汇总
"""

import sys
import os

# 将项目根目录加入 Python 路径，支持直接运行 python src/main.py
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.providers.factory import create_provider
from src.parsers import leetcode_parser, codeforces_parser
from src.templates.generator import TemplateGenerator
from src.agent.react_agent import ReActAgent


def main():
    print("=" * 60)
    print("ReAct AI 算法解题系统")
    print("=" * 60)

    # ── 1. 加载配置 ───────────────────────────────────────────────
    config = load_config()
    print(f"\n[配置] Provider : {config.provider.type} / {config.provider.model}")
    print(f"[配置] 题目来源 : {config.problem.source}")
    print(f"[配置] 题目列表 : {config.problem.problem_ids}")
    print(f"[配置] 最大轮次 : {config.agent.max_iterations}")
    print(f"[配置] 沙盒超时 : {config.agent.sandbox_timeout}s")

    # ── 2. 初始化 Provider ────────────────────────────────────────
    print("\n[初始化] 连接 LLM Provider...")
    provider = create_provider(config.provider)

    # ── 3. 初始化生成器和 Agent ───────────────────────────────────
    template_gen = TemplateGenerator(provider)
    agent = ReActAgent(provider, config.provider, config.agent)

    # ── 4. 按配置逐题解题 ─────────────────────────────────────────
    results_summary = []

    for problem_id in config.problem.problem_ids:
        print(f"\n{'─' * 60}")
        print(f"[题目] 开始处理：{config.problem.source.upper()} #{problem_id}")
        print(f"{'─' * 60}")

        # 解析题目
        try:
            if config.problem.source == "leetcode":
                problem = leetcode_parser.parse(problem_id)
            else:
                problem = codeforces_parser.parse(problem_id)
        except KeyError as e:
            print(f"[错误] {e}，跳过此题")
            results_summary.append(
                {
                    "problem_id": problem_id,
                    "status": "not_found",
                    "iterations": 0,
                    "log_path": "",
                }
            )
            continue

        print(
            f"[题目] {problem.title} | 难度：{problem.difficulty} | 标签：{', '.join(problem.tags[:3])}"
        )

        # Phase 1：生成测试框架
        print("\n[Phase 1] 生成测试用例框架...")
        phase1_messages = _build_phase1_messages(problem, template_gen)
        open_runner, hidden_runner, phase1_response = template_gen.generate(problem)
        print(
            f"[Phase 1] 完成（{phase1_response.latency_ms}ms，"
            f"tokens: {phase1_response.input_tokens}in / {phase1_response.output_tokens}out）"
        )
        hidden_info = (
            f"，隐藏用例 {hidden_runner.count('Hidden Case')} 个"
            if hidden_runner
            else ""
        )
        print(f"[Phase 1] 测试框架预览（前 3 行）{hidden_info}：")
        for line in open_runner.splitlines()[:3]:
            print(f"    {line}")

        # Phase 2：ReAct 解题循环
        print("\n[Phase 2] 开始 ReAct 解题...")
        result = agent.solve(
            problem, open_runner, hidden_runner, phase1_response, phase1_messages
        )

        # 汇总结果
        results_summary.append(
            {
                "problem_id": problem_id,
                "title": problem.title,
                "status": result.status,
                "iterations": result.iterations,
                "log_path": result.log_path,
            }
        )

        # 打印本题结果
        status_icon = "✓" if result.status == "success" else "✗"
        print(
            f"\n[结果] {status_icon} {problem.title} — {result.status}（{result.iterations} 轮）"
        )
        print(f"[结果] 日志：{result.log_path}")

    # ── 5. 打印汇总 ───────────────────────────────────────────────
    print(f"\n{'=' * 60}")
    print("解题汇总")
    print("=" * 60)
    success_count = sum(1 for r in results_summary if r["status"] == "success")
    total = len(results_summary)
    print(f"通过率：{success_count}/{total}\n")

    for r in results_summary:
        icon = "✓" if r["status"] == "success" else "✗"
        title = r.get("title", r["problem_id"])
        print(
            f"  {icon} [{r['problem_id']}] {title} — {r['status']} ({r['iterations']} 轮)"
        )

    print(f"\n日志目录：{os.path.abspath(config.agent.log_dir)}")


def _build_phase1_messages(problem, template_gen: TemplateGenerator) -> list[dict]:
    """构建 Phase 1 消息列表（用于日志记录）"""
    return template_gen._build_messages(problem)


if __name__ == "__main__":
    main()
