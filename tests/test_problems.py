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

# 终端颜色
_GREEN  = "\033[92m"
_RED    = "\033[91m"
_YELLOW = "\033[93m"
_CYAN   = "\033[96m"
_RESET  = "\033[0m"
_BOLD   = "\033[1m"


# ────────────────────────────────────────────
# 进度条
# ────────────────────────────────────────────

class ProgressBar:
    """简单的终端进度条，不依赖 tqdm"""

    def __init__(self, total: int, width: int = 40):
        self.total = total
        self.width = width
        self.current = 0
        self.start_time = time.time()

    def update(self, label: str = "", status: str = ""):
        """更新进度条显示"""
        self.current += 1
        pct = self.current / self.total
        filled = int(self.width * pct)
        bar = "█" * filled + "░" * (self.width - filled)

        elapsed = time.time() - self.start_time
        eta = (elapsed / self.current) * (self.total - self.current) if self.current else 0

        # 状态颜色
        if status == "success":
            status_str = f"{_GREEN}✓{_RESET}"
        elif status == "error":
            status_str = f"{_RED}✗{_RESET}"
        elif status == "max_iterations_reached":
            status_str = f"{_YELLOW}△{_RESET}"
        else:
            status_str = " "

        line = (
            f"\r{_BOLD}[{bar}]{_RESET} "
            f"{self.current}/{self.total} "
            f"{status_str} "
            f"{_CYAN}{label[:30]:<30}{_RESET} "
            f"elapsed={elapsed:.0f}s  eta={eta:.0f}s"
        )
        sys.stdout.write(line)
        sys.stdout.flush()

        if self.current == self.total:
            print()  # 完成时换行

    def set_phase(self, msg: str):
        """在当前行末尾显示阶段信息（不换行）"""
        sys.stdout.write(f"  [{msg}]")
        sys.stdout.flush()


def run_tests():
    """依次解题，显示进度条，最后打印汇总报告"""
    total = len(LEETCODE_HARD_IDS) + len(CODEFORCES_IDS)
    all_problems = (
        [("leetcode", pid) for pid in LEETCODE_HARD_IDS] +
        [("codeforces", pid) for pid in CODEFORCES_IDS]
    )

    print(f"\n{_BOLD}{'═' * 60}{_RESET}")
    print(f"{_BOLD}  ReAct AI 解题测试{_RESET}")
    print(f"  LeetCode Hard ×{len(LEETCODE_HARD_IDS)}  |  Codeforces ×{len(CODEFORCES_IDS)}  |  共 {total} 题")
    print(f"{_BOLD}{'═' * 60}{_RESET}\n")

    # 初始化
    config = load_config()
    print(f"  Provider : {config.provider.type} / {_CYAN}{config.provider.model}{_RESET}")
    print(f"  最大轮次 : {config.agent.max_iterations}  |  沙盒超时 : {config.agent.sandbox_timeout}s\n")

    provider = create_provider(config.provider)
    template_gen = TemplateGenerator(provider)
    agent = ReActAgent(provider, config.provider, config.agent)
    agent.verbose = False  # 静默内部日志，由进度条统一展示

    bar = ProgressBar(total)
    results = []

    for source, pid in all_problems:
        result = _run_one(source, pid, template_gen, agent, bar)
        results.append(result)

    _print_summary(results)


def _run_one(
    source: str,
    problem_id: str,
    template_gen: TemplateGenerator,
    agent: ReActAgent,
    bar: ProgressBar,
) -> dict:
    """运行单道题，通过 bar 更新进度"""
    try:
        # 解析题目
        if source == "leetcode":
            problem = leetcode_parser.parse(problem_id)
        else:
            problem = codeforces_parser.parse(problem_id)

        label = f"[{source[:2].upper()}] {problem.title}"

        # Phase 1
        bar.set_phase("Phase1")
        phase1_messages = template_gen._build_messages(problem)
        test_runner, phase1_resp = template_gen.generate(problem)

        # Phase 2
        bar.set_phase("Phase2")
        result = agent.solve(problem, test_runner, phase1_resp, phase1_messages)

        bar.update(label=label, status=result.status)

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
        label = f"[{source[:2].upper()}] #{problem_id}"
        bar.update(label=label, status="error")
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


def _print_summary(results: list[dict]):
    """打印最终汇总表格"""
    print(f"\n{_BOLD}{'═' * 60}{_RESET}")
    print(f"{_BOLD}  测试汇总{_RESET}")
    print(f"{'═' * 60}")

    success = sum(1 for r in results if r["status"] == "success")
    total = len(results)
    pct = success / total * 100 if total else 0
    color = _GREEN if pct >= 60 else (_YELLOW if pct >= 40 else _RED)
    print(f"\n  通过率：{color}{_BOLD}{success}/{total}  ({pct:.0f}%){_RESET}\n")

    for source_label, source_key in [("LeetCode Hard", "leetcode"), ("Codeforces", "codeforces")]:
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
