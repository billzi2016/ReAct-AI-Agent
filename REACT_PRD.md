# ReAct AI 算法解题系统 — 产品需求文档 (PRD)

> 版本：v0.2 | 日期：2026-06-07 | 状态：待评审

---

## 1. 项目概述

### 1.1 目标

构建一个基于 **ReAct（Reasoning + Acting）** 框架的全自动算法解题 Agent，能够：

1. 从 LeetCode / Codeforces 题库中读取题目
2. 自动生成测试用例与代码模板
3. 在 **Docker 隔离沙盒**中安全执行代码
4. 以 TDD 方式循环推理、写代码、测试，直到通过为止
5. 支持多家 LLM Provider（Ollama / OpenAI / OpenRouter / 任意兼容 OpenAI 接口的 OSS 模型）
6. 将每次解题过程中所有 **AI 输入/输出完整记录**到 JSON 文件，供教学展示和后续 Django 接入使用

### 1.2 核心理念

```
题目输入 → 解析为字符串 → 生成测试用例 → ReAct 循环（推理→写代码→沙盒执行→观察结果）→ 输出答案
```

---

## 2. 系统架构总览

```
┌─────────────────────────────────────────────────────────────┐
│                        主控流程 (LangChain)                   │
│                                                               │
│  ProblemParser  →  TemplateGenerator  →  ReActAgent           │
│       │                   │                   │               │
│   解析题目             生成模板+测试          推理+行动         │
└───────┬───────────────────┬───────────────────┬───────────────┘
        │                   │                   │
        ▼                   ▼                   ▼
  ┌──────────┐       ┌──────────────┐    ┌─────────────────┐
  │ problems │       │ LLM Provider │    │  Docker Sandbox  │
  │  *.json  │       │  (多后端)    │    │  (代码执行隔离)  │
  └──────────┘       └──────────────┘    └─────────────────┘
```

---

## 3. 核心组件设计

### 3.1 Docker 沙盒 (SandboxExecutor)

#### 目标
在完全隔离的容器中执行 AI 生成的 Python 代码，防止恶意或错误代码损坏宿主机。

#### 隔离策略

| 维度 | 配置 |
|------|------|
| 网络 | `--network none`，完全断网 |
| 文件系统 | 只读挂载，代码通过 `tmpfs` 或 stdin 注入 |
| CPU | 限制 `--cpus=1.0` |
| 内存 | `--memory=256m --memory-swap=256m` |
| 执行超时 | 默认 10 秒，可配置（防止死循环） |
| 用户权限 | `--user nobody`，禁止 root |
| 系统调用 | `--security-opt=no-new-privileges` |

#### 接口设计

```python
class SandboxExecutor:
    def run(self, code: str, timeout: int = 10) -> ExecutionResult:
        """
        输入：Python 代码字符串
        输出：ExecutionResult(stdout, stderr, exit_code, timed_out)
        """
```

#### 执行流程

```
1. 将代码写入宿主机临时文件
2. docker run --rm [隔离参数] -v /tmp/code:/code:ro python:3.11-slim python /code/solution.py
3. 捕获 stdout / stderr
4. 超时则 docker kill
5. 清理临时文件
6. 返回 ExecutionResult
```

---

### 3.2 LLM Provider 层 (ProviderFactory)

#### 目标
统一封装多个 LLM 后端，上层代码只调用抽象接口，切换 provider 只改配置文件。

#### 支持的 Provider

| Provider | 接口协议 | 典型模型 | 备注 |
|----------|----------|---------|------|
| `openai` | OpenAI API | gpt-4o, gpt-4o-mini | 官方 API |
| `ollama` | OpenAI 兼容 | gpt-oss:120b, gpt-oss:20b | 本地部署 |
| `openrouter` | OpenAI 兼容 | 任意 OSS 120B 模型 | 中转路由 |
| `custom` | OpenAI 兼容 | 任意 | 自定义 base_url |

#### 配置文件 (`config.txt`)

当前用 `config.txt` 占位，后续由 Django 统一管理配置读写。格式为 `key=value`，每行一项：

```
PROVIDER_TYPE=ollama
PROVIDER_MODEL=gpt-oss:120b
PROVIDER_BASE_URL=http://localhost:11434/v1
PROVIDER_API_KEY=
PROVIDER_TEMPERATURE=0.2
PROVIDER_MAX_TOKENS=4096
SANDBOX_TIMEOUT=10
REACT_MAX_ITERATIONS=8
LOG_DIR=logs
```

```
PROBLEM_SOURCE=leetcode
PROBLEM_IDS=1,2,3
```

