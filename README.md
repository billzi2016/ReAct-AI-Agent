# ReAct AI 算法解题系统

基于 **ReAct（Reasoning + Acting）** 框架的全自动算法解题 Agent。

自动读取 LeetCode / Codeforces 题目 → 生成测试用例 → 在 Docker 隔离沙盒中循环写代码、执行、观察报错、修复，直到测试全部通过。所有 LLM 输入输出完整记录到 `logs/` 供教学展示。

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
# 使用本地 Ollama
PROVIDER_TYPE=ollama
PROVIDER_MODEL=gpt-oss:120b
PROVIDER_BASE_URL=http://localhost:11434/v1

# 或使用 OpenAI
# PROVIDER_TYPE=openai
# PROVIDER_MODEL=gpt-4o
# PROVIDER_API_KEY=sk-xxxxxxxx

# 选择要解的题目
PROBLEM_SOURCE=leetcode
PROBLEM_IDS=1,2,3
```

### 3. 构建 Docker 沙盒镜像

```bash
docker build -f Dockerfile.sandbox -t react-agent-sandbox:latest .
```

### 4. 下载题库（二选一）

题库 JSON 不随代码仓库分发，需手动下载放入 `problems/` 目录：

```bash
mkdir -p problems

# LeetCode（~19MB）
curl -L https://raw.githubusercontent.com/neenza/leetcode-problems/master/merged_problems.json \
  -o problems/leetcode_problems.json

# Codeforces（使用官方 API + HuggingFace open-r1/codeforces 数据集）
# 参考 README 底部的题库说明
```

---

## 运行

### 按 `.env` 配置解题

```bash
python src/main.py
```

### 运行测试集（LeetCode Hard ×5 + Codeforces ×5，带进度条）

```bash
python tests/test_problems.py
```

输出示例：

```
════════════════════════════════════════════════════════════
  ReAct AI 解题测试
  LeetCode Hard ×5  |  Codeforces ×5  |  共 10 题

  Provider : ollama / gpt-oss:120b
  最大轮次 : 8  |  沙盒超时 : 10s

[████████████████████░░░░░░░░░░░░░░░░░░░░] 5/10 ✓ [LC] Stone Game VIII          elapsed=312s  eta=298s

════════════════════════════════════════════════════════════
  测试汇总
  通过率：7/10  (70%)

  ── LeetCode Hard ──
  ✓  [1872    ] Stone Game VIII                             难度:Hard    success (2轮)
  ✓  [1862    ] Sum of Floored Pairs                        难度:Hard    success (3轮)
  △  [2286    ] Booking Concert Tickets in Groups           难度:Hard    max_iterations_reached (8轮)
  ...
```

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
│   ├── sandbox/            # Docker 隔离执行
│   ├── providers/          # LLM Provider（Ollama / OpenAI / OpenRouter）
│   ├── parsers/            # 题目解析器（LeetCode / Codeforces）
│   ├── templates/          # Prompt 模板 + 测试框架生成
│   ├── agent/              # ReAct 主循环 + 输出解析
│   └── logger/             # 解题过程 JSON 日志记录
│
└── tests/
    └── test_problems.py    # 端对端测试（LC Hard ×5 + CF ×5）
```

---

## 解题流程

```
Phase 1  题目 → LLM 生成测试框架（含示例 + 边界 case）
           ↓
Phase 2  ReAct 循环（最多 8 轮）
           Thought：分析题意 / 报错原因
           Action：写解题代码
           Observation：Python 报错详情 + 各 case 通过情况
           ↓ 全部通过
         输出最终代码 + 写入 logs/*.json
```

---

## Provider 切换

只需修改 `.env`，代码不用动：

| Provider | 配置示例 |
|----------|---------|
| Ollama 本地 | `PROVIDER_TYPE=ollama` `PROVIDER_MODEL=gpt-oss:120b` |
| OpenAI | `PROVIDER_TYPE=openai` `PROVIDER_MODEL=gpt-4o` `PROVIDER_API_KEY=sk-xxx` |
| OpenRouter | `PROVIDER_TYPE=openrouter` `PROVIDER_MODEL=anthropic/claude-3-5-sonnet` `PROVIDER_API_KEY=sk-or-xxx` |

---

## 日志格式

每次解题在 `logs/` 生成一个 JSON，记录完整的 LLM 对话过程：

```json
{
  "session_id": "uuid",
  "problem": { "title": "Two Sum", "difficulty": "Easy" },
  "provider": { "model": "gpt-oss:120b" },
  "phase1_test_generation": {
    "llm_call": { "messages": [...], "response": "..." }
  },
  "phase2_react_iterations": [
    {
      "iteration": 1,
      "parsed_thought": "使用哈希表...",
      "parsed_code": "class Solution:...",
      "sandbox_result": { "stdout": "6/6 passed", "exit_code": 0 },
      "all_tests_passed": true
    }
  ],
  "final_result": { "status": "success", "total_iterations": 1 }
}
```

---

## 题库说明

题库文件体积较大，不随代码分发，需手动下载：

- **LeetCode**：来自 [neenza/leetcode-problems](https://github.com/neenza/leetcode-problems)，含 2913 题（含题目描述、代码模板、示例）
- **Codeforces**：来自 [open-r1/codeforces](https://huggingface.co/datasets/open-r1/codeforces)（HuggingFace），含 1738 题（含完整题目描述、输入输出格式）
