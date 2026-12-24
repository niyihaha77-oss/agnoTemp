"""只验证本机未开启令牌的 local 服务。可选校验构建后的页面。"""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from io import TextIOWrapper
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4


@dataclass(frozen=True)
class Sample:
    text: str
    expected: dict
    json_path: str | None = None
    stream_path: str | None = None
    label: str = ""
    fields: dict | None = None
    steps: tuple[str, ...] = ()
    stream_expected: dict | None = None

    def __post_init__(self):
        if not isinstance(self.expected, dict):
            raise TypeError("Sample.expected 必须是独立填写的 JSON 对象")


# 首次安装清单为空。每次注册都要补充独立的验收预期。
SAMPLES: dict[str, Sample] = {}


def same_json(actual: object, expected: object) -> bool:
    """忽略对象键顺序，同时区分 Python 中相等的布尔值和数字。"""
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def local_service(port: int, *, run_timeout: int = 10):
    base = f"http://127.0.0.1:{port}"
    client = build_opener(ProxyHandler({}), LocalOnly())

    def request(path: str, data: dict | None = None, *, correlation_id: str | None = None):
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
            raise RuntimeError("仅允许本机固定路径")
        body = json.dumps(data).encode() if data is not None else None
        headers = {"Content-Type": "application/json"}
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id
        # 清单使用原始路径，只有 HTTP 传输需要 UTF-8 百分号编码。
        url = base + quote(path, safe="/:@!$&'()*+,;=")
        return client.open(
            Request(url, data=body, headers=headers),
            timeout=run_timeout if body is not None else 10,
        )

    with request("/api/health") as response:
        health = json.load(response)
    if health.get("status") != "ok":
        raise RuntimeError("服务未就绪")
    if health.get("provider") != "local" or health.get("auth_required") is not False:
        raise RuntimeError("此检查只适用于未设置访问令牌的 local 服务，已跳过模型调用")
    with request("/api/v1/catalog") as response:
        declared = response.headers.get("X-Stream-Features", "").split(",")
        features = {value.strip() for value in declared if value.strip()}
        registered = json.load(response)
    if not isinstance(registered, list):
        raise RuntimeError("服务未返回有效的 Agent 列表")
    agents = {}
    for item in registered:
        agent_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise RuntimeError("服务返回了无效的 Agent ID")
        if agent_id in agents:
            raise RuntimeError(f"重复的 Agent ID · {agent_id}")
        kind = item.get("kind")
        if kind not in ("agent", "team", "workflow"):
            raise RuntimeError(f"{agent_id} 的入口类型无效")
        protocol = "events" if kind == "workflow" else "agui"
        if item.get("protocol") != protocol:
            raise RuntimeError(f"{agent_id} 的流式协议不正确")
        agents[agent_id] = item
    return request, agents, features


def _read_events(response):
    # 以空行分帧，忽略心跳注释。一个事件的 JSON 可以分布在多条 data 行上。
    data = []
    for raw in TextIOWrapper(response, encoding="utf-8-sig"):
        line = raw.removesuffix("\n")
        if line == "data" or line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif not line and data:
            yield json.loads("\n".join(data))
            data.clear()
    if data:
        yield json.loads("\n".join(data))


def _run_events(response, request_ids):
    """核对首尾和每帧主动提供的标识。只将本次运行的中间事件交给相应协议。"""
    started = finished = False
    run_id = response.headers.get("X-Run-ID")
    if request_ids:
        if run_id is not None and run_id != request_ids["runId"]:
            raise RuntimeError("流式响应 runId 不匹配")
        run_id = request_ids["runId"]
    for event in _read_events(response):
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise RuntimeError("流式事件格式异常")
        kind = event["type"]
        if finished or (started and kind == "RUN_STARTED"):
            raise RuntimeError("事件流包含重复的开始或完成标志，或完成后仍有事件")
        boundary = kind in ("RUN_STARTED", "RUN_FINISHED")
        if kind == "RUN_STARTED" and run_id is None:
            run_id = event.get("runId")
        if boundary or "runId" in event:
            if not isinstance(run_id, str) or not run_id.strip() or event.get("runId") != run_id:
                raise RuntimeError("流式响应 runId 不匹配")
        if request_ids and (boundary or "threadId" in event):
            if event.get("threadId") != request_ids["threadId"]:
                raise RuntimeError("流式响应 threadId 不匹配")
        if kind == "RUN_ERROR":
            if event.get("code") == "RUN_TIMEOUT":
                raise RuntimeError("流式接口返回 RUN_ERROR · RUN_TIMEOUT，服务端执行超时")
            raise RuntimeError("流式接口返回 RUN_ERROR，请查看服务端请求日志")
        if not started and kind != "RUN_STARTED":
            raise RuntimeError("事件流缺少开始标志")
        if kind == "RUN_STARTED":
            started = True
        elif kind == "RUN_FINISHED":
            finished = True
        else:
            yield event
    if not finished:
        raise RuntimeError("事件流缺少开始或完成标志")