- `PROBLEM_SOURCE`：`leetcode` 或 `codeforces`
- `PROBLEM_IDS`：逗号分隔的 ID 列表；单题填一个，多题填多个
  - LeetCode 用 `frontend_id`（题号，如 `1`）
  - Codeforces 用 `id` 字段（如 `852/A`）
- `main.py` 按列表顺序依次解题，每题各生成一个日志 JSON

代码通过 `src/config.py` 读取此文件，解析为 `ProviderConfig`、`AgentConfig`、`ProblemConfig` 对象。Django 接入后直接替换 `config.py` 的读取来源即可，其余代码不变。

#### 接口设计

```python
class BaseLLMProvider(ABC):
    def chat(self, messages: list[dict]) -> str: ...

class ProviderFactory:
    @staticmethod
    def create(config: ProviderConfig) -> BaseLLMProvider: ...
```

所有 provider 统一使用 **OpenAI 兼容接口**（`/v1/chat/completions`），Ollama 和 OpenRouter 均支持此协议，切换零改动。

---

### 3.3 题目解析器 (ProblemParser)

#### 3.3.1 LeetCode Parser

**输入**：`problems/leetcode_problems.json` 中的单条记录

**关键字段映射**：

| JSON 字段 | 含义 |
|-----------|------|
| `title` | 题目标题 |
| `difficulty` | 难度 Easy/Medium/Hard |
| `description` | 题目描述（HTML 或纯文本） |
| `examples` | 示例输入输出 |
| `constraints` | 约束条件 |
| `code_snippets` | 各语言代码模板（含 Python3 class） |
| `topics` | 算法标签 |

**输出字符串格式**：

```
【LeetCode #1】Two Sum (Easy)
标签：Array, Hash Table

题目描述：
Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target.

示例：
Input: nums = [2,7,11,15], target = 9
Output: [0,1]

约束：
- 2 <= nums.length <= 10^4
```

#### 3.3.2 Codeforces Parser

**输入**：`problems/codeforces_problems.json` 中的单条记录

**关键字段映射**：

| JSON 字段 | 含义 |
|-----------|------|
| `id` | 题目 ID（如 `852/A`）|
| `title` | 题目标题 |
| `description` | 题目描述 |
| `input_format` | 输入格式说明 |
| `output_format` | 输出格式说明 |
| `examples` | 示例 `[{input, output}]` |
| `note` | 补充说明 |
| `rating` | 难度分 |
| `tags` | 算法标签 |

**输出字符串格式**：

```
【Codeforces 852/A】Digits (Rating: 2500)
标签：brute force, math

题目描述：
John gave Jack a very hard problem...

输入格式：
First line contains N...

输出格式：
Output exactly three lines...

示例 1：
Input:
1
1
Output:
1
1
1
```

#### 3.3.3 统一 Problem 数据类

```python
@dataclass
class Problem:
    source: Literal["leetcode", "codeforces"]
    problem_id: str
    title: str
    difficulty: str          # Easy/Medium/Hard 或 rating 数字
    description: str
    examples: list[Example]  # [{input, output}]
    tags: list[str]
    # LeetCode 专有
    code_snippet: str | None  # Python3 class 模板
    # Codeforces 专有
    input_format: str | None
    output_format: str | None
    note: str | None

    def to_prompt_string(self) -> str: ...
```

---

### 3.4 代码模板生成器 (TemplateGenerator)

#### LeetCode 模板策略

LeetCode 的 `code_snippets` 字段已包含标准 Python3 class 模板，**直接使用**，无需 AI 生成：

```python
class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        # AI 在此填入代码
```

#### Codeforces 模板策略

Codeforces 题目无固定模板，由 AI 根据输入输出格式**硬编码生成**标准 stdin/stdout 结构：

```python
import sys
input = sys.stdin.readline

def solve():
    # AI 在此填入解题逻辑
    pass

t = int(input())
for _ in range(t):
    solve()
```

若题目无多组测试，则去掉 `t` 行。

#### 测试用例模板（通用）

AI 基于题目示例 + 边界条件生成测试运行器：

```python
# ===== 测试框架 =====
def run_tests():
    test_cases = [
        # 从题目 examples 提取
        {"input": [...], "expected": ...},
        # AI 额外生成的边界 case
        {"input": [...], "expected": ...},
    ]
    passed = 0
    for i, tc in enumerate(test_cases):
        result = Solution().methodName(tc["input"])
        if result == tc["expected"]:
            passed += 1
            print(f"✓ Case {i+1}")
        else:
            print(f"✗ Case {i+1}: got {result}, expected {tc['expected']}")
    print(f"\n{passed}/{len(test_cases)} passed")

run_tests()
```

