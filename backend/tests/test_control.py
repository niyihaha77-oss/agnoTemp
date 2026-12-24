"""合成入口的单次运行控制，使用真实 ASGI 路由与 Agno 运行器。"""

import asyncio
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from agno.db.base import SessionType
from agno.db.in_memory import InMemoryDb
from agno.run.cancel import aget_active_runs
from agno.workflow import Step, StepInput, StepOutput
from probe import ProbeModel, ProbeResult, probe_spec, tool_team
from pydantic import SecretStr
from test_composition import GROUP, agui, events, finish, workflow

from app import registry
from app.agents.runner import ValidatedStreamAgent
from app.application import create_app
from app.core.observability import request_context
from app.workflows import ValidatedWorkflow


def headers():
    return {
        "X-Correlation-ID": uuid4().hex,
        "X-Run-ID": uuid4().hex,
        "X-Run-Key": uuid4().hex + uuid4().hex,
    }


def client(settings, monkeypatch, *entries):
    monkeypatch.setattr(registry, "ENTRIES", entries)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    )


@pytest.mark.parametrize(
    "kind,entry", [("agent", "probe"), ("team", "group"), ("workflow", "pipe")]
)
@pytest.mark.parametrize("stream", [False, True])
async def test_cancel_only_the_owned_run(
    settings, monkeypatch, service_logs, caplog, kind, entry, stream
):
    entered, stopped = asyncio.Event(), asyncio.Event()

    async def stalled(*args, **kwargs):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def stream_stalled(*args, **kwargs):
        yield await stalled()

    async def wait_step(step_input: StepInput) -> StepOutput:
        await stalled()
        return StepOutput(content=ProbeResult(value="late"))

    monkeypatch.setattr(ProbeModel, "ainvoke", stalled)
    monkeypatch.setattr(ProbeModel, "ainvoke_stream", stream_stalled)
    control = headers()
    run_id = control["X-Run-ID"]
    key = control["X-Run-Key"]
    path = "/api/" + entry
    data = {"text": "合成输入"}
    if stream:
        if kind == "workflow":
            path += "/events"
        else:
            path += "/agui"
            data = {**agui("合成输入"), "runId": run_id}
    cancel = f"/{kind}s/{entry}/runs/{run_id}/cancel"
    flow = workflow(Step(name="wait", executor=wait_step))
    async with (
        client(settings, monkeypatch, probe_spec(), GROUP, flow) as api,
        asyncio.timeout(8),
    ):
        catalog = await api.get("/api/v1/catalog")
        assert catalog.headers["X-Run-Control"] == "cancel-v1"
        task = asyncio.create_task(api.post(path, headers=control, json=data))
        try:
            await entered.wait()
            assert (await api.post(cancel)).status_code == 404
            assert (await api.post(cancel, headers=headers())).status_code == 404
            owner = {"X-Run-Key": key}
            other = cancel.replace(f"/{entry}/", "/other/")
            assert (await api.post(other, headers=owner)).status_code == 404
            assert (await api.post(path, headers=control, json=data)).status_code == 409
            assert not stopped.is_set()
            accepted = await api.post(cancel, headers=owner)
            assert accepted.status_code == 202
            assert accepted.headers["X-Correlation-ID"] != control["X-Correlation-ID"]
            result = await task
            assert stopped.is_set()
            assert run_id not in await aget_active_runs()
            assert result.headers["X-Run-ID"] == run_id
            if stream:
                frames = events(result)
                assert frames[0]["runId"] == run_id
                assert frames[-1]["type"] == "RUN_ERROR"
                assert frames[-1]["code"] == "RUN_CANCELLED"
                assert "RUN_FINISHED" not in result.text
            else:
                assert result.status_code == 409
                assert result.headers["X-Error-Code"] == "RUN_CANCELLED"
            assert (await api.post(cancel, headers=owner)).status_code == 404
            assert key not in str(result.headers) + result.text + str(service_logs("run.finished"))
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    [summary] = service_logs("run.finished")
    assert (summary["run_id"], summary["outcome"]) == (run_id, "cancelled")
    assert summary["correlation_id"] == control["X-Correlation-ID"]
    [requested] = service_logs("run.cancel_requested")
    assert requested["run_id"] == run_id
    assert requested["correlation_id"] == accepted.headers["X-Correlation-ID"]
    assert key not in str(requested)
    assert not [
        row
        for row in caplog.records
        if row.name == "agno.os.interfaces.agui.router" and row.levelname == "ERROR"
    ]


