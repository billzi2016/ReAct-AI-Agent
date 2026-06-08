/* ── marked.js 配置 ───────────────────────────────────────────── */
marked.setOptions({
  highlight: (code, lang) => {
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, { language: lang }).value;
    }
    return hljs.highlightAuto(code).value;
  },
  breaks: true,
  gfm: true,
});

/* ── 状态 ─────────────────────────────────────────────────────── */
let currentSource   = null;
let currentProblemId = null;
let currentEventSource = null;
let isRunning = false;

/* ── 工具 ─────────────────────────────────────────────────────── */
function encodePid(pid) {
  return pid.replace(/\//g, "__");
}

function cfRatingClass(rating) {
  if (!rating)          return "rating-grey";
  if (rating <= 1200)   return "rating-grey";
  if (rating <= 1600)   return "rating-green";
  if (rating <= 1900)   return "rating-blue";
  if (rating <= 2200)   return "rating-purple";
  if (rating <= 2400)   return "rating-orange";
  return "rating-red";
}

function scrollBottom() {
  const el = document.getElementById("process-content");
  el.scrollTop = el.scrollHeight;
}

/* ── Ollama Health ────────────────────────────────────────────── */
async function pollHealth() {
  try {
    const resp = await fetch("/api/health");
    const data = await resp.json();
    const dot  = document.getElementById("health-dot");
    const text = document.getElementById("health-text");
    if (data.ollama) {
      dot.className  = "health-dot online";
      text.textContent = "Ollama: 在线";
    } else {
      dot.className  = "health-dot offline";
      text.textContent = "Ollama: 离线";
    }
  } catch {
    const dot = document.getElementById("health-dot");
    dot.className   = "health-dot offline";
    document.getElementById("health-text").textContent = "Ollama: 离线";
  }
}
pollHealth();
setInterval(pollHealth, 15000);

/* ── 题库加载 ─────────────────────────────────────────────────── */
async function loadProblems() {
  const resp = await fetch("/api/problems");
  const data = await resp.json();

  renderLCList(data.leetcode || []);
  renderCFList(data.codeforces || []);
}

function renderLCList(problems) {
  const mediumList = document.getElementById("lc-medium-list");
  const hardList   = document.getElementById("lc-hard-list");
  mediumList.innerHTML = "";
  hardList.innerHTML   = "";

  for (const p of problems) {
    const li = makeProblemItem("leetcode", p.id, `#${p.id}`, p.title, p.has_log, null);
    if (p.difficulty === "Medium") mediumList.appendChild(li);
    else                            hardList.appendChild(li);
  }
}

function renderCFList(problems) {
  const list = document.getElementById("cf-list");
  list.innerHTML = "";
  for (const p of problems) {
    const ratingLabel = p.rating ? String(p.rating) : "?";
    const li = makeProblemItem("codeforces", p.id, p.id, p.title, p.has_log, p.rating);
    list.appendChild(li);
  }
}

function makeProblemItem(source, pid, numLabel, title, hasLog, rating) {
  const li = document.createElement("li");
  li.className = "problem-item";
  li.dataset.source = source;
  li.dataset.pid    = pid;

  const num = document.createElement("span");
  num.className   = "problem-num";
  num.textContent = numLabel;

  const titleEl = document.createElement("span");
  titleEl.className   = "problem-title";
  titleEl.textContent = title;
  titleEl.title       = title;

  const statusEl = document.createElement("span");
  statusEl.className = "problem-status" + (hasLog ? " done" : "");
  statusEl.textContent = hasLog ? "✓" : "";

  // CF rating badge (在 num 之后插)
  li.appendChild(num);
  if (rating !== null) {
    const badge = document.createElement("span");
    badge.className   = `rating-badge ${cfRatingClass(rating)}`;
    badge.textContent = rating || "?";
    li.appendChild(badge);
  }
  li.appendChild(titleEl);
  li.appendChild(statusEl);

  li.addEventListener("click", () => selectProblem(source, pid, title, hasLog));
  return li;
}

/* ── 题目选择 ─────────────────────────────────────────────────── */
async function selectProblem(source, pid, title, hasLog) {
  if (isRunning) return;

  // 高亮选中项
  document.querySelectorAll(".problem-item").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(`.problem-item[data-source="${source}"][data-pid="${pid}"]`)
    .forEach(el => el.classList.add("active"));

  currentSource    = source;
  currentProblemId = pid;

  clearProcess();

  // 先展示题目详情
  const encoded = encodePid(pid);
  try {
    const resp = await fetch(`/api/problem/${source}/${encoded}`);
    const p    = await resp.json();
    renderProblemBubble(p);
  } catch (e) {
    addBubble("fail", null, null, `加载题目失败：${e}`);
  }

  // footer
  const footer = document.getElementById("process-footer");
  const infoEl = document.getElementById("problem-info");
  const runBtn = document.getElementById("run-btn");
  footer.style.display = "flex";
  infoEl.innerHTML = `<strong>${title}</strong> &nbsp;·&nbsp; ${source === "leetcode" ? "LeetCode" : "Codeforces"} #${pid}`;
  runBtn.textContent = "▶ 运行";
  runBtn.disabled    = false;
  runBtn.className   = "run-btn";

  if (hasLog) {
    await loadLog(source, pid);
  }
}

/* ── 题目详情 bubble ──────────────────────────────────────────── */
function renderProblemBubble(p) {
  const lines = [];

  // 标题行
  const src  = p.source === "leetcode" ? "LeetCode" : "Codeforces";
  const diff = p.source === "leetcode"
    ? `<span class="diff-badge ${p.difficulty.toLowerCase()}">${p.difficulty}</span>`
    : `<span class="rating-badge ${cfRatingClass(p.difficulty)}">${p.difficulty}</span>`;
  const tags = (p.tags || []).map(t => `\`${t}\``).join("  ");

  let md = `## ${src} #${p.id} · ${p.title}\n\n`;
  md += `**难度** ${p.difficulty}`;
  if (p.tags && p.tags.length) md += `　　**标签** ${tags}`;
  md += "\n\n---\n\n";

  if (p.description) md += `${p.description}\n\n`;

  if (p.input_format)  md += `**输入格式**\n\n${p.input_format}\n\n`;
  if (p.output_format) md += `**输出格式**\n\n${p.output_format}\n\n`;

  if (p.examples && p.examples.length) {
    p.examples.forEach((ex, i) => {
      md += `**示例 ${i + 1}**\n\n`;
      md += `\`\`\`\nInput:\n${ex.input}\n\nOutput:\n${ex.output}\n\`\`\`\n\n`;
    });
  }

  if (p.constraints) md += `**约束条件**\n\n${p.constraints}\n\n`;
  if (p.note)        md += `**说明**\n\n${p.note}\n\n`;

  const bubble = addBubble("problem", null, null, "");
  setBubbleContent(bubble, md);
  scrollBottom();
}

/* ── 日志回放 ─────────────────────────────────────────────────── */
async function loadLog(source, pid) {
  const encoded = encodePid(pid);
  const resp    = await fetch(`/api/log/${source}/${encoded}`);
  if (!resp.ok) return;
  clearSolveBubbles();
  const log = await resp.json();
  replayLog(log);
}

function replayLog(log) {
  const phase1 = log.phase1_test_generation;
  if (phase1) {
    if (phase1.llm_call?.reasoning) {
      addBubble("think", null, null, phase1.llm_call.reasoning);
    }
    addBubble("phase1", 1, null, phase1.llm_call?.response || "");
  }

  const iters = log.phase2_react_iterations || [];
  for (const iter of iters) {
    if (iter.llm_call?.reasoning) {
      addBubble("think", null, null, iter.llm_call.reasoning);
    }
    addBubble("phase2", 2, iter.iteration, iter.llm_call?.response || "");
    if (iter.observation_sent) {
      addBubble("observation", null, iter.iteration, iter.observation_sent);
    }
  }

  const final = log.final_result;
  if (final) {
    const type   = final.status === "success" ? "done" : "fail";
    const msg    = final.status === "success"
      ? `✓ 解题成功，共 ${final.total_iterations} 轮`
      : `✗ 未解出，已达最大迭代轮次（${final.total_iterations} 轮）`;
    addBubble(type, null, null, msg);
  }

  scrollBottom();
}

/* ── SSE 运行 ─────────────────────────────────────────────────── */
function runSolve() {
  if (isRunning || !currentSource || !currentProblemId) return;

  clearSolveBubbles();
  isRunning = true;
  const runBtn = document.getElementById("run-btn");
  runBtn.textContent = "◼ 运行中...";
  runBtn.disabled    = true;
  runBtn.className   = "run-btn running";

  const encoded = encodePid(currentProblemId);
  const url     = `/api/solve/${currentSource}/${encoded}`;
  const es      = new EventSource(url);
  currentEventSource = es;

  let currentBubble = null;
  let currentPhase  = null;
  let currentRound  = null;

  es.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);

    if (msg.type === "phase") {
      currentPhase = msg.phase;
      currentRound = msg.round;
      const kind   = msg.phase === 1 ? "phase1" : "phase2";
      currentBubble = addBubble(kind, msg.phase, msg.round, "");
      scrollBottom();
    }

    else if (msg.type === "think") {
      addBubble("think", null, null, msg.content);
      scrollBottom();
    }

    else if (msg.type === "content") {
      if (currentBubble) {
        setBubbleContent(currentBubble, msg.content);
      } else {
        const kind = currentPhase === 1 ? "phase1" : "phase2";
        currentBubble = addBubble(kind, currentPhase, currentRound, msg.content);
      }
      scrollBottom();
    }

    else if (msg.type === "observation") {
      addBubble("observation", null, msg.round, msg.content);
      scrollBottom();
    }

    else if (msg.type === "done") {
      const type = msg.status === "success" ? "done" : "fail";
      const text = msg.status === "success"
        ? `✓ 解题成功，共 ${msg.iterations} 轮`
        : `✗ 未解出，已达最大迭代轮次（${msg.iterations} 轮）`;
      addBubble(type, null, null, text);
      finishRun(true);
      scrollBottom();
    }

    else if (msg.type === "error") {
      addBubble("fail", null, null, `**错误**\n\n${msg.message}\n\n\`\`\`\n${msg.trace || ""}\`\`\``);
      finishRun(false);
      scrollBottom();
    }
  };

  es.onerror = () => {
    if (isRunning) {
      addBubble("fail", null, null, "连接中断");
      finishRun(false);
    }
  };
}