---

### 3.5 ReAct Agent 解题流程

#### 两阶段设计

```
Phase 1：测试用例生成（单次调用，非 ReAct）
    输入：题目字符串
    输出：测试运行器代码
    目的：在 Phase 2 中充当"验证工具"

Phase 2：ReAct 循环解题（核心）
    Thought → Action → Observation → Thought → ...
```

#### ReAct 循环细节

```
Thought：分析题意、当前报错原因、推理修复方向
Action：write_code  ← 唯一行动（填入完整解题代码）
Observation：Python 报错详情 + 各测试用例通过情况  ← 关键：不含上一轮 Thought
```

> **核心原则**：每轮 Observation 只喂给模型两件事：
> 1. Python 的原始报错（`Traceback`、`AssertionError` 等）
> 2. 各测试用例的详细结果（通过/失败、期望值 vs 实际值）
>
> 上一轮的 `Thought` **不传入**下一轮，避免模型被自己的历史推理带偏。

#### Observation 格式设计

**情形 A：有 Python 报错（语法错/运行时错）**
```
=== 执行结果（第 2 轮）===
[状态] 运行出错

[Python 错误]
Traceback (most recent call last):
  File "solution.py", line 8, in twoSum
    return dp[target - nums[i]]
KeyError: 7

[测试结果]
✗ Case 1: 未执行（程序崩溃）
✗ Case 2: 未执行（程序崩溃）
0/4 passed
```

**情形 B：代码运行但测试失败**
```
=== 执行结果（第 2 轮）===
[状态] 测试未全通过

[Python 错误]
无

[测试结果]
✓ Case 1: nums=[2,7,11,15], target=9  →  [0,1]
✗ Case 2: nums=[3,2,4], target=6
    期望: [1,2]
    实际: [0,1]
✗ Case 3: nums=[3,3], target=6
    期望: [0,1]
    实际: []
1/3 passed
```

**情形 C：超时**
```
=== 执行结果（第 2 轮）===
[状态] 执行超时（> 10 秒）

[Python 错误]
TimeoutError: 代码执行超过限制时间，可能存在死循环或复杂度过高

[测试结果]
未能完成测试
0/3 passed
```

#### 多轮对话消息结构

```
messages = [
  {"role": "system",    "content": SYSTEM_PROMPT},
  {"role": "user",      "content": 题目字符串 + 测试框架说明},   # 固定，不变
  {"role": "assistant", "content": "Thought:...\nCode:\n```python...```"},  # 第1轮输出
  {"role": "user",      "content": Observation（报错+测试结果）},           # 第1轮观察
  {"role": "assistant", "content": "Thought:...\nCode:\n```python...```"},  # 第2轮输出
  {"role": "user",      "content": Observation（报错+测试结果）},           # 第2轮观察
  ...
]
```

每轮新增 2 条消息（assistant 的代码 + user 的 Observation），历史全部保留，让模型看到完整演进过程。

#### LangChain 的用法说明

LangChain 内置的 `create_react_agent` 适合多工具场景，本项目只有一个"执行代码"动作，**不使用内置 ReAct Agent**，改为：

- 用 LangChain 的 `ChatOpenAI` / `ChatOllama` 封装 Provider（统一接口）
- 用 `ChatPromptTemplate` 管理 System Prompt
- **手动维护 messages 列表**，每轮追加 assistant 输出和 Observation
- 手动调用 `llm.invoke(messages)` 驱动循环

这样对 Observation 内容有完全控制权，报错细节可以精确格式化给模型看。

**终止条件**：
- 所有测试用例通过 → 成功
- 超过最大迭代次数（默认 8 次）→ 失败，输出最后一版代码
- 出现非代码逻辑错误（如内存超限）→ 标记为 Error

#### 输出解析器 (ReActOutputParser)

从 LLM 响应中提取：
- `Thought:` 之后的推理文本
- ` ```python ... ``` ` 中的代码块（若 LLM 未给代码块，触发 fallback：追加一条 user 消息要求重新按格式输出）

将解题代码与测试框架拼接后送入沙盒执行，沙盒结果格式化为上述 Observation 格式。

---

## 3.6 会话日志记录器 (SessionLogger)

### 目标

教学目的：完整记录每次解题过程中所有的 LLM 输入与输出，后续可直接被 Django 读取展示。每次解题生成一个独立 JSON 文件，不覆盖历史记录。

### JSON 文件命名规则

```
logs/
└── {source}_{problem_id}_{timestamp}.json
    例：leetcode_1_20260607_143022.json
        codeforces_852A_20260607_143055.json
```