async def test_cancelling_a_team_only_drains_its_own_workers(settings, monkeypatch, service_logs):
    first, other = headers(), headers()
    entered, stopped = [], []
    ready, release = asyncio.Event(), asyncio.Event()

    async def lookup(value: str) -> str:
        """两个请求各有两个同名工具在运行。"""
        run_id = request_context.get().run.run_id
        entered.append(run_id)
        if len(entered) == 4:
            ready.set()
        try:
            await release.wait()
        finally:
            await asyncio.sleep(0)
            stopped.append(run_id)
        return "ok"

    async with client(settings, monkeypatch, tool_team(lookup, [])) as api, asyncio.timeout(8):
        tasks = [
            asyncio.create_task(
                api.post(
                    "/api/group/agui", headers=h, json={**agui("probe"), "runId": h["X-Run-ID"]}
                )
            )
            for h in (first, other)
        ]
        try:
            await ready.wait()
            cancel = f"/teams/group/runs/{first['X-Run-ID']}/cancel"
            assert (
                await api.post(cancel, headers={"X-Run-Key": first["X-Run-Key"]})
            ).status_code == 202
            assert events(await tasks[0])[-1]["code"] == "RUN_CANCELLED"
            assert stopped == [first["X-Run-ID"]] * 2
            assert not tasks[1].done()
        finally:
            release.set()
            await asyncio.gather(*tasks)
        assert events(tasks[1].result())[-1]["type"] == "RUN_FINISHED"
    assert stopped[2:] == [other["X-Run-ID"]] * 2
    assert [row["outcome"] for row in service_logs("run.finished")] == ["cancelled", "success"]


async def test_cancel_during_final_delivery_does_not_affect_a_later_run(
    settings, monkeypatch, service_logs
):
    class Normalized(ProbeResult, str_strip_whitespace=True):
        pass

    h = headers()
    run_id = h["X-Run-ID"]
    replies = []
    original = ValidatedStreamAgent.arun

    async def deliver(agent, **kwargs):
        async for event in original(agent, **kwargs):
            # 在规范化分片交给 AG-UI 缓冲之前触发，避免依赖网络调度。
            if event.event == agent.event_family.run_content:
                replies.append(
                    await api.post(
                        f"/agents/probe/runs/{run_id}/cancel",
                        headers={"X-Run-Key": h["X-Run-Key"]},
                    )
                )
            yield event

    monkeypatch.setattr(ValidatedStreamAgent, "arun", deliver)
    async with client(settings, monkeypatch, probe_spec(schema=Normalized)) as api:
        result = await api.post(
            "/api/probe/agui", headers=h, json={**agui("合成"), "runId": run_id}
        )
        assert [response.status_code for response in replies] == [202]
        assert events(result)[-1]["type"] == "RUN_FINISHED"
        assert service_logs("run.finished")[-1]["outcome"] == "success"
        assert run_id not in await aget_active_runs()
        retry = await api.post("/api/probe", headers=h, json={"text": "合成"})
        assert retry.json() == {"value": "合成"}


async def test_control_headers_and_stream_identity(settings, monkeypatch, service_logs):
    h = headers()
    body = {**agui("合成"), "runId": h["X-Run-ID"]}
    async with client(settings, monkeypatch, probe_spec(), workflow(finish)) as api:
        for invalid in [{"X-Run-Key": "bad"}, {"X-Run-ID": "bad"}, {"X-Run-ID": uuid4().hex}]:
            response = await api.post("/api/probe/agui", json=body, headers={**h, **invalid})
            assert response.status_code == 422
            assert response.headers["X-Error-Code"] == "INPUT_VALIDATION_FAILED"
            assert h["X-Run-Key"] not in response.text
        response = await api.post(
            "/api/probe/agui", json={**body, "forwardedProps": {"user_id": "private-user"}}
        )
        assert response.status_code == 422
        assert "private-user" not in response.text
        assert not service_logs("run.started")
        for path, data in [
            ("/api/probe/agui", body),
            ("/api/pipe/events", {"text": "合成"}),
            ("/api/probe", {"text": "合成"}),
        ]:
            request = headers()
            if path.endswith("agui"):
                data["runId"] = request["X-Run-ID"]
            reply = await api.post(path, json=data, headers=request)
            assert reply.status_code == 200
            run_id = request["X-Run-ID"]
            assert reply.headers["X-Run-ID"] == run_id == service_logs("run.finished")[-1]["run_id"]
            if path.endswith(("agui", "events")):
                stream = events(reply)
                assert stream[0]["runId"] == stream[-1]["runId"] == run_id
            else:
                assert reply.json() == {"value": "合成"}
        legacy = await api.post("/api/probe", json={"text": "无控制凭证"})
        assert legacy.headers["X-Run-ID"] == service_logs("run.finished")[-1]["run_id"]


