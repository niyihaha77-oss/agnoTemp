"""只验证本机未开启令牌的 local 服务。可选校验生产构建的页面和手册练习。"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4


@dataclass(frozen=True)
class Sample:
    text: str
    expected: dict | Callable[[dict], None]
    json_path: str | None = None
    stream_path: str | None = None
    label: str = ""


def ticket(text: str, category: str, priority: str, team: str) -> Sample:
    def validate(result: dict) -> None:
        steps = result.get("next_steps")
        if (
            result.get("category") != category
            or result.get("priority") != priority
            or result.get("team") != team
            or result.get("summary") != text
            or not isinstance(steps, list)
            or len(steps) != (2 if priority == "P1" else 1)
            or not all(isinstance(step, str) and step.strip() for step in steps)
        ):
            raise RuntimeError(f"工单未按预期分诊为 {category} · {priority} · {team}")
        if category == "网络连接" and not any(re.search(r"VPN\s*网关", step) for step in steps):
            raise RuntimeError("VPN 工单缺少 VPN 网关排查建议")

    return Sample(text, validate, label=f"{category} · {priority} · {team}")


# 验收样例独立于正式注册表。新增 Agent 必须提供独立预期，避免自动放行。
SAMPLES = {
    "brief": Sample(
        "周五发布。待办：整理文档",
        {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]},
        json_path="/api/briefs",
        stream_path="/agui",
    ),
    "triage": ticket(
        "全公司用户无法登录审批系统，提示验证码失效。", "账号访问", "P1", "身份与权限组"
    ),
}


def check(port: int, *, check_page: bool = False, exercise: bool = False) -> None:
    base = f"http://127.0.0.1:{port}"
    client = build_opener(ProxyHandler({}))

    def request(path: str, data: dict | None = None):
        body = json.dumps(data).encode() if data is not None else None
        return client.open(
            Request(base + path, data=body, headers={"Content-Type": "application/json"}),
            timeout=10,
        )

    with request("/api/health") as response:
        health = json.load(response)
    if health.get("status") != "ok":
        raise RuntimeError("服务未就绪")
    if health.get("provider") != "local" or health.get("auth_required") is not False:
        raise RuntimeError("此检查只适用于未设置访问令牌的 local 示例，已跳过模型调用")
    with request("/agents") as response:
        registered = json.load(response)
    if not isinstance(registered, list) or not registered:
        raise RuntimeError("服务未返回有效的 Agent 列表")
    agents = set()
    for item in registered:
        agent_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise RuntimeError("服务返回了无效的 Agent ID")
        if agent_id in agents:
            raise RuntimeError(f"重复的 Agent ID · {agent_id}")
        agents.add(agent_id)
    if uncovered := agents - SAMPLES.keys():
        raise RuntimeError("未配置验收样例的 Agent · " + ", ".join(sorted(uncovered)))
    if missing := SAMPLES.keys() - agents:
        raise RuntimeError("未找到以下 Agent · " + ", ".join(sorted(missing)))

    def compare_stream(path: str, text: str, result: dict) -> int:
        payload = {
            "threadId": uuid4().hex,
            "runId": uuid4().hex,
            "messages": [{"id": "m1", "role": "user", "content": text}],
            "state": {},
            "tools": [],
            "context": [],
            "forwardedProps": {},
        }
        with request(path, payload) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise RuntimeError("AG-UI 未返回事件流")
            events = [json.loads(line[5:]) for line in response if line.startswith(b"data:")]
        types = [event.get("type") for event in events]
        if "RUN_ERROR" in types:
            raise RuntimeError("AG-UI 返回 RUN_ERROR，请查看服务端请求日志")
        if not events or types[0] != "RUN_STARTED" or types[-1] != "RUN_FINISHED":
            raise RuntimeError("事件流缺少开始或完成标志")
        if types.count("RUN_STARTED") != 1 or types.count("RUN_FINISHED") != 1:
            raise RuntimeError("事件流包含重复的开始或完成标志")
        if events[-1]["runId"] != payload["runId"]:
            raise RuntimeError("流式响应 runId 不匹配")
        deltas = [event["delta"] for event in events if event["type"] == "TEXT_MESSAGE_CONTENT"]
        if len(deltas) < 2 or json.loads("".join(deltas)) != result:
            raise RuntimeError("流式内容不完整或与 HTTP JSON 结果不一致")
        return len(deltas)

    cases = list(SAMPLES.items())
    if exercise:
        cases.append(("triage", ticket("VPN 连接失败", "网络连接", "P2", "网络运维组")))
    for agent_id, sample in cases:
        default = f"/api/{agent_id}"
        with request(sample.json_path or default, {"text": sample.text}) as response:
            if not response.headers.get("X-Correlation-ID"):
                raise RuntimeError("缺少 X-Correlation-ID")
            result = json.load(response)
        if not isinstance(result, dict):
            raise RuntimeError(f"{agent_id} 没有返回 JSON 对象")
        if callable(sample.expected):
            sample.expected(result)
        elif result != sample.expected:
            raise RuntimeError(f"{agent_id} 内容与验收样例不符")
        count = compare_stream(sample.stream_path or default + "/agui", sample.text, result)
        detail = f" · {sample.label}" if sample.label else ""
        print(f"通过 · {base} · {agent_id}{detail} · HTTP JSON 与 AG-UI 的 {count} 个分片一致")

    if check_page:
        with request("/home/index.html") as response:
            page = response.read().decode("utf-8")
        assets = set(re.findall(r'(?:src|href)="(/home/[\w./-]+\.(?:js|css))"', page))
        if not {"/home/index.js", "/home/index.css"} <= assets or "工单分诊助手" not in page:
            raise RuntimeError("未找到构建后的调试台，请先在 frontend 执行 npm run build")
        for path in sorted(assets):
            with request(path) as response:
                if response.headers.get_content_type() == "text/html" or not response.read(1):
                    raise RuntimeError(f"资源不可用 {path}")
        print(f"通过 · 调试台入口与 {len(assets)} 个静态资源可用")
