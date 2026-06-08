"""
Django Ninja API
提供题库列表、日志加载、健康检查、SSE 流式解题接口
"""

import json
import sys
import os
from pathlib import Path
from typing import Iterator

import urllib.request
from django.conf import settings
from django.http import StreamingHttpResponse
from ninja import NinjaAPI

# 将 ai_agent 加入 Python 路径，使 src.xxx 可以正常 import
AI_AGENT_DIR = str(settings.AI_AGENT_DIR)
if AI_AGENT_DIR not in sys.path:
    sys.path.insert(0, AI_AGENT_DIR)

api = NinjaAPI()

PROBLEMS_DIR = settings.AI_AGENT_DIR / "problems"
LOGS_DIR     = settings.AI_AGENT_DIR / "logs"


# ── 工具函数 ──────────────────────────────────────────────────────

def _problem_id_to_filename(source: str, problem_id: str) -> str:
    """将题目 ID 转换为日志文件名前缀，/  → _"""
    pid = problem_id.replace("/", "_")
    return f"{source}_{pid}_"


def _find_log(source: str, problem_id: str) -> Path | None:
    """查找对应题目的日志文件"""
    pid  = problem_id.replace("/", "_")
    path = LOGS_DIR / f"{source}_{pid}.json"
    return path if path.exists() else None


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


# ── GET /api/problems ─────────────────────────────────────────────

@api.get("/problems")
def get_problems(request):
    """返回 LeetCode（Medium+Hard）和 Codeforces 题库列表，附带是否有日志"""

    # LeetCode
    lc_path = PROBLEMS_DIR / "leetcode_problems.json"
    lc_problems = []
    if lc_path.exists():
        with open(lc_path, encoding="utf-8") as f:
            raw = json.load(f)
        for p in raw.get("questions", raw.get("problems", [])):
            diff = (p.get("difficulty") or "").strip().capitalize()
            if diff not in ("Medium", "Hard"):
                continue
            pid = str(p.get("frontend_id") or p.get("id", ""))
            lc_problems.append({
                "id": pid,
                "title": p.get("title", ""),
                "difficulty": diff,
                "has_log": _find_log("leetcode", pid) is not None,
            })
        lc_problems.sort(key=lambda x: int(x["id"]) if x["id"].isdigit() else 0)

    # Codeforces
    cf_path = PROBLEMS_DIR / "codeforces_problems.json"
    cf_problems = []
    if cf_path.exists():
        with open(cf_path, encoding="utf-8") as f:
            raw = json.load(f)
        for p in raw.get("problems", []):
            pid = str(p.get("id", ""))
            rating = p.get("rating")
            cf_problems.append({
                "id": pid,
                "title": p.get("title", ""),
                "rating": rating,
                "has_log": _find_log("codeforces", pid) is not None,
            })
        cf_problems.sort(key=lambda x: (x["rating"] or 9999))

    return {"leetcode": lc_problems, "codeforces": cf_problems}


# ── GET /api/problem/{source}/{problem_id} ───────────────────────

@api.get("/problem/{source}/{problem_id}")
def get_problem(request, source: str, problem_id: str):
    """返回单题完整信息，problem_id 中 / 用 __ 编码传入"""
    pid = problem_id.replace("__", "/")
    try:
        from src.parsers import leetcode_parser, codeforces_parser
        if source == "leetcode":
            p = leetcode_parser.parse(pid)
        else:
            p = codeforces_parser.parse(pid)
    except KeyError as e:
        return api.create_response(request, {"error": str(e)}, status=404)

    examples = [{"input": ex.input, "output": ex.output} for ex in p.examples]
    return {
        "source":       p.source,
        "id":           p.problem_id,
        "title":        p.title,
        "difficulty":   p.difficulty,
        "tags":         p.tags,
        "description":  p.description,
        "examples":     examples,
        "constraints":  p.constraints,
        "input_format": p.input_format,
        "output_format": p.output_format,
        "note":         p.note,
    }


# ── GET /api/log/{source}/{problem_id} ───────────────────────────

@api.get("/log/{source}/{problem_id}")
def get_log(request, source: str, problem_id: str):
    """加载已有日志 JSON，problem_id 中 / 用 __ 编码传入"""
    pid = problem_id.replace("__", "/")
    log_path = _find_log(source, pid)
    if not log_path:
        return api.create_response(request, {"error": "日志不存在"}, status=404)
    with open(log_path, encoding="utf-8") as f:
        return json.load(f)


# ── GET /api/health ───────────────────────────────────────────────

