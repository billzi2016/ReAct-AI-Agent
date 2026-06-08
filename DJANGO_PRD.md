# Django Web 前端 PRD

## 概述

用 Django + Django Ninja 将现有 ReAct AI Agent 包装为 Web 服务，提供可视化的解题过程演示界面。前端使用 Django Template 渲染，HTML / CSS / JS 三文件分离，通过 SSE（Server-Sent Events）实时流式展示 LLM 推理过程。

---

## 目录结构调整

现有代码整体移入 `ai_agent/` 子目录，Django 项目在根目录：

```
ReAct-AI-Agent/
├── ai_agent/                   # 现有 ReAct 代码（原样迁移）
│   ├── src/
│   ├── problems/
│   ├── logs/                   # 解题日志（JSON）
│   ├── Dockerfile.sandbox
│   └── requirements.txt        # AI 依赖
│
├── manage.py
├── requirements.txt            # Django 依赖（含 ai_agent 依赖合并）
│
├── config/                     # Django 项目配置
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── web/                        # Django App
│   ├─�� api.py                  # Django Ninja 路由
│   ├── views.py                # 页面视图
│   └── templates/
│       └── web/
│           └── index.html      # 唯一页面模板
│
└── static/
    ├── css/
    │   └── main.css
    └── js/
        └─��� main.js
```

---

## 页面布局

整体为两栏布局，无页面跳转，单页应用：

```
┌─────────────────────────────────────────────────────────────────┐
│  ReAct AI Agent                          [● Ollama: connected]  │  ← 顶栏
├──────────────────┬──────────────────────────────────────────────┤
│                  │                                              │
│   题库面板        │   过程面板                                    │
│   （左侧）        │   （右侧）                                    │
│                  │                                              │
│  ▾ LeetCode      │   ┌──────────────────────────────────────┐  │
│    ▾ Medium      │   │ <think>                              │  │
│      #3  (M)     │   │ 灰色 bubble，推理链内容...             │  │
│      #5  (M)     │   │ </think>                             │  │
│    ▾ Hard        │   └──────────────────────────────────────┘  │
│      #23 (H)     │                                              │
│      #42 (H)     │   ┌──────────────────────────────────────┐  │
│                  │   │ [Phase 1]  生成测试框架                 │  │
│  ▾ Codeforces    │   │ 蓝色 bubble，测试代码生成过程...         │  │
│    #519/A  800   │   └─��────────────────────────────────────┘  │
│    #665/C  1300  │                                              │
│    #1099/F 2400  │   ┌──────────────────────────────────────┐  ��
│                  │   │ [Phase 2 · Round 1]  ReAct 解题       │  │
│                  │   │ 绿色 bubble，Thought + 代码块...        │  │
│                  │   └──────────────────────────────────────┘  │
│                  │                                              │
│                  │   ┌──────────────────────────────────────┐  │
│                  │   │ [Phase 2 · Round 2]  修正             │  │
│                  │   │ ...                                  │  │
│                  │   └──────────────────────────────────────┘  │
│                  │                                [▶ 运行]      │
└──────────────────┴──────────────────────────────────────────────┘
```

---

## 左侧题库面板

### LeetCode

- 按 `frontend_id`（题号）升序排列
- 只展示 **Medium** 和 **Hard**（过滤掉 Easy）
- 难度标签颜色：
  - Medium：`#F5A623`（橙色）
  - Hard：`#D0021B`（红色）
- 每行格式：`#<题号>  <题目标题>  [M] / [H]`
- 分组折叠：Medium 折叠组 / Hard 折叠组，默认展开

### Codeforces

- 按 `rating` 升序排列，无 rating 的排末尾
- 难度用 rating 数值标签，颜色按区间渐变：
  - ≤ 1200：灰色 `#9E9E9E`
  - 1201–1600：绿色 `#4CAF50`
  - 1601–1900：蓝色 `#2196F3`
  - 1901–2200：紫色 `#9C27B0`
  - 2201–2400：橙色 `#FF9800`
  - ≥ 2401：红色 `#F44336`
- 每行格式：`<id>  <题目标题>  [rating]`

### 题目状态

- **已有日志**（`logs/` 下存在对应 JSON）：显示绿色 ✓ 勾，点击题目右侧直接加载历史日志，展示在过程面板
- **未运行**：点击题目后，右侧过程面板清空，底部出现 **▶ 运行** 按钮
- 当前选中题目高亮显示

---

## 右侧过程面板

### Bubble 类型与样式

| 类型 | 触发条件 | 标题前缀 | 背景色 |
|------|---------|---------|-------|
| Think | `<think>...</think>` 内容 | _(无标题，内容用斜体灰色)_ | `#F5F5F5` 灰色 |
| Phase 1 | Phase 1 LLM 输出 | `[Phase 1]  生成测试框架` | `#E3F2FD` 蓝色 |
| Phase 2 Round N | 每轮 ReAct 迭代 | `[Phase 2 · Round N]  ReAct 解题` | `#E8F5E9` 绿色 |
| Observation | 沙盒执行结果 | `[观察]  Round N 执行结果` | `#FFF8E1` 黄色 |
| 成功 | 全部通过 | `[完成]  N 轮解题成功` | `#E8F5E9` 绿色加粗 |
| 失败 | 超出最大轮次 | `[未解出]  已达最大迭代轮次` | `#FFEBEE` 红色 |

