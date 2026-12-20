"""只验证本机未开启令牌的 local 服务。可选校验生产构建的页面和手册练习。"""

import argparse
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4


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
        agents = {agent["id"] for agent in json.load(response)}
    if "brief" not in agents:
        raise RuntimeError("未找到 brief Agent")
    if "triage" not in agents:
        raise RuntimeError("未找到 triage Agent")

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
        if not events or events[0]["type"] != "RUN_STARTED" or events[-1]["type"] != "RUN_FINISHED":
            raise RuntimeError("事件流缺少开始或完成标志")
        if events[-1]["runId"] != payload["runId"]:
            raise RuntimeError("流式响应 runId 不匹配")
        deltas = [event["delta"] for event in events if event["type"] == "TEXT_MESSAGE_CONTENT"]
        if len(deltas) < 2 or json.loads("".join(deltas)) != result:
            raise RuntimeError("流式内容不完整或与 HTTP JSON 结果不一致")
        return len(deltas)

    text = "周五发布。待办：整理文档"
    with request("/api/briefs", {"text": text}) as response:
        result = json.load(response)
    if result != {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]}:
        raise RuntimeError("简报内容与示例预期不符")
    count = compare_stream("/agui", text, result)
    print(f"通过 · {base} · brief 已注册 · HTTP JSON 与 AG-UI 的 {count} 个分片一致")

    cases = [("全公司用户无法登录审批系统，提示验证码失效。", "账号访问", "P1", "身份与权限组")]
    if exercise:
        cases.append(("VPN 连接失败", "网络连接", "P2", "网络运维组"))
    for text, category, priority, team in cases:
        with request("/api/triage", {"text": text}) as response:
            if not response.headers.get("X-Correlation-ID"):
                raise RuntimeError("缺少 X-Correlation-ID")
            result = json.load(response)
        if (
            result.get("category") != category
            or result.get("priority") != priority
            or result.get("team") != team
            or result.get("summary") != text
            or not result.get("next_steps")
        ):
            raise RuntimeError(f"工单未按预期分诊为 {category} · {priority} · {team}")
        count = compare_stream("/api/triage/agui", text, result)
        print(f"通过 · triage · {category} · {priority} · {team} · {count} 个分片与 JSON 一致")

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7777, help="本地映射端口，默认 7777")
    parser.add_argument("--check-page", action="store_true", help="检查构建后的页面与分块文件")
    parser.add_argument("--exercise", action="store_true", help="检查手册中的 VPN 分类练习")
    args = parser.parse_args()
    try:
        check(args.port, check_page=args.check_page, exercise=args.exercise)
    except HTTPError as exc:
        raise SystemExit(f"接口返回 HTTP {exc.code}，请检查服务日志和端口。") from None
    except (URLError, TimeoutError):
        raise SystemExit(f"本机 {args.port} 端口未就绪，请等待服务启动并确认映射端口。") from None
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