@api.get("/health")
def health(request):
    """检测 Ollama 是否在线"""
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/tags",
            headers={"Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = json.loads(resp.read())
            models = [m["name"] for m in body.get("models", [])]
            return {"ollama": True, "models": models}
    except Exception:
        return {"ollama": False, "models": []}


# ── GET /api/solve/{source}/{problem_id}  (SSE) ───────────────────

@api.get("/solve/{source}/{problem_id}")
def solve(request, source: str, problem_id: str):
    """SSE 流式解题，problem_id 中 / 用 __ 编码传入"""
    pid = problem_id.replace("__", "/")

    response = StreamingHttpResponse(
        _solve_stream(source, pid),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


def _solve_stream(source: str, problem_id: str) -> Iterator[str]:
    """生成器：依次 yield SSE 事件字符串"""
    try:
        from src.config import load_config
        from src.providers.factory import create_provider
        from src.parsers import leetcode_parser, codeforces_parser
        from src.templates.generator import TemplateGenerator
        from src.agent.react_agent import ReActAgent

        config = load_config()
        provider = create_provider(config.provider)
        template_gen = TemplateGenerator(provider)
        agent = ReActAgent(provider, config.provider, config.agent)
        agent.verbose = False
        agent.stream = False  # 我们自己控制 SSE chunk

        # 解析题目
        if source == "leetcode":
            problem = leetcode_parser.parse(problem_id)
        else:
            problem = codeforces_parser.parse(problem_id)

        # ── Phase 1 ──────────────────────────────────────────────
        yield _sse({"type": "phase", "phase": 1, "round": None,
                    "label": "Phase 1 · 生成测试框架"})

        phase1_chunks: list[str] = []
        in_think = False

        def on_chunk_phase1(chunk: str):
            nonlocal in_think
            phase1_chunks.append(chunk)
            # think / content 分流（仅用于实时 SSE，不影响后续逻辑）

        # 同步调用，收集后批量发送（Phase1 通常很快）
        phase1_messages = template_gen._build_messages(problem)
        open_runner, hidden_runner, phase1_resp = template_gen.generate(problem)

        # 先发 reasoning（think bubble）
        if phase1_resp.reasoning:
            yield _sse({"type": "think", "content": phase1_resp.reasoning})

        # 再发 content
        yield _sse({"type": "content", "content": phase1_resp.content})

        # ── Phase 2 ──────────────────────────────────────────────
        from src.templates.prompts import REACT_SYSTEM, REACT_INITIAL_USER, REACT_OBSERVATION_USER
        from src.agent.react_agent import _assemble_full_code, _format_observation
        from src.agent.output_parser import ReActOutputParser
        from src.utils.context_manager import trim_messages, describe_tokens
        from src.logger.session_logger import SessionLogger

        logger = SessionLogger(problem, config.provider, str(LOGS_DIR))
        logger.log_phase1(phase1_messages, phase1_resp, open_runner, hidden_runner)

        initial_user = REACT_INITIAL_USER.format(
            problem_text=problem.to_prompt_string(),
            test_runner=open_runner,
        )
        messages = [
            {"role": "system",  "content": REACT_SYSTEM},
            {"role": "user",    "content": initial_user},
        ]

        parser = ReActOutputParser()
        final_code = ""
        status = "max_iterations_reached"

        for i in range(1, config.agent.max_iterations + 1):
            messages = trim_messages(
                messages,
                config.provider.context_window,
                config.agent.max_output,
            )

            yield _sse({"type": "phase", "phase": 2, "round": i,
                        "label": f"Phase 2 · Round {i}"})

            # 收集本轮流式 chunk，同时实时推送
            round_reasoning: list[str] = []
            round_content:   list[str] = []
            in_think_block = False

            def on_chunk(chunk: str):
                nonlocal in_think_block
                # chunk 里可能夹带 <think>\n 或 \n</think>\n 标记
                if "<think>" in chunk:
                    in_think_block = True
                    # 不 yield 标记本身
                    return
                if "</think>" in chunk:
                    in_think_block = False
                    return
                if in_think_block:
                    round_reasoning.append(chunk)
                    # 无需实时 yield think chunk，收集后一起发
                else:
                    round_content.append(chunk)

            response = provider.chat(
                messages,
                think_level="high",
                max_tokens=config.agent.max_output,
                on_chunk=on_chunk,
            )

            # 发 think bubble
            reasoning = response.reasoning or "".join(round_reasoning)
            if reasoning:
                yield _sse({"type": "think", "content": reasoning})

            # 发 content bubble
            yield _sse({"type": "content", "content": response.content})

            thought, code = parser.parse(response.content)
            if not code:
                messages.append({"role": "assistant", "content": response.content})
                messages.append({
                    "role": "user",
                    "content": "你的输出缺少代码块。请严格按照格式输出，必须包含 ```python 代码块。",
                })
                continue

            final_code = code
            full_code = _assemble_full_code(code, open_runner, hidden_runner, source)
            exec_result = agent.sandbox.run(full_code)
            observation = _format_observation(i, exec_result, code)

            yield _sse({"type": "observation", "round": i, "content": observation})

            logger.log_iteration(
                iteration=i,
                response=response,
                thought=thought,
                solution_code=code,
                full_executed_code=full_code,
                sandbox_result=exec_result,
                observation=observation,
                think_level="high",
            )

            messages.append({"role": "assistant", "content": response.content})
            messages.append({
                "role": "user",
                "content": REACT_OBSERVATION_USER.format(
                    iteration=i, observation=observation),
            })

            if exec_result.all_tests_passed():
                status = "success"
                break

        logger.finalize(status, final_code)
        log_path = logger.save()

        yield _sse({
            "type": "done",
            "status": status,
            "iterations": i,
            "log_path": str(log_path),
        })

    except Exception as e:
        import traceback
        yield _sse({"type": "error", "message": str(e), "trace": traceback.format_exc()})
