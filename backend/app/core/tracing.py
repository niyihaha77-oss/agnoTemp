"""按服务启用 Agno 本地追踪。只导出平台主动创建的元数据 Span。"""

import asyncio
import logging
from contextlib import asynccontextmanager
from time import time_ns

from agno.tracing import DatabaseSpanExporter
from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExportResult
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace import Span, StatusCode, get_current_span, set_span_in_context

from .config import Settings
from .observability import log_event, project, public_fields, request_context


class _LocalExporter(DatabaseSpanExporter):
    def __init__(self, db, profile: str):
        super().__init__(db)
        self.profile = profile

    def export(self, spans):
        result = super().export(spans)
        if result == SpanExportResult.FAILURE:
            log_event("tracing.export_failed", level=logging.WARNING, environment=self.profile)
        return result


@asynccontextmanager
async def trace_store(settings: Settings, *, has_entries: bool):
    if not (has_entries and settings.trace_enabled and settings.trace_sample_rate):
        yield None
        return

    from agno.db.sqlite import SqliteDb
    from sqlalchemy.exc import SQLAlchemyError

    db = None
    try:
        db = SqliteDb(db_file=str(settings.trace_file))
        # 引擎按需连接，在报告就绪前检查路径和数据库。离开连接即回滚。
        with db.db_engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            connection.exec_driver_sql("PRAGMA schema_version")
    except (OSError, SQLAlchemyError) as exc:
        if db is not None:
            db.close()
        log_event(
            "tracing.unavailable",
            level=logging.WARNING,
            environment=settings.profile,
            error_type=type(exc).__name__,
        )
        yield None
        return
    # 独立 Provider，不更改宿主配置，也不把追踪数据库作为会话库交给 AgentOS。
    provider = TracerProvider(
        sampler=ParentBased(TraceIdRatioBased(settings.trace_sample_rate)), shutdown_on_exit=False
    )
    try:
        provider.add_span_processor(
            BatchSpanProcessor(_LocalExporter(db, settings.profile), schedule_delay_millis=1000)
        )
        yield provider.get_tracer(project["name"], project["version"])
    finally:
        await asyncio.to_thread(provider.shutdown)
        db.close()


def start_run(fields: dict) -> Span | None:
    context = request_context.get()
    if not context or not context.tracer:
        return None
    kind = fields["entry_kind"]
    attributes = {
        "service.name": project["name"],
        "service.version": project["version"],
        "environment": context.environment,
        "correlation_id": context.correlation_id,
        f"agno.{kind}.id": fields["entry_id"],
    }
    upstream = get_current_span().get_span_context()
    if upstream.is_valid:
        attributes["upstream_trace_id"] = f"{upstream.trace_id:032x}"
    # 各次公开运行独立采样，避免同一上游请求中的多个入口互相覆盖。
    root = context.tracer.start_span(f"{kind}.run", context=Context(), attributes=attributes)
    if root.is_recording():
        context.run_span = root
        return root
    return None


def finish_span(span: Span | None, fields: dict, *, end: int | None = None) -> None:
    if span is None:
        return
    span.set_attributes({k: v for k, v in public_fields(fields).items() if v is not None})
    span.set_status(StatusCode.OK if fields["outcome"] == "success" else StatusCode.ERROR)
    span.end(end_time=end)


def record_detail(event: str, fields: dict, *, end: int | None = None) -> None:
    """明细只写 DEBUG 和已采样的追踪，不向外部注册全局处理器。"""
    context = request_context.get()
    child = None
    if context and context.tracer and context.run_span and context.run_span.is_recording():
        end = end or time_ns()
        duration = fields.get("duration_ms") or 0
        child = context.tracer.start_span(
            event,
            context=set_span_in_context(context.run_span),
            start_time=end - int(duration * 1_000_000),
        )
        finish_span(child, fields, end=end)
    log_event(event, level=logging.DEBUG, event_span=child, **fields)
