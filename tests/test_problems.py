"""
端对端解题测试
LeetCode Hard x5 + Codeforces 随机 x5
运行方式：python tests/test_problems.py
"""

import sys
import os

# 将项目根目录加入路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.providers.factory import create_provider
from src.parsers import leetcode_parser, codeforces_parser
from src.templates.generator import TemplateGenerator
from src.agent.react_agent import ReActAgent


# ────────────────────────────────────────────
# 测试题目列表
# ────────────────────────────────────────────

# LeetCode Hard 题（frontend_id）
LEETCODE_HARD_IDS = [
    "1872",   # Stone Game VIII
    "1862",   # Sum of Floored Pairs
    "2286",   # Booking Concert Tickets in Groups
    "2569",   # Handling Sum Queries After Update
    "1444",   # Number of Ways of Cutting a Pizza
]

# Codeforces 随机题（id）
CODEFORCES_IDS = [
    "1099/F",   # Cookies           (rating 2400)
    "1227/A",   # Math Problem       (rating 1100)
    "665/C",    # Simple Strings     (rating 1300)
    "1285/B",   # Just Eat It!       (rating 1300)
    "519/A",    # A and B and Chess  (rating 900)
]


def run_tests():
    """依次解题并打印汇总报告"""
    print("=" * 60)
    print("ReAct AI 解题测试")
    print(f"LeetCode Hard x{len(LEETCODE_HARD_IDS)}  |  Codeforces x{len(CODEFORCES_IDS)}")
    print("=" * 60)

    # ── 初始化 ────────────────────────────────────────────────────
    config = load_config()
    provider = create_provider(config.provider)
    template_gen = TemplateGenerator(provider)
    agent = ReActAgent(provider, config.provider, config.agent)

    results = []

    # ── LeetCode 测试 ──────────────────────────────────────────────
    print("\n【LeetCode Hard 题目】")
    for pid in LEETCODE_HARD_IDS:
        results.append(_run_one(
            source="leetcode",
            problem_id=pid,
            template_gen=template_gen,
            agent=agent,
        ))

    # ── Codeforces 测试 ────────────────────────────────────────────
    print("\n【Codeforces 题目】")
    for pid in CODEFORCES_IDS:
        results.append(_run_one(
            source="codeforces",
            problem_id=pid,
            template_gen=template_gen,
            agent=agent,
        ))

    # ── 汇总报告 ───────────────────────────────────────────────────
    _print_summary(results)


def _run_one(source: str, problem_id: str, template_gen: TemplateGenerator, agent: ReActAgent) -> dict:
    """
    运行单道题的完整流程（Phase 1 + Phase 2）
    返回结果字典供汇总使用
    """
    print(f"\n{'─' * 50}")
    print(f"[{source.upper()}] #{problem_id}")

    try:
        # 解析题目
        if source == "leetcode":
            problem = leetcode_parser.parse(problem_id)
        else:
            problem = codeforces_parser.parse(problem_id)

        print(f"题目：{problem.title} | 难度：{problem.difficulty}")

        # Phase 1：生成测试框架
        print("Phase 1：生成测试框架...")
        phase1_messages = template_gen._build_messages(problem)
        test_runner, phase1_resp = template_gen.generate(problem)
        print(f"  完成（{phase1_resp.latency_ms}ms）")

        # Phase 2：ReAct 解题
        print("Phase 2：ReAct 解题...")
        result = agent.solve(problem, test_runner, phase1_resp, phase1_messages)

        return {
            "source": source,
            "problem_id": problem_id,
            "title": problem.title,
            "difficulty": problem.difficulty,
            "status": result.status,
            "iterations": result.iterations,
            "log_path": result.log_path,
            "error": None,
        }

    except Exception as e:
        print(f"[错误] {e}")
        return {
            "source": source,
            "problem_id": problem_id,
            "title": "（解析失败）",
            "difficulty": "?",
            "status": "error",
            "iterations": 0,
            "log_path": "",
            "error": str(e),
        }


def _print_summary(results: list[dict]):
    """打印测试汇总表格"""
    print(f"\n{'=' * 60}")
    print("测试汇总")
    print("=" * 60)

    success = sum(1 for r in results if r["status"] == "success")
    print(f"通过率：{success}/{len(results)}\n")

    # 按来源分组展示
    for source_label, source_key in [("LeetCode Hard", "leetcode"), ("Codeforces", "codeforces")]:
        group = [r for r in results if r["source"] == source_key]
        if not group:
            continue
        print(f"── {source_label} ──")
        for r in group:
            icon = "✓" if r["status"] == "success" else "✗"
            print(f"  {icon} [{r['problem_id']}] {r['title']:<40} "
                  f"难度:{r['difficulty']:<8} "
                  f"{r['status']} ({r['iterations']}轮)")
            if r["error"]:
                print(f"      错误：{r['error']}")
        print()

    print(f"日志目录：{os.path.abspath('logs')}")


if __name__ == "__main__":
    run_tests()