async def test_catalog_declares_only_available_stream_features(settings, monkeypatch):
    async with client(settings, monkeypatch) as api:
        reply = await api.get("/api/v1/catalog")
        assert reply.json() == []
        for header in ("X-Run-Control", "X-Stream-Features", "X-Run-Timeout-Seconds"):
            assert header not in reply.headers
    async with client(settings, monkeypatch, probe_spec()) as api:
        reply = await api.get("/api/v1/catalog")
        assert reply.headers["X-Stream-Features"] == "keepalive"
        assert reply.headers["X-Run-Timeout-Seconds"] == "off"
    limited = settings.model_copy(update={"run_timeout_seconds": 1.5})
    async with client(limited, monkeypatch, GROUP, workflow(finish)) as api:
        reply = await api.get("/api/v1/catalog")
        assert reply.headers["X-Stream-Features"] == "keepalive, step-id"
        assert reply.headers["X-Run-Timeout-Seconds"] == "1.5"
        assert reply.headers["Cache-Control"] == "no-store"
        assert reply.headers["X-Run-Control"] == "cancel-v1"


@pytest.mark.parametrize("entry", ["probe", "group", "pipe"])
async def test_idle_heartbeat_does_not_extend_deadline(settings, monkeypatch, entry, service_logs):
    # 只缩短框架的心跳间隔，使用真实流、调度与运行预算。
    monkeypatch.setattr("fastapi.routing._PING_INTERVAL", 0.02)
    closed = asyncio.Event()

    async def wait(*args, **kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            closed.set()

    async def slow_stream(*args, **kwargs):
        yield await wait()

    async def wait_step(step_input: StepInput) -> StepOutput:
        return await wait()

    monkeypatch.setattr(ProbeModel, "ainvoke_stream", slow_stream)
    settings = settings.model_copy(update={"run_timeout_seconds": 0.4})
    flow = workflow(Step(name="work", executor=wait_step))
    h = headers()
    path = f"/api/{entry}/agui"
    body = {**agui("合成"), "runId": h["X-Run-ID"]}
    if entry == "pipe":
        path, body = "/api/pipe/events", {"text": "合成"}
    async with client(settings, monkeypatch, probe_spec(), GROUP, flow) as api, asyncio.timeout(5):
        response = await api.post(path, headers=h, json=body)
        frames = events(response)
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Accel-Buffering"] == "no"
        assert response.text.count(": ping\n\n") >= 1
        assert frames[0]["runId"] == h["X-Run-ID"]
        assert frames[-1]["type"] == "RUN_ERROR"
        assert frames[-1]["code"] == "RUN_TIMEOUT"
        assert "RUN_FINISHED" not in response.text
        assert closed.is_set()
        assert h["X-Run-ID"] not in await aget_active_runs()
        assert service_logs("run.finished")[0]["outcome"] == "timeout"


async def test_cancel_still_requires_service_auth(settings, monkeypatch):
    settings = settings.model_copy(update={"api_key": SecretStr("service-token")})
    async with client(settings, monkeypatch, probe_spec()) as api:
        h = headers()
        cancel = f"/agents/probe/runs/{h['X-Run-ID']}/cancel"
        denied = await api.post(cancel, headers=h)
        assert denied.status_code == 401
        assert denied.headers["X-Error-Code"] == "AUTH_FAILED"
        h["Authorization"] = "Bearer service-token"
        assert (await api.post(cancel, headers=h)).status_code == 404


async def test_upload_does_not_reserve_an_agno_cancellation(settings, monkeypatch, service_logs):
    uploading, release = asyncio.Event(), asyncio.Event()
    h = headers()
    path = "/agents/probe/runs"
    run_id = h["X-Run-ID"]

    async def incomplete_form():
        uploading.set()
        await release.wait()
        yield b"stream=false"

    async with client(settings, monkeypatch, probe_spec()) as api, asyncio.timeout(8):
        task = asyncio.create_task(
            api.post(
                path,
                headers={**h, "Content-Type": "application/x-www-form-urlencoded"},
                content=incomplete_form(),
            )
        )
        try:
            await uploading.wait()
            response = await api.post(
                f"{path}/{run_id}/cancel", headers={"X-Run-Key": h["X-Run-Key"]}
            )
            assert response.status_code == 404
        finally:
            release.set()
            await task
        assert not service_logs("run.cancel_requested")
        assert run_id not in await aget_active_runs()
        retry = await api.post("/api/probe", headers=h, json={"text": "合成"})
        assert retry.json() == {"value": "合成"}


async def test_native_form_has_the_same_ownership_guard(settings, monkeypatch, service_logs):
    entered = asyncio.Event()

    async def hold(*args, **kwargs):
        entered.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(ProbeModel, "ainvoke", hold)
    h = headers()
    path = "/agents/probe/runs"
    cancel = f"{path}/{h['X-Run-ID']}/cancel"
    async with client(settings, monkeypatch, probe_spec()) as api, asyncio.timeout(8):
        task = asyncio.create_task(
            api.post(path, headers=h, data={"message": "合成", "stream": "false"})
        )
        try:
            await entered.wait()
            assert (await api.post(cancel)).status_code == 404
            assert (
                await api.post(cancel, headers={"X-Run-Key": h["X-Run-Key"]})
            ).status_code == 202
            response = await task
            assert response.headers["X-Run-ID"] == h["X-Run-ID"]
            assert response.headers["X-Error-Code"] == "RUN_CANCELLED"
            assert service_logs("run.finished")[0]["outcome"] == "cancelled"
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("route", ["agents/probe", "teams/group", "workflows/pipe"])
async def test_native_background_never_starts_an_untracked_run(
    settings, monkeypatch, service_logs, route
):
    control = headers()
    form = {"message": "合成输入", "stream": "false"}
    async with client(settings, monkeypatch, probe_spec(), GROUP, workflow(finish)) as api:
        path = f"/{route}/runs"
        rejected = await api.post(path, headers=control, data={**form, "background": "true"})
        assert rejected.status_code == 400
        assert not service_logs("run.started")
        # 拒绝时不可留下运行登记。原凭证可用于显式的前台调用。
        foreground = await api.post(path, headers=control, data={**form, "background": "false"})
        assert foreground.status_code == 200
        assert len(service_logs("run.finished")) == 1


@pytest.mark.parametrize(
    "spec", [probe_spec(), GROUP, workflow(finish)], ids=["agent", "team", "workflow"]
)
@pytest.mark.parametrize("via_http", [True, False], ids=["form", "python"])
async def test_session_storage_does_not_enable_background(
    settings, monkeypatch, service_logs, spec, via_http
):
    db = InMemoryDb()

    def factory(*args, **kwargs):
        component = spec.factory(*args, **kwargs)
        component.db = db
        return component

    stored = replace(spec, factory=factory)
    before = await aget_active_runs()
    async with client(settings, monkeypatch, stored) as api:
        [entry] = registry.build_registry(settings)
        path = f"/{entry.kind}s/{entry.component.id}/runs"
        form = {"message": "合成输入", "stream": "false"}
        control = headers()
        if via_http:
            response = await api.post(path, headers=control, data={**form, "background": "true"})
            assert response.status_code == 400
        else:
            with pytest.raises(ValueError, match="仅支持前台运行"):
                await entry.component.arun(input=form["message"], background=True)
        assert not service_logs("run.started")
        assert await aget_active_runs() == before
        session_type = SessionType[entry.kind.upper()]
        assert not db.get_sessions(session_type)

        # 会话存储仍可用于正常的前台执行。
        foreground = await api.post(path, headers=control, data={**form, "background": "false"})
        assert foreground.status_code == 200
        assert [row["outcome"] for row in service_logs("run.finished")] == ["success"]
        assert len(db.get_sessions(session_type)) == 1


async def test_workflow_only_uses_explicit_session_storage(settings, monkeypatch, caplog):
    template = workflow(finish)
    assert template.factory(settings).deep_copy().db is None
    db = InMemoryDb()

    def factory(settings):
        return ValidatedWorkflow(
            id="pipe", name="流程探针", steps=[finish], output_schema=ProbeResult, db=db
        )

    assert factory(settings).deep_copy().db is db
    async with client(settings, monkeypatch, replace(template, factory=factory)) as api:
        body = {"text": "private-session-input"}
        normal = await api.post("/api/pipe", json=body)
        stream = await api.post("/api/pipe/events", json=body)
        assert normal.json() == {"value": body["text"]}
        assert events(stream)[-1]["type"] == "RUN_FINISHED"
        sessions = db.get_sessions(SessionType.WORKFLOW)
        assert len(sessions) == 2
        assert {run.run_id for row in sessions for run in row.runs} == {
            normal.headers["X-Run-ID"],
            stream.headers["X-Run-ID"],
        }
        assert body["text"] not in caplog.text


@pytest.mark.parametrize("entry", ["probe", "group"])
async def test_agui_does_not_restart_a_background_or_resumed_run(
    settings, monkeypatch, service_logs, caplog, entry
):
    async with client(settings, monkeypatch, probe_spec(), GROUP) as api:
        path = f"/api/{entry}/agui"
        body = agui("合成输入")
        decision = {"interruptId": "paused", "status": "resolved", "payload": "private-decision"}
        for extra in ({"background": True}, {"resume": [decision]}):
            rejected = await api.post(path, json={**body, **extra})
            assert rejected.status_code == 422
            assert rejected.headers["X-Error-Code"] == "INPUT_VALIDATION_FAILED"
            assert "private-decision" not in rejected.text + caplog.text
        assert not service_logs("run.started")

        response = await api.post(path, json={**body, "background": False, "resume": []})
        assert events(response)[-1]["type"] == "RUN_FINISHED"
        assert len(service_logs("run.started")) == 1


async def test_two_runs_and_repeated_cancellation(settings, monkeypatch, service_logs):
    a, b = headers(), headers()
    first, second = a["X-Run-ID"], b["X-Run-ID"]
    waiting = {first: asyncio.Event(), second: asyncio.Event()}
    cancelling, release = asyncio.Event(), asyncio.Event()
    calls = []
    invoke = ProbeModel.ainvoke

    async def hold(model, **kwargs):
        run_id = kwargs["run_response"].run_id
        waiting[run_id].set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            calls.append(run_id)
            cancelling.set()
            await release.wait()
            raise
        return await invoke(model, **kwargs)

    monkeypatch.setattr(ProbeModel, "ainvoke", hold)
    async with client(settings, monkeypatch, probe_spec()) as api, asyncio.timeout(8):
        tasks = [
            asyncio.create_task(api.post("/api/probe", headers=h, json={"text": "合成"}))
            for h in (a, b)
        ]
        cancel = f"/agents/probe/runs/{first}/cancel"
        owner = {"X-Run-Key": a["X-Run-Key"]}
        try:
            await asyncio.gather(*(event.wait() for event in waiting.values()))
            assert (
                await api.post(cancel, headers={"X-Run-Key": b["X-Run-Key"]})
            ).status_code == 404
            assert (await api.post(cancel, headers=owner)).status_code == 202
            await cancelling.wait()
            assert (await api.post(cancel, headers=owner)).status_code == 202
        finally:
            release.set()
            results = await asyncio.gather(*tasks)
        assert calls == [first]
        assert results[0].headers["X-Error-Code"] == "RUN_CANCELLED"
        assert results[1].json() == {"value": "合成"}
        assert (await api.post(cancel, headers=owner)).status_code == 404
        assert (await api.post(f"/agents/probe/runs/{second}/cancel", headers=b)).status_code == 404
    assert {row["run_id"]: row["outcome"] for row in service_logs("run.finished")} == {
        first: "cancelled",
        second: "success",
    }
    assert [row["run_id"] for row in service_logs("run.cancel_requested")] == [first]