def _message_deltas(events):
    opened = None
    seen = set()
    for event in events:
        kind = event["type"]
        message = event.get("messageId")
        if kind == "TEXT_MESSAGE_START":
            if opened or not isinstance(message, str) or not message.strip() or message in seen:
                raise RuntimeError("AG-UI 消息开始事件无效或重复")
            seen.add(message)
            opened = message
        elif kind in ("TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END"):
            if not opened or message != opened:
                raise RuntimeError("AG-UI 消息标识不匹配")
            if kind == "TEXT_MESSAGE_END":
                opened = None
            else:
                yield event.get("delta")
        elif kind in ("STEP_STARTED", "STEP_FINISHED"):
            raise RuntimeError("AG-UI 不接受工作流步骤事件")
    if opened:
        raise RuntimeError("AG-UI 消息尚未结束")


def _workflow_deltas(events, expected_steps, require_step_ids):
    active = Counter()
    identified = True if require_step_ids else None
    seen = set()
    ends = []
    final = False
    for event in events:
        kind = event["type"]
        if final:
            raise RuntimeError("工作流最终结果后仍有事件")
        if kind == "TEXT_MESSAGE_CONTENT":
            if any(active.values()) or "messageId" in event or not event.get("delta"):
                raise RuntimeError("工作流步骤尚未结束或最终结果无效")
            final = True
            yield event["delta"]
            continue
        if kind in ("TEXT_MESSAGE_START", "TEXT_MESSAGE_END"):
            raise RuntimeError("工作流不接受 AG-UI 消息事件")
        if kind not in ("STEP_STARTED", "STEP_FINISHED"):
            continue
        name = event.get("stepName")
        if not isinstance(name, str) or not name.strip():
            raise RuntimeError("工作流步骤缺少名称")
        if identified is None:
            identified = "stepId" in event
        step_id = event.get("stepId")
        if identified != ("stepId" in event) or (
            identified
            and (not isinstance(step_id, str) or not re.fullmatch(r"s[1-9][0-9]{0,8}", step_id))
        ):
            raise RuntimeError("工作流步骤标识无效")
        key = (step_id, name)
        if kind == "STEP_STARTED":
            if identified and step_id in seen:
                raise RuntimeError("工作流步骤标识重复")
            seen.add(step_id)
            active[key] += 1
        elif active[key]:
            active[key] -= 1
            ends.append(name)
        else:
            raise RuntimeError("工作流步骤缺少开始事件")
    if any(active.values()):
        raise RuntimeError("工作流步骤事件不完整")
    if expected_steps and tuple(ends) != expected_steps:
        raise RuntimeError("步骤顺序与验收样例不符")


def compare_stream(
    request, path: str, sample: Sample, result: dict, workflow: bool, *, require_step_ids=False
) -> int:
    payload = (
        {**(sample.fields or {}), "text": sample.text}
        if workflow
        else {
            "threadId": uuid4().hex,
            "runId": uuid4().hex,
            "messages": [{"id": "m1", "role": "user", "content": sample.text}],
            "state": {},
            "tools": [],
            "context": [],
            "forwardedProps": {},
        }
    )
    with request(path, payload) as response:
        if response.headers.get_content_type() != "text/event-stream":
            raise RuntimeError("未返回事件流")
        try:
            events = _run_events(response, None if workflow else payload)
            deltas = list(
                _workflow_deltas(events, sample.steps, require_step_ids)
                if workflow
                else _message_deltas(events)
            )
        except (UnicodeError, json.JSONDecodeError):
            raise RuntimeError("流式事件不是有效的 JSON") from None
    if not deltas or not all(isinstance(part, str) for part in deltas):
        raise RuntimeError("流式内容缺失或分片格式异常")
    try:
        streamed = json.loads("".join(deltas))
    except json.JSONDecodeError:
        raise RuntimeError("流式内容不完整，无法解析 JSON") from None
    target = result if sample.stream_expected is None else sample.stream_expected
    if not same_json(streamed, target):
        raise RuntimeError("流式内容不完整或与预期结果不一致")
    return len(deltas)