### JSON 结构设计

```json
{
  "session_id": "uuid-v4",
  "created_at": "2026-06-07T14:30:22Z",
  "problem": {
    "source": "leetcode",
    "problem_id": "1",
    "title": "Two Sum",
    "difficulty": "Easy",
    "tags": ["Array", "Hash Table"],
    "full_text": "题目完整字符串（to_prompt_string 输出）"
  },
  "provider": {
    "type": "ollama",
    "model": "gpt-oss:120b",
    "base_url": "http://localhost:11434/v1",
    "temperature": 0.2
  },
  "phase1_test_generation": {
    "llm_call": {
      "messages": [
        {"role": "system", "content": "..."},
        {"role": "user",   "content": "..."}
      ],
      "response": "...",
      "input_tokens": 512,
      "output_tokens": 380,
      "latency_ms": 1240
    },
    "test_runner_code": "生成的测试运行器代码字符串"
  },
  "phase2_react_iterations": [
    {
      "iteration": 1,
      "llm_call": {
        "messages": [
          {"role": "system",    "content": "..."},
          {"role": "user",      "content": "题目 + 上一次观察"},
          {"role": "assistant", "content": "Thought: ...\nCode:\n```python\n...```"}
        ],
        "response": "Thought: ...\nCode:\n```python...```",
        "input_tokens": 890,
        "output_tokens": 420,
        "latency_ms": 2100
      },
      "parsed_thought": "分析题意，使用哈希表...",
      "parsed_code": "class Solution:\n    def twoSum...",
      "full_executed_code": "完整送入沙盒的代码（solution + tests）",
      "sandbox_result": {
        "stdout": "✓ Case 1\n✓ Case 2\n2/2 passed",
        "stderr": "",
        "exit_code": 0,
        "timed_out": false,
        "execution_ms": 85
      },
      "all_tests_passed": true
    }
  ],
  "final_result": {
    "status": "success",
    "total_iterations": 1,
    "final_code": "class Solution:\n    def twoSum...",
    "total_input_tokens": 1402,
    "total_output_tokens": 800,
    "total_latency_ms": 3340
  }
}
```

### 字段说明

| 字段 | 说明 |
|------|------|
| `session_id` | 每次解题唯一 ID，Django 后续用此关联记录 |
| `problem.full_text` | 发给 LLM 的完整题目字符串，教学时可展示"AI 看到的是什么" |
| `phase1_test_generation.llm_call.messages` | Phase 1 完整对话，含 system + user 消息 |
| `phase2_react_iterations[i].llm_call.messages` | 每轮 ReAct 的完整多轮对话历史 |
| `parsed_thought` | 从 LLM 输出中解析出的推理文本 |
| `parsed_code` | 解析出的纯解题代码（不含测试框架） |
| `full_executed_code` | 实际送入沙盒执行的完整代码 |
| `sandbox_result` | 沙盒执行的原始结果 |
| `final_result.status` | `success` / `max_iterations_reached` / `error` |

### SessionLogger 接口设计

```python
class SessionLogger:
    def __init__(self, problem: Problem, provider_config: ProviderConfig):
        # 初始化 session，生成 session_id，记录题目和 provider 信息

    def log_phase1(self, messages: list, response: str, test_runner_code: str,
                   tokens_in: int, tokens_out: int, latency_ms: int): ...

    def log_iteration(self, iteration: int, messages: list, response: str,
                      thought: str, code: str, full_code: str,
                      sandbox_result: ExecutionResult,
                      tokens_in: int, tokens_out: int, latency_ms: int): ...

    def finalize(self, status: str, final_code: str): ...
    # finalize 时自动写入 logs/ 目录

    def save(self) -> str:
        # 返回写入的文件路径
```

### 与 Django 的约定

- `logs/` 目录结构和 JSON schema 保持稳定，Django 直接读取解析
- `session_id` 作为 Django Model 的主键
- `messages` 字段保留完整对话历史，Django 可逐步播放展示 ReAct 思考过程

---

## 4. 完整数据流

```
用户选题
    │
    ▼
ProblemParser.parse(problem_id, source)
    │ 返回 Problem 对象
    ▼
Phase 1: LLM 生成测试运行器
    │ 输入：problem.to_prompt_string()
    │ 输出：test_runner_code (str)
    ▼
Phase 2: ReAct 循环
    ┌──────────────────────────────────────────┐
    │ LLM → Thought + Code                     │
    │    ↓                                     │
    │ ReActOutputParser.extract(code)          │
    │    ↓                                     │
    │ full_code = solution + tests             │
    │    ↓                                     │
    │ SandboxExecutor.run(full_code)           │
    │    ↓                                     │
    │ ExecutionResult → Observation            │
    │    ↓                                     │
    │ SessionLogger.log_iteration(...)  ←★日志 │
    │    ↓                                     │
    │ 全部通过? ──是──→ 结束                    │
    │    │ 否                                  │
    │    └─────────────────────────────────────┘（最多 8 轮）
    ▼
SessionLogger.finalize() → 写入 logs/*.json  ←★
输出最终代码 + 测试结果报告
```