function finishRun(success) {
  isRunning = false;
  if (currentEventSource) { currentEventSource.close(); currentEventSource = null; }
  const runBtn = document.getElementById("run-btn");
  runBtn.textContent = "▶ 重新运行";
  runBtn.disabled    = false;
  runBtn.className   = "run-btn";

  // 更新题目列表中的 ✓ 状态
  if (success) {
    document.querySelectorAll(
      `.problem-item[data-source="${currentSource}"][data-pid="${currentProblemId}"] .problem-status`
    ).forEach(el => { el.textContent = "✓"; el.classList.add("done"); });
  }
}

/* ── Bubble 创建 ──────────────────────────────────────────────── */
const BUBBLE_LABELS = {
  problem:     null,
  think:       () => "Think",
  phase1:      (_, __) => "Phase 1 · 生成测试框架",
  phase2:      (_, round) => `Phase 2 · Round ${round}`,
  observation: (_, round) => `观察 · Round ${round} 执行结果`,
  done:        () => "完成",
  fail:        () => "未解出",
};

function addBubble(type, phase, round, content) {
  const container = document.getElementById("process-content");
  const empty     = document.getElementById("empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = `bubble ${type}`;

  const labelFn = BUBBLE_LABELS[type];
  if (labelFn) {
    const label = labelFn(phase, round);
    if (label) {
      const header = document.createElement("div");
      header.className   = "bubble-header";
      header.textContent = label;
      div.appendChild(header);
    }
  }

  const body = document.createElement("div");
  body.className = "bubble-body";
  div.appendChild(body);
  container.appendChild(div);

  if (content) setBubbleContent(div, content);
  return div;
}

function setBubbleContent(bubbleEl, content) {
  const body = bubbleEl.querySelector(".bubble-body");
  if (!body) return;

  const isObs = bubbleEl.classList.contains("observation");
  if (isObs) {
    body.textContent = content;
  } else {
    body.innerHTML = marked.parse(content);
    body.querySelectorAll("pre code").forEach(el => hljs.highlightElement(el));
  }
}

/* ── 清空过程面板 ──────────────────────────────────────────────── */
function clearProcess() {
  const container = document.getElementById("process-content");
  container.innerHTML = "";
}

// 只清除解题过程 bubble，保留题目 bubble
function clearSolveBubbles() {
  const container = document.getElementById("process-content");
  container.querySelectorAll(".bubble:not(.problem)").forEach(el => el.remove());
}

/* ── 折叠/展开 ────────────────────────────────────────────────── */
function setupToggle(headerId, groupId, chevronId) {
  const header  = document.getElementById(headerId);
  const group   = document.getElementById(groupId);
  const chevron = document.getElementById(chevronId);
  if (!header || !group) return;
  header.addEventListener("click", () => {
    group.classList.toggle("collapsed");
    chevron?.classList.toggle("collapsed");
  });
}

setupToggle("lc-header",        "lc-group",        "lc-chevron");
setupToggle("cf-header",        "cf-group",        "cf-chevron");
setupToggle("lc-medium-header", "lc-medium-list",  "lc-medium-chevron");
setupToggle("lc-hard-header",   "lc-hard-list",    "lc-hard-chevron");

/* ── 运行按钮 ─────────────────────────────────────────────────── */
document.getElementById("run-btn").addEventListener("click", runSolve);

/* ── 初始化 ───────────────────────────────────────────────────── */
loadProblems();
