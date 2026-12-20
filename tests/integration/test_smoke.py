"""使用内存 HTTP 响应验证平台冒烟的判定逻辑。"""

import io
import json
import unittest
from contextlib import redirect_stdout
from email.message import Message
from unittest.mock import patch

from tests.integration.smoke import check


def response(data):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    stream = io.BytesIO(body)
    stream.headers = Message()
    stream.headers["Content-Type"] = "text/event-stream"
    stream.headers["X-Correlation-ID"] = "example"
    return stream


class SmokeTest(unittest.TestCase):
    def run_exercise(self, *, extra_event=None, advice="检查 VPN 网关", ids=None):
        def request(req, timeout):
            if req.selector == "/api/health":
                return response({"status": "ok", "provider": "local", "auth_required": False})
            if req.selector == "/agents":
                registered = ("brief", "triage") if ids is None else ids
                return response([{"id": agent_id} for agent_id in registered])
            body = json.loads(req.data)
            streaming = req.selector.endswith("/agui")
            text = body["messages"][0]["content"] if streaming else body["text"]
            if req.selector in {"/api/briefs", "/agui"}:
                result = {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]}
            else:
                vpn = text == "VPN 连接失败"
                result = {
                    "category": "网络连接" if vpn else "账号访问",
                    "priority": "P2" if vpn else "P1",
                    "team": "网络运维组" if vpn else "身份与权限组",
                    "summary": text,
                    "next_steps": [advice] if vpn else ["通知值班人员", "核查统一认证"],
                }
            if not streaming:
                return response(result)
            data = json.dumps(result)
            events = [
                {"type": "RUN_STARTED"},
                {"type": "TEXT_MESSAGE_CONTENT", "delta": data[:5]},
                {"type": "TEXT_MESSAGE_CONTENT", "delta": data[5:]},
                {"type": "RUN_FINISHED", "runId": body["runId"]},
            ]
            if extra_event:
                events.insert(2, {"type": extra_event})
            return response(b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events))

        with (
            patch("tests.integration.smoke.build_opener") as client,
            redirect_stdout(io.StringIO()),
        ):
            client.return_value.open.side_effect = request
            check(7777, exercise=True)

    def test_complete_streams_pass(self):
        self.run_exercise()

    def test_registered_agents_must_match_acceptance_cases(self):
        for ids, reason in (
            (("brief", "triage", "minutes"), "未配置验收样例.*minutes"),
            (("triage",), "未找到.*brief"),
            (("triage", "brief", "triage"), "重复.*triage"),
        ):
            with self.subTest(ids=ids), self.assertRaisesRegex(RuntimeError, reason):
                self.run_exercise(ids=ids)

    def test_run_error_cannot_be_cancelled_by_a_later_finish(self):
        with self.assertRaisesRegex(RuntimeError, "RUN_ERROR"):
            self.run_exercise(extra_event="RUN_ERROR")

    def test_repeated_stream_markers_are_rejected(self):
        for marker in ("RUN_STARTED", "RUN_FINISHED"):
            with self.subTest(marker=marker), self.assertRaisesRegex(RuntimeError, "重复"):
                self.run_exercise(extra_event=marker)

    def test_vpn_requires_gateway_advice(self):
        for advice in ("提供操作指引", "检查 VPN 客户端", "排查支付网关"):
            with self.subTest(advice=advice), self.assertRaisesRegex(RuntimeError, "VPN 网关"):
                self.run_exercise(advice=advice)