### 内容渲染

- **Markdown 渲染**：使用 [marked.js](https://marked.js.org/)（CDN 引入），所有 bubble 内容经 `marked.parse()` 渲染
- **代码块**：使用 [highlight.js](https://highlightjs.org/)（CDN 引入）做语法高亮，Python 主题
- **Think 内容**：字体颜色 `#9E9E9E`，斜体，`<think>` / `</think>` 标记本身不显示
- **流式追加**：SSE 推送的每个 chunk 直接 append 到当前 bubble 的文本缓冲，每次 append 后重新调用 `marked.parse()` 渲染整个 bubble（防止 markdown 截断渲染错误）

### 运行状态

- 运行中：▶ 按钮变为 **◼ 停止**（预留，暂不实现中断）
- Phase 1 完成后自动滚动到最新 bubble
- 全部完成后底部显示总结：通过/失败、总轮次、总 token 数

---

## 顶栏 Ollama 健康检测

- 位置：右上角
- 显示：`● Ollama: connected` / `● Ollama: offline`
- 颜色：绿色（connected）/ 红色（offline）
- 检测方式：前端每 15 秒轮询一次 `/api/health` 接口
- `/api/health` 后端：向 Ollama 的 `http://localhost:11434/api/tags` 发起请求，200 即 connected

---

## API 接口（Django Ninja）

### `GET /api/problems`

返回题库列表（从 `problems/` JSON 文件加载）：

```json
{
  "leetcode": [
    { "id": "3", "title": "Longest Substring Without Repeating Characters", "difficulty": "Medium", "has_log": true }
  ],
  "codeforces": [
    { "id": "519/A", "title": "A and B and Chess", "rating": 900, "has_log": false }
  ]
}
```

### `GET /api/log/{source}/{problem_id}`

加载已有日志，返回完整 JSON（对应 `logs/` 下的文件）。

`problem_id` 中 `/` 编码为 `__`（如 `519__A`）。

### `GET /api/health`

```json
{ "ollama": true, "model": "gpt-oss:120b" }
```

### `GET /api/solve/{source}/{problem_id}`（SSE 流式）

触发解题，以 SSE 流式返回事件：

```
Content-Type: text/event-stream

data: {"type": "think_chunk", "content": "分析题目..."}
data: {"type": "phase", "phase": 1, "round": null}
data: {"type": "content_chunk", "content": "```python\n..."}
data: {"type": "phase", "phase": 2, "round": 1}
data: {"type": "observation", "round": 1, "content": "=== 执行结果 ===..."}
data: {"type": "done", "status": "success", "iterations": 2, "log_path": "logs/..."}
data: {"type": "error", "message": "..."}
```

事件类型说明：
- `think_chunk`：reasoning 内容片段（流式），在灰色 bubble 追加
- `phase`：切换当前 bubble（Phase 1 或 Phase 2 Round N）
- `content_chunk`：正文内容片段（流式），在当前 phase bubble 追加
- `observation`：沙盒执行结果（一次性发送完整内容）
- `done`：解题结束
- `error`：异常

---

## 前端实现要点

### index.html

- 引入 marked.js、highlight.js（CDN）
- 引入 `main.css`、`main.js`（`{% static %}`）
- 三栏结构：顶栏 + 左侧题库 + 右侧过程面板
- 过程面板底部固定运行按钮区域

### main.css

- 整体深色/浅色主题（浅色为主）
- 左侧面板固定宽度 280px，可滚动
- 右侧过程面板占满剩余宽度，内容区可滚动，新内容自动滚动到底部
- Bubble 卡片：圆角 8px，左侧 4px 色条区分类型，`box-shadow` 轻投影
- Think bubble：字体小一号，斜体，颜色 `#9E9E9E`
- 代码块：`monospace`，深色背景，highlight.js 主题 `github-dark`
- 难度标签：小圆角 pill 样式，字体加粗

### main.js

- `loadProblems()`：页面加载时请求 `/api/problems`，渲染左侧题库
- `selectProblem(source, id)`：点击题目时判断 `has_log`，有则加载日志渲染，无则显示运行按钮
- `renderLog(logJson)`：将历史日志 JSON 按 bubble 规则完整渲染到过程面板（等同于回放）
- `runSolve(source, id)`：打开 `EventSource`，监听 SSE 事件，按类型实时渲染 bubble
- `appendChunk(bubbleEl, chunk)`：追加文本 chunk 到 bubble，重新 `marked.parse()` 并更新 DOM
- `pollHealth()`：每 15s 轮询 `/api/health`，更新右上角状态

---

## 依赖新增

```
django>=4.2
django-ninja>=1.0
```

marked.js 和 highlight.js 通过 CDN 引入，不作为 npm 依赖。

---

## 不在本期实现

- 停止正在运行的任务（`◼ 停止` 按钮仅占位）
- 多题同时运行
- 用户认证
- 数据库持久化（日志直接读写 JSON 文件）
- 移动端适配
