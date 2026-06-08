"""
端对端解题测试
LeetCode Hard x5 + Codeforces 随机 x5
运行方式：python tests/test_problems.py
"""

import sys
import os
import time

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
    "1862",  # Sum of Floored Pairs
    "2286",  # Booking Concert Tickets in Groups
    "2569",  # Handling Sum Queries After Update
    "1444",  # Number of Ways of Cutting a Pizza
]

# Codeforces 随机题（id）
CODEFORCES_IDS = [
    "1227/A",  # Math Problem       (rating 1100)
    "665/C",  # Simple Strings     (rating 1300)
    "1285/B",  # Just Eat It!       (rating 1300)
    "519/A",  # A and B and Chess  (rating 900)
]

# 终端颜色
_GREEN = "\033[92m"
_RED = "\033[91m"
_YELLOW = "\033[93m"
_CYAN = "\033[96m"
_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"

_SEP_HEAVY = "═" * 60
_SEP_LIGHT = "─" * 60


def run_tests():
    """依次解题，流式打印每轮输出，最后打印汇总报告"""
    total = len(LEETCODE_HARD_IDS) + len(CODEFORCES_IDS)
    all_problems = [("leetcode", pid) for pid in LEETCODE_HARD_IDS] + [
        ("codeforces", pid) for pid in CODEFORCES_IDS
    ]

    print(f"\n{_BOLD}{_SEP_HEAVY}{_RESET}")
    print(f"{_BOLD}  ReAct AI 解题测试{_RESET}")
    print(
        f"  LeetCode Hard ×{len(LEETCODE_HARD_IDS)}  |  Codeforces ×{len(CODEFORCES_IDS)}  |  共 {total} 题"
    )
    print(f"{_BOLD}{_SEP_HEAVY}{_RESET}\n")

    # 初始化
    config = load_config()
    print(
        f"  Provider : {config.provider.type} / {_CYAN}{config.provider.model}{_RESET}"
    )
    print(
        f"  最大轮次 : {config.agent.max_iterations}  |  沙盒超时 : {config.agent.sandbox_timeout}s\n"
    )

    provider = create_provider(config.provider)
    template_gen = TemplateGenerator(provider)
    agent = ReActAgent(provider, config.provider, config.agent)
    agent.verbose = True  # 打印每轮迭代信息
    agent.stream = True  # 实时流式输出 LLM token

    results = []
    start_all = time.time()

    for idx, (source, pid) in enumerate(all_problems, 1):
        result = _run_one(idx, total, source, pid, template_gen, agent)
        results.append(result)

    elapsed_all = time.time() - start_all
    _print_summary(results, elapsed_all)


def _run_one(
    idx: int,
    total: int,
    source: str,
    problem_id: str,
    template_gen: TemplateGenerator,
    agent: ReActAgent,
) -> dict:
    """运行单道题，流式打印全程输出"""

    # ── 题目标题块 ─────────────────────────────────────────────
    src_tag = "LC" if source == "leetcode" else "CF"
    print(f"\n{_BOLD}{_SEP_LIGHT}{_RESET}")
    print(f"{_BOLD}  [{idx}/{total}]  [{src_tag}]  #{problem_id}{_RESET}")
    print(f"{_BOLD}{_SEP_LIGHT}{_RESET}")

    try:
        # 解析题目
        if source == "leetcode":
            problem = leetcode_parser.parse(problem_id)
        else:
            problem = codeforces_parser.parse(problem_id)

        print(f"  {_CYAN}{problem.title}{_RESET}  ·  难度: {problem.difficulty}\n")

        # ── Phase 1：生成测试框架 ──────────────────────────────
        print(f"{_BOLD}[Phase1]{_RESET} 生成测试框架...\n")
        t0 = time.time()
        phase1_messages = template_gen._build_messages(problem)
        on_chunk = lambda c: print(c, end="", flush=True)
        open_runner, hidden_runner, phase1_resp = template_gen.generate(
            problem, on_chunk=on_chunk
        )
        print()  # 流式结束换行
        hidden_count = hidden_runner.count("Hidden Case") if hidden_runner else 0
        print(
            f"\n{_DIM}[Phase1 完成]  耗时 {phase1_resp.latency_ms}ms  |"
            f"  输入 {phase1_resp.input_tokens} tokens  输出 {phase1_resp.output_tokens} tokens"
            f"  |  隐藏用例 {hidden_count} 个{_RESET}\n"
        )

        # ── Phase 2：ReAct 解题循环 ────────────────────────────
        print(f"{_BOLD}[Phase2]{_RESET} ReAct 解题循环...\n")
        result = agent.solve(
            problem, open_runner, hidden_runner, phase1_resp, phase1_messages
        )

        # ── 结果行 ─────────────────────────────────────────────
        if result.status == "success":
            icon = f"{_GREEN}✓  成功{_RESET}"
        elif result.status == "max_iterations_reached":
            icon = f"{_YELLOW}△  达到最大轮次{_RESET}"
        else:
            icon = f"{_RED}✗  错误{_RESET}"

        print(f"\n{icon}  ({result.iterations} 轮)")
        print(f"{_DIM}日志: {result.log_path}{_RESET}\n")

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
        print(f"\n{_RED}✗  异常: {e}{_RESET}\n")
        return {
            "source": source,
            "problem_id": problem_id,
            "title": "（失败）",
            "difficulty": "?",
            "status": "error",
            "iterations": 0,
            "log_path": "",
            "error": str(e),
        }


def _print_summary(results: list[dict], elapsed_all: float):
    """打印最终汇总表格"""
    print(f"\n{_BOLD}{_SEP_HEAVY}{_RESET}")
    print(f"{_BOLD}  测试汇总{_RESET}")
    print(f"{_SEP_HEAVY}")

    success = sum(1 for r in results if r["status"] == "success")
    total = len(results)
    pct = success / total * 100 if total else 0
    color = _GREEN if pct >= 60 else (_YELLOW if pct >= 40 else _RED)
    print(
        f"\n  通过率：{color}{_BOLD}{success}/{total}  ({pct:.0f}%){_RESET}   "
        f"总耗时 {elapsed_all:.0f}s\n"
    )

    for source_label, source_key in [
        ("LeetCode Hard", "leetcode"),
        ("Codeforces", "codeforces"),
    ]:
        group = [r for r in results if r["source"] == source_key]
        if not group:
            continue
        print(f"  {_BOLD}── {source_label} ──{_RESET}")
        for r in group:
            if r["status"] == "success":
                icon = f"{_GREEN}✓{_RESET}"
            elif r["status"] == "max_iterations_reached":
                icon = f"{_YELLOW}△{_RESET}"
            else:
                icon = f"{_RED}✗{_RESET}"

            print(
                f"  {icon}  [{r['problem_id']:<8}] "
                f"{r['title']:<42} "
                f"难度:{_CYAN}{r['difficulty']:<6}{_RESET}  "
                f"{r['status']} ({r['iterations']}轮)"
            )
            if r["error"]:
                print(f"        {_RED}错误：{r['error']}{_RESET}")
        print()

    print(f"  日志目录：{os.path.abspath('logs')}\n")


if __name__ == "__main__":
    run_tests()
