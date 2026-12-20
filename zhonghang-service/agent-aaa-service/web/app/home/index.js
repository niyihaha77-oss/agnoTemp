const $ = selector => document.querySelector(selector);
const form = $("#request");
const text = $("#text");
const sample = text.defaultValue;
const mode = $("#mode");
const key = $("#key");
const run = $("#run");
const copy = $("#copy");
const notice = $("#notice");
const events = $("#events");
const json = $("#json");
const views = document.querySelectorAll("[data-view]");
let current = null;

function showView(name) {
  for (const button of views) {
    const active = name === button.dataset.view;
    button.setAttribute("aria-pressed", String(active));
    $("#" + button.dataset.view).hidden = !active;
  }
}
for (const button of views) button.onclick = () => showView(button.dataset.view);

function count() {
  $("#counter").textContent = text.value.length + " / 6000";
  run.disabled = !text.value.trim() && !current;
}
function fill(value) {
  text.value = value;
  text.focus();
  count();
}
$("#sample").onclick = () => fill(sample);
$("#clear").onclick = () => fill("");
text.oninput = count;
text.onkeydown = event => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter" && !current) {
    event.preventDefault();
    form.requestSubmit();
  }
};
mode.onchange = () => {
  $("#endpoint").textContent = mode.value === "stream" ? "POST /agui" : "POST /api/briefs";
};
copy.onclick = async () => {
  try {
    await navigator.clipboard.writeText(json.textContent);
    copy.textContent = "已复制";
    setTimeout(() => { copy.textContent = "复制 JSON"; }, 1600);
  } catch {
    showView("json");
    notice.textContent = "浏览器未授权剪贴板，请手动复制 JSON。";
  }
};

async function loadHealth() {
  const health = $("#health");
  try {
    const response = await fetch("/api/health");
    if (!response.ok) throw new Error();
    const data = await response.json();
    health.className = "online";
    health.textContent = data.profile + " · " + (data.provider === "local" ? "本地示例" : "Azure OpenAI");
    $("#auth").hidden = !data.auth_required;
    key.required = data.auth_required;
    $("#docs").hidden = data.profile === "prod" || data.auth_required;
    $("#description").textContent = data.provider === "local"
      ? "本地规则演示，按“待办：”提取行动项。内容不会发送到外部模型。"
      : "将记录发送至已配置的 Azure OpenAI 部署，生成摘要和行动项。";
  } catch {
    health.className = "error";
    health.textContent = "服务未连接";
    $("#description").textContent = "请确认服务已启动，然后刷新页面。";
  }
}

// 每次网络读取可能包含半个或多个 SSE 事件，按空行分隔后再解析。
async function readStream(response) {
  let buffer = "";
  let content = "";
  let finished = false;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop();
      for (const frame of frames) {
        const data = frame.split(/\r?\n/).filter(line => line.startsWith("data:"))
          .map(line => line.slice(5).trimStart()).join("\n");
        if (!data) continue;
        const event = JSON.parse(data);
        events.append(document.createTextNode(event.type + (event.delta ? "  " + event.delta : "") + "\n"));
        events.scrollTop = events.scrollHeight;
        if (event.type === "RUN_ERROR") throw new Error("生成中断，请核对模型配置或稍后重试。");
        if (event.type === "TEXT_MESSAGE_CONTENT") {
          content += event.delta;
          json.textContent = content;
        }
        if (event.type === "RUN_FINISHED") finished = true;
      }
    }
    if (!finished) throw new Error("连接提前关闭，请重新运行。");
    return JSON.parse(content);
  } finally {
    reader.releaseLock();
  }
}

function render(brief) {
  if (!brief?.title || !brief.summary || !Array.isArray(brief.actions)) {
    throw new Error("响应与简报结构不匹配。");
  }
  $("#output h2").textContent = brief.title;
  $("#output p").textContent = brief.summary;
  $("#output h3").textContent = brief.actions.length ? "行动项" : "未提取到行动项";
  $("#output ol").replaceChildren(...brief.actions.map(action => {
    const item = document.createElement("li");
    item.textContent = action;
    return item;
  }));
  json.textContent = JSON.stringify(brief, null, 2);
  $("#output").hidden = false;
  copy.disabled = false;
}

form.onsubmit = async event => {
  event.preventDefault();
  if (current) { current.abort(); return; }
  if (!text.value.trim()) return;
  const stream = mode.value === "stream";
  const data = stream ? {
    threadId: crypto.randomUUID(), runId: crypto.randomUUID(), state: {},
    messages: [{ id: crypto.randomUUID(), role: "user", content: text.value.trim() }],
    tools: [], context: [], forwardedProps: {}
  } : { text: text.value.trim() };
  const headers = { "Content-Type": "application/json" };
  if (key.value) headers.Authorization = "Bearer " + key.value;
  current = new AbortController();
  const started = performance.now();
  mode.disabled = text.disabled = copy.disabled = $("#clear").disabled = $("#sample").disabled = true;
  $("#run span").textContent = "停止运行";
  $("#trace").textContent = json.textContent = "";
  events.textContent = stream ? "" : "HTTP JSON 模式不产生事件流。";
  $("#empty").hidden = $("#output").hidden = true;
  notice.className = "";
  notice.textContent = "正在整理会议记录…";
  try {
    const response = await fetch(stream ? "/agui" : "/api/briefs", {
      method: "POST", headers, body: JSON.stringify(data), signal: current.signal,
    });
    $("#trace").textContent = response.headers.get("x-correlation-id") || "";
    if (response.status === 401) {
      $("#auth").hidden = false;
      throw new Error("请填写有效的服务访问令牌。");
    }
    if (!response.ok) throw new Error("请求失败，HTTP " + response.status + "。请检查服务日志。");
    render(stream ? await readStream(response) : await response.json());
    notice.textContent = "运行成功 · " + Math.round(performance.now() - started) + " ms";
  } catch (error) {
    notice.className = "error";
    notice.textContent = error.name === "AbortError" ? "已停止运行。" :
      error instanceof TypeError ? "连接失败，请检查服务状态。" : error.message;
  } finally {
    mode.disabled = text.disabled = $("#clear").disabled = $("#sample").disabled = false;
    current = null;
    $("#run span").textContent = "运行 Agent";
    count();
  }
};
count();
loadHealth();