def check(port: int, *, check_page: bool = False, run_timeout: int = 10) -> None:
    base = f"http://127.0.0.1:{port}"
    request, agents, features = local_service(port, run_timeout=run_timeout)
    if uncovered := agents.keys() - SAMPLES.keys():
        raise RuntimeError("未配置验收样例的 Agent · " + ", ".join(sorted(uncovered)))
    if missing := SAMPLES.keys() - agents.keys():
        raise RuntimeError("未找到以下 Agent · " + ", ".join(sorted(missing)))

    for kind in ("agent", "team", "workflow"):
        with request(f"/{kind}s") as response:
            native = json.load(response)
        expected = sorted(key for key, row in agents.items() if row["kind"] == kind)
        if (
            not isinstance(native, list)
            or not all(isinstance(row, dict) and isinstance(row.get("id"), str) for row in native)
            or sorted(row["id"] for row in native) != expected
        ):
            raise RuntimeError(f"{kind} 原生清单与公开入口不一致")

    if not agents:
        print(f"通过 · {base} · 服务健康，0 个 Agent，未发起模型调用")
    for agent_id, sample in SAMPLES.items():
        default = f"/api/{agent_id}"
        entry = agents[agent_id]
        workflow = entry["kind"] == "workflow"
        json_path = sample.json_path or default
        stream_path = sample.stream_path or (
            json_path + "/events" if workflow else default + "/agui"
        )
        if entry.get("json_path") != json_path or entry.get("stream_path") != stream_path:
            raise RuntimeError(f"{agent_id} 注册路径与验收样例不一致")
        with request(json_path, {**(sample.fields or {}), "text": sample.text}) as response:
            if not response.headers.get("X-Correlation-ID"):
                raise RuntimeError("缺少 X-Correlation-ID")
            result = json.load(response)
        if not isinstance(result, dict):
            raise RuntimeError(f"{agent_id} 没有返回 JSON 对象")
        if not same_json(result, sample.expected):
            raise RuntimeError(f"{agent_id} 内容与验收样例不符")
        count = compare_stream(
            request, stream_path, sample, result, workflow, require_step_ids="step-id" in features
        )
        detail = f" · {sample.label}" if sample.label else ""
        print(
            f"通过 · {base} · {agent_id}{detail} · HTTP JSON 与 {entry['protocol']} 的 {count} 个分片验收通过"
        )

    if check_page:
        check_assets(request)


class WorkbenchPage(HTMLParser):
    """按页面结构识别调试台，标题、描述和Agent 文案可以独立变更。"""

    def __init__(self) -> None:
        super().__init__()
        self.application = None
        self.has_root = False
        self.assets: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "meta" and attributes.get("name") == "application-name":
            self.application = attributes.get("content")
        elif tag == "div" and attributes.get("id") == "root":
            self.has_root = True
        elif tag in ("script", "link"):
            path = attributes.get("src" if tag == "script" else "href")
            # 预加载可以引用分块，但不能代替入口脚本或样式表。
            if path == "/home/index.js" and (tag != "script" or attributes.get("type") != "module"):
                return
            if path == "/home/index.css" and (
                tag != "link" or attributes.get("rel") != "stylesheet"
            ):
                return
            if path and re.fullmatch(r"/home/(?:assets/)?[\w.-]+\.(?:js|css)", path):
                self.assets.add(path)


def workbench_assets(html: str) -> set[str]:
    """本机静态服务和部署验收共用同一份入口约定。"""
    page = WorkbenchPage()
    page.feed(html)
    page.close()
    if page.application != "Agno Agent Workbench" or not page.has_root:
        raise RuntimeError("调试台入口缺少正确的 application-name 或 #root，请核对端口和构建版本")
    if not {"/home/index.js", "/home/index.css"} <= page.assets:
        raise RuntimeError("未找到构建后的调试台，请先在 frontend 执行 pnpm run build")
    return page.assets


def check_assets(request: Callable) -> None:
    with request("/home/index.html") as response:
        if response.headers.get_content_type() != "text/html":
            raise RuntimeError("调试台入口未返回 HTML")
        assets = workbench_assets(response.read().decode("utf-8"))
    chunks = {path for path in assets if path.startswith("/home/assets/") and path.endswith(".js")}
    for name in ("react", "antd", "contracts"):
        if not any(re.fullmatch(rf"/home/assets/{name}-[\w-]+\.js", path) for path in chunks):
            raise RuntimeError(f"调试台缺少 {name} 分块")
    for path in sorted(assets):
        types = (
            {"text/css"} if path.endswith(".css") else {"text/javascript", "application/javascript"}
        )
        with request(path) as response:
            data = response.read().strip()
            if (
                response.headers.get_content_type() not in types
                or len(data) <= 1
                or data.startswith(b"<")
            ):
                raise RuntimeError(f"资源不可用 {path}")
        if path == "/home/index.js":
            for chunk in chunks:
                if chunk.removeprefix("/home/").encode() not in data:
                    raise RuntimeError(f"调试台入口脚本与分块不匹配 {chunk}")
    print(f"通过 · 调试台入口与 {len(assets)} 个静态资源可用")