---

## 5. 目录结构

```
ReAct-AI-Agent/
├── problems/
│   ├── leetcode_problems.json
│   └── codeforces_problems.json
│
├── logs/                            # 每次解题的完整 JSON 日志（Django 读取此目录）
│   └── leetcode_1_20260607_143022.json
│
├── src/
│   ├── logger/
│   │   ├── __init__.py
│   │   └── session_logger.py        # SessionLogger（记录所有 AI 输入输出）
│   │
│   ├── sandbox/
│   │   ├── __init__.py
│   │   ├── executor.py          # SandboxExecutor（Docker 执行）
│   │   └── models.py            # ExecutionResult 数据类
│   │
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py              # BaseLLMProvider 抽象类
│   │   ├── factory.py           # ProviderFactory
│   │   ├── openai_provider.py   # OpenAI 实现
│   │   ├── ollama_provider.py   # Ollama 实现
│   │   └── openrouter_provider.py
│   │
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── models.py            # Problem, Example 数据类
│   │   ├── leetcode_parser.py   # LeetCode JSON → Problem
│   │   └── codeforces_parser.py # Codeforces JSON → Problem
│   │
│   ├── templates/
│   │   ├── __init__.py
│   │   ├── generator.py         # TemplateGenerator
│   │   └── prompts.py           # 所有 Prompt 模板字符串
│   │
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── react_agent.py       # ReAct 主循环
│   │   └── output_parser.py     # ReActOutputParser
│   │
│   ├── config.py                # 读取 config.txt → ProviderConfig / AgentConfig 对象
│   └── main.py                  # 入口：选题 → 解题 → 输出结果
│
├── config.txt                   # Provider 配置占位（后续由 Django 接管）
├── requirements.txt
├── Dockerfile.sandbox           # 沙盒专用镜像
└── REACT_PRD.md                 # 本文档
```

---

## 6. 技术栈

| 层级 | 技术选型 | 说明 |
|------|----------|------|
| 日志记录 | 原生 `json` + `uuid` | 无额外依赖，Django 直接读取 |
| Agent 框架 | LangChain | ReAct 链、Prompt 管理 |
| LLM 接入 | `openai` Python SDK | 统一 OpenAI 兼容接口 |
| 代码执行隔离 | Docker + `docker` Python SDK | 沙盒管理 |
| 数据解析 | Python `json` / `dataclasses` | 轻量，无需额外依赖 |
| 配置管理 | `PyYAML` + `pydantic` | 配置校验 |
| 本地模型 | Ollama | gpt-oss:120b / gpt-oss:20b |

---

## 7. 阶段里程碑

| 阶段 | 内容 | 交付物 |
|------|------|--------|
| M1 | Docker 沙盒 + 基础执行测试 | `executor.py` 可运行 Hello World |
| M2 | Provider 层 + 多后端切换验证 | 三家 Provider 均可正常 chat |
| M3 | 两个 Parser 完成 + 字符串输出正确 | 各解析 10 题人工验证 |
| M4 | Template 生成 + Phase 1 测试用例生成 | 生成可执行测试运行器 |
| M5 | ReAct 主循环 + 端到端打通 | 成功解一道 Easy 题 |
| M6 | 批量测试 + 成功率统计 | 解 50 题并出报告 |
| M7 | Django 接入（独立阶段）| 读取 `logs/` 展示解题过程回放 |

---

## 8. 关键风险与缓解

| 风险 | 缓解方案 |
|------|---------|
| 沙盒逃逸 | `--network none` + `--read-only` + `--security-opt no-new-privileges` + 非 root 用户 |
| 死循环耗尽资源 | Docker `--memory` + Python `signal.alarm` 超时双重保障 |
| LLM 输出不含代码块 | OutputParser 加 fallback：若解析失败，Thought 提示 LLM 重新格式化 |
| Codeforces 题目无模板 | 硬编码 stdin/stdout 通用模板，由 LLM 填充 `solve()` 函数体 |
| Provider 切换兼容性 | 全部统一为 OpenAI `/v1/chat/completions` 协议，仅改 `base_url` + `api_key` |
