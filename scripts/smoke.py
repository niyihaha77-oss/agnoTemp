"""验证正在运行的本地示例。只访问本机地址，不调用 Azure。"""

import argparse
import json
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4


def check(port: int) -> None:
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
        if "brief" not in {agent["id"] for agent in json.load(response)}:
            raise RuntimeError("未找到 brief Agent")
    text = "周五发布。待办：整理文档"
    with request("/api/briefs", {"text": text}) as response:
        result = json.load(response)
    if result != {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]}:
        raise RuntimeError("简报内容与示例预期不符")
    payload = {
        "threadId": uuid4().hex,
        "runId": uuid4().hex,
        "messages": [{"id": "m1", "role": "user", "content": text}],
        "state": {},
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }
    with request("/agui", payload) as response:
        if response.headers.get_content_type() != "text/event-stream":
            raise RuntimeError("AG-UI 未返回事件流")
        events = [json.loads(line[5:]) for line in response if line.startswith(b"data:")]
    if not events or events[0]["type"] != "RUN_STARTED" or events[-1]["type"] != "RUN_FINISHED":
        raise RuntimeError("事件流缺少开始或完成标志")
    deltas = [event["delta"] for event in events if event["type"] == "TEXT_MESSAGE_CONTENT"]
    if len(deltas) < 2 or json.loads("".join(deltas)) != result:
        raise RuntimeError("流式内容不完整或与 HTTP JSON 结果不一致")
    print(f"通过 · {base} · brief 已注册 · HTTP JSON 与 AG-UI 的 {len(deltas)} 个分片一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7777, help="本地映射端口，默认 7777")
    port = parser.parse_args().port
    try:
        check(port)
    except HTTPError as exc:
        raise SystemExit(f"接口返回 HTTP {exc.code}，请检查服务日志和端口。") from None
    except (URLError, TimeoutError):
        raise SystemExit(f"本机 {port} 端口未就绪，请等待服务启动并确认映射端口。") from None
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
