# ReAct AI 算法解题系统

基于 **ReAct（Reasoning + Acting）** 框架的全自动算法解题 Agent。

读取 LeetCode / Codeforces 题目 → 生成测试用例 → 在 Docker 隔离沙盒中循环写代码、执行、观察报错、修复，直到全部测试通过。LLM 的推理过程（thinking）和输出内容均实时流式打印，所有输入输出完整记录到 `logs/` 供调试和教学展示。

整体架构遵循标准 **TDD / CI-CD** 流程：Phase 1 先写测试（对应"红"阶段），Phase 2 再写代码让测试通过（对应"绿"阶段），Docker 沙盒充当 CI 执行器，每轮迭代即一次 pipeline 触发。测试用例分为**开放用例**（样例，模型可见）和**隐藏用例**（边界，模型不可见），与真实 CI 中开发者看得到的 unit test 和流水线上额外的 integration test 逻辑一致——防止模型针对可见用例硬编码，强迫它写真正通用的算法。

---

## 环境要求

- Python 3.11+
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)（必须处于运行状态）
- [Ollama](https://ollama.com/)（本地模型）或 OpenAI / OpenRouter API Key

---

## 快速开始

### 1. 克隆并安装依赖

```bash
git clone <repo-url>
cd ReAct-AI-Agent
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入你的配置：

```env
PROVIDER_TYPE=ollama
PROVIDER_MODEL=gpt-oss:120b
PROVIDER_BASE_URL=http://localhost:11434/v1

PROBLEM_SOURCE=leetcode
PROBLEM_IDS=1,2,3
```

### 3. 构建 Docker 沙盒镜像

```bash
docker build -f Dockerfile.sandbox -t react-agent-sandbox:latest .
```

### 4. 下载题库

LeetCode 题库 JSON 不随仓库提供，请大家自行下载后放到 `problems/` 目录。

**LeetCode**（~19MB）：
```bash
curl -L https://raw.githubusercontent.com/neenza/leetcode-problems/master/merged_problems.json \
  -o problems/leetcode_problems.json
```

**Codeforces**（完整题面约数百 MB，需安装 `datasets` 库）：
```bash
pip install datasets

python3 - <<'EOF'
from datasets import load_dataset
import json

ds = load_dataset("open-r1/codeforces", split="train")
problems = [row for row in ds]
with open("problems/codeforces_problems.json", "w") as f:
    json.dump({"count": len(problems), "problems": problems}, f, ensure_ascii=False)
print(f"已下载 {len(problems)} 题")
EOF
```

> 磁盘占用参考：本仓库附带的子集 4.2MB（1738 题）；完整题面数据集约数百 MB；  
> `open-r1/codeforces-submissions`（含提交记录）35 个分片共约 5GB；  
> 测试用例原始数据（`test_cases_*.parquet`）约 110GB，本项目不使用。

### 5. 运行

```bash
# 按 .env 配置解题
python src/main.py

# 运行测试集（LeetCode Hard ×5 + Codeforces ×5，逐题流式输出）
python tests/test_problems.py
```

---

## 完整流程

```
┌─────────────────────────────────────────────────────────┐
│  Phase 1：生成测试框架（单次 LLM 调用）                   │
│                                                          │
│  think=high，流式打印推理过程                             │
│  输入：题目描述 + 代码模板（LeetCode）                    │
│  输出：可执行的 Python 测试框架代码                       │
│        含示例用例 + 2~3 个边界用例（期望值经手工推导验证）  │
│                                                          │
│  完成后立即落盘：logs/<source>_<id>_<timestamp>.json      │
└─────────────────────────┬───────────────────────────────┘
                          │ test_runner 固定下来
┌─────────────────────────▼───────────────────────────────┐
│  Phase 2：ReAct 解题循环（最多 8 轮）                     │
│                                                          │
│  全程 think=high，max_output=32k，流式打印                │
│                                                          │
│  ① LLM 输出 Thought（推理） + 代码块                      │
│  ② 解析代码块                                            │
│  ③ 拼装：header imports + 解题代码 + test_runner          │
│  ④ Docker 沙盒执行（隔离，无网络，10s 超时）               │
│  ⑤ 格式化 Observation（报错 + 测试通过情况 + 带行号代码）  │
│  ⑥ 每轮结束后立即落盘                                    │
│  ⑦ 追加到消息历史，进入下一轮                             │
│                                                          │
│  全部测试通过 → 结束                                      │
└─────────────────────────────────────────────────────────┘
```

---

## 流式输出与推理可见性

### Ollama（gpt-oss 模型）

gpt-oss 模型的推理过程通过 `/v1` OpenAI 兼容接口的 `delta.reasoning` 字段返回，与最终回答内容分离。流式输出时，推理部分用 `<think>` 标记包裹，可在终端直接看到完整思考链：

```
<think>
题目要求找出前缀和中的最大值...
考虑 DP：设 dp[i] 为以 stones[i] 结尾的最大得分...
边界：只有一块石头时，答案为 prefix[1]...
</think>
Thought: 使用后缀 DP，时间 O(n)，空间 O(1)...
Action: write_code
```python
class Solution:
    def stoneGameVIII(self, stones: List[int]) -> int:
        ...
```
```

### OpenAI / OpenRouter

这两个 Provider 不返回 `reasoning` 字段，流式输出只包含正文内容。

### 消息历史

LLM 的 `reasoning`（thinking）内容**不**写回消息历史，只有 `content`（正文）追加到 `messages`，避免无效 token 浪费上下文。`reasoning` 单独保存到日志中供调试。

---

## LLM 上下文内容（每轮送入的 messages）

### messages[0] — system（永远保留）

```
你是一个算法专家，使用 ReAct 框架解题。
目标：写出时间和空间复杂度最优的解法。
格式要求：
  Thought: <推理>
  Action: write_code
  ```python
  <代码>
  ```
解题代码规则：LeetCode 只写 Solution 类，Codeforces 只写 solve() 函数...
```

约 **300 token**（固定）

---

### messages[1] — user 初始消息（永远保留）

```
题目：
  标题 / 难度 / 标签
  题目描述（constraints、examples）

测试框架（已固定）：
  ```python
  sol = Solution()
  assert sol.xxx(...) == expected   # case 1
  assert sol.xxx(...) == expected   # case 2（边界）
  ...
  print("N/M passed")
  ```

请开始解题，要求最优复杂度...
```

约 **500~3000 token**（取决于题目长度）

---

### messages[2..N] — 迭代历史（从旧到新，超限时从最旧开始裁剪）

每轮追加 **2 条消息**：

**assistant 消息**（模型上一轮的回答，仅 content，不含 reasoning）：
```
Thought: 使用哈希表，O(n) 时间复杂度...

Action: write_code
```python
class Solution:
    def twoSum(self, nums, target):
        seen = {}
        for i, v in enumerate(nums):
            if target - v in seen:
                return [seen[target - v], i]
            seen[v] = i
```
```

**user 观察消息**（沙盒执行结果）：

*有报错时：*
```
=== 执行结果（第 N 轮）===
[状态] 运行出错

[Python 错误]
Traceback (most recent call last):
  File "<string>", line 12, in twoSum
KeyError: ...

[测试结果]
✗ Case 1: 期望=[0,1] 实际=None

[你的代码（含行号，对应 Traceback）]
   5 | class Solution:
   6 |     def twoSum(self, nums, target):
  12 |         return seen[target]   ← line 12 对应 Traceback
```

*测试未全通过时：*
```
[状态] 测试未全通过

[测试结果]
✓ Case 1: basic case
✗ Case 2: 期望=[1,0] 实际=[0,1]
3/5 passed
```

约 **200~1000 token**

---

### 上下文裁剪策略

- 上下文窗口：**128,000 token**（使用 128000 而非 131072：`cl100k` tokenizer 计数与模型实际有偏差，留足余量）
- 每次调用为输出预留 **32k token**，输入最多可用 ~96k
- 裁剪规则：messages[0]（system）和 messages[1]（题目）**永远保留**，从最旧的迭代消息对开始删，至少保留最近 2 轮
- Token 计数：使用 `tiktoken cl100k_base`

---

### think 策略

全程固定使用 `think=high`，Phase 1 和 Phase 2 均一致：

| 阶段 | think_level | max_output_tokens |
|------|-------------|-------------------|
| Phase 1（测试生成）| high | 32,768 |
| Phase 2（每轮解题）| high | 32,768 |

`think_level` 通过 Ollama API 的 `extra_body={"think": True, "think_level": "high"}` 传入，触发 gpt-oss 模型深度推理链。

---

## 沙盒执行

Docker 容器完全隔离，每次执行：

```
header imports（typing、collections、heapq 等）   ← 固定 4 行（line 1-4）
solution_code（模型写的解题代码）                  ← 从 line 5 开始
                                                  ← Traceback 行号对应此处
# ===== 测试框架 =====
test_runner（Phase 1 生成，固定不变）
```

- 无网络访问（`--network none`）
- 内存 / CPU 限制
- 非 root 用户运行
- 超时 10 秒（TLE 说明算法复杂度不对，模型应换思路）

---

## 日志格式

日志**增量落盘**：Phase 1 结束后立即写入文件，每轮迭代结束后追加写入。进程意外中断时，已完成的阶段不会丢失。

```json
{
  "session_id": "uuid",
  "problem": { "title": "Two Sum", "source": "leetcode" },
  "provider": { "model": "gpt-oss:120b" },
  "phase1_test_generation": {
    "llm_call": {
      "messages": [{"role": "system", ...}, {"role": "user", ...}],
      "response": "测试框架代码...",
      "reasoning": "先分析题目要求...",
      "input_tokens": 500,
      "output_tokens": 300
    },
    "test_runner_code": "sol = Solution()..."
  },
  "phase2_react_iterations": [
    {
      "iteration": 1,
      "think_level": "high",
      "llm_call": {
        "response": "Thought: ... ```python ...```",
        "reasoning": "考虑用哈希表...",
        "input_tokens": 1200,
        "output_tokens": 800
      },
      "observation_sent": "=== 执行结果 ===...",
      "parsed_thought": "使用哈希表...",
      "parsed_code": "class Solution:...",
      "sandbox_result": { "stdout": "5/5 passed", "exit_code": 0 },
      "all_tests_passed": true
    }
  ],
  "final_result": {
    "status": "success",
    "total_iterations": 1,
    "total_input_tokens": 1700,
    "total_output_tokens": 1100
  }
}
```

> `reasoning` 字段记录模型的推理链（thinking），仅供调试，**不**写回消息历史。  
> 回放完整对话：`phase1.messages + iter1[response, observation] + iter2[...] + ...`

---

## Provider 切换

只需修改 `.env`，代码不用动：

| Provider | 配置示例 |
|----------|---------|
| Ollama 本地 | `PROVIDER_TYPE=ollama` `PROVIDER_MODEL=gpt-oss:120b` |
| OpenAI | `PROVIDER_TYPE=openai` `PROVIDER_MODEL=gpt-4o` `PROVIDER_API_KEY=sk-xxx` |
| OpenRouter | `PROVIDER_TYPE=openrouter` `PROVIDER_MODEL=anthropic/claude-3-5-sonnet` `PROVIDER_API_KEY=sk-or-xxx` |

底层统一使用 `openai` Python SDK（Ollama 和 OpenRouter 均兼容 OpenAI 接口）。  
`reasoning`（thinking）字段仅 Ollama gpt-oss 模型返回；OpenAI / OpenRouter 留空。

---

## 项目结构

```
ReAct-AI-Agent/
├── .env                    # 本地配置（不入库）
├── .env.example            # 配置模板
├── Dockerfile.sandbox      # Docker 沙盒镜像
├── requirements.txt
│
├── problems/               # 题库 JSON（不入库，手动下载）
│   ├── leetcode_problems.json
│   └── codeforces_problems.json
│
├── logs/                   # 解题日志（入库，供教学展示）
│   └── leetcode_1_20260607_143022.json
│
├── src/
│   ├── config.py           # 读取 .env → 配置对象
│   ├── main.py             # 主入口
│   ├── agent/
│   │   ├── react_agent.py  # ReAct 主循环（Phase 2）
│   │   └── output_parser.py# 解析 Thought + 代码块
│   ├── providers/          # LLM Provider（Ollama / OpenAI / OpenRouter）
│   │   ├── base.py         # LLMResponse（含 reasoning 字段）
│   │   ├── ollama_provider.py   # 流式 + reasoning 捕获（delta.reasoning）
│   │   ├── openai_provider.py
│   │   └── openrouter_provider.py
│   ├── parsers/            # 题目解析器（LeetCode / Codeforces）
│   ├── sandbox/            # Docker 隔离执行
│   ├── templates/
│   │   ├── generator.py    # Phase 1 测试框架生成（think=high + 流式）
│   │   └── prompts.py      # 所有 Prompt 模板
│   ├── logger/
│   │   └── session_logger.py   # 增量落盘日志（每阶段后立即写盘）
│   └── utils/
│       └── context_manager.py  # tiktoken token 计数 + 消息裁剪
│
└── tests/
    └── test_problems.py    # 端对端测试（LC Hard ×5 + CF ×5，流式输出）
```

---

## 题库说明

题库文件已随仓库分发，克隆后即可直接使用：

- **题目 JSON**：`leetcode_problems.json`，来源 [neenza/leetcode-problems](https://github.com/neenza/leetcode-problems)，请大家自行下载 `merged_problems.json` 并保存为 `problems/leetcode_problems.json`。
- **Codeforces**：来自 [open-r1/codeforces](https://huggingface.co/datasets/open-r1/codeforces)（HuggingFace），完整数据集含 10k+ 题，本项目使用其中 1738 题的子集（仅题面描述，不含测试用例数据）

Each problem JSON file contains the following fields:

- `title`: The name of the problem (e.g., "Container With Most Water").
- `problem_id`: The internal problem ID (string).
- `frontend_id`: The LeetCode frontend ID (string).
- `difficulty`: The difficulty level (Easy, Medium, or Hard).
- `problem_slug`: The URL-friendly name (e.g., container-with-most-water).
- `topics`: Array of topic tags (e.g., Array, Two Pointers).
- `description`: The full problem statement, usually in Markdown format.
- `examples`: Array of example objects, each with `example_num`, `example_text`, and `images`.
- `constraints`: Array of constraints or limits for the problem.
- `follow_ups`: Array of follow-up questions (if any).
- `hints`: Array of hints for solving the problem.
- `code_snippets`: Object containing starter code for various languages (e.g., python, cpp, java, etc.).
- `solutions`: HTML string containing editorial content for some problems.
- Some fields (like `solutions`, `images`, `follow_ups`) may be missing for certain problems.
