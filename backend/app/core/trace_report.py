"""只读查询本机 Agno 追踪。用 python -m app.core.trace_report --help 查看参数。"""

import argparse
import json
import math
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .config import APP_DIR, trace_path
from .observability import CORRELATION_ID, public_fields
from .profile import select_profile


def _summary(roots, *, by_protocol=False):
    groups = defaultdict(list)
    for row in roots:
        protocol = row["protocol"] if by_protocol else None
        groups[row["entry_kind"], row["entry_id"], protocol].append(row)
    entries = []
    for (kind, key, protocol), rows in sorted(groups.items()):
        counts = Counter(row["outcome"] for row in rows)
        item = {"entry_kind": kind, "entry_id": key, "runs": len(rows)}
        if by_protocol:
            item["protocol"] = protocol
        for outcome in ("success", "error", "timeout", "cancelled"):
            item[outcome] = counts[outcome]
        for field, label in (("duration_ms", "p95_ms"), ("ttft_ms", "p95_ttft_ms")):
            values = sorted(row[field] for row in rows if field in row)
            item[label] = values[math.ceil(0.95 * len(values)) - 1] if values else None
        for field in (
            "model_calls",
            "tool_calls",
            "tool_errors",
            "workflow_steps",
            "step_errors",
            "input_tokens",
            "output_tokens",
        ):
            values = [row[field] for row in rows if field in row]
            item[field] = sum(values) if values else None
        entries.append(item)
    return {"runs": len(roots), "entries": entries}


def report(
    path: Path,
    *,
    limit=100,
    trace_id=None,
    correlation_id=None,
    protocol=None,
    by_protocol=False,
    since=None,
    until=None,
):
    """只用根 Span 统计公开运行。相同关联 ID 取最近结束的一条。"""
    empty = [] if trace_id or correlation_id else _summary([])
    if not path.exists():
        return empty
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agno_spans'"
        ).fetchone():
            return empty
        if correlation_id:
            match = db.execute(
                "SELECT trace_id FROM agno_spans WHERE parent_span_id IS NULL "
                "AND json_extract(attributes, '$.correlation_id') = ? ORDER BY end_time DESC LIMIT 1",
                (correlation_id,),
            ).fetchone()
            if not match:
                return []
            trace_id = match[0]
        if trace_id:
            rows = db.execute(
                "SELECT name, span_id, parent_span_id, start_time, attributes "
                "FROM agno_spans WHERE trace_id = ? ORDER BY start_time",
                (trace_id,),
            )
            result = []
            for name, span, parent, start, data in rows:
                fields = json.loads(data)
                item = dict(
                    public_fields(fields),
                    name=name,
                    trace_id=trace_id,
                    span_id=span,
                    parent_span_id=parent,
                    start_time=start,
                )
                if not parent:
                    item["correlation_id"] = fields.get("correlation_id")
                    if "upstream_trace_id" in fields:
                        item["upstream_trace_id"] = fields["upstream_trace_id"]
                result.append(item)
            return result
        query = "SELECT attributes FROM agno_spans WHERE parent_span_id IS NULL"
        params = []
        if protocol:
            query += " AND json_extract(attributes, '$.protocol') = ?"
            params.append(protocol)
        if since:
            query += " AND end_time >= ?"
            params.append(since)
        if until:
            query += " AND end_time < ?"
            params.append(until)
        rows = db.execute(query + " ORDER BY end_time DESC LIMIT ?", [*params, limit])
        return _summary(
            [json.loads(data) for (data,) in rows], by_protocol=by_protocol or bool(protocol)
        )


def _utc_time(value: str) -> str:
    """与 Agno 存储的 UTC ISO 字符串对齐，保留微秒精度。"""
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is not None:
            return timestamp.astimezone(UTC).isoformat()
    except (ValueError, OverflowError):
        pass
    raise argparse.ArgumentTypeError("请使用带时区的 ISO 8601 时间，如 2026-01-01T00:00:00Z")


def main(argv=None):
    parser = argparse.ArgumentParser(description="汇总最近的已采样运行，或查看单次运行的 Span")
    parser.add_argument(
        "--profile", choices=["dev", "test", "prod"], help="默认跟随 SPRING_PROFILES_ACTIVE"
    )
    query = parser.add_mutually_exclusive_group()
    query.add_argument("--limit", type=int, help="汇总条数，默认 100，最多 1000")
    query.add_argument("--trace-id", help="查询 32 位十六进制追踪 ID")
    query.add_argument("--correlation-id", help="查询关联 ID 对应的最近一次运行")
    parser.add_argument(
        "--protocol", choices=["json", "agui", "events", "native"], help="只汇总指定协议"
    )
    parser.add_argument("--by-protocol", action="store_true", help="按入口和协议分别汇总")
    parser.add_argument("--since", type=_utc_time, help="运行结束时间下限，含该时刻，须带时区")
    parser.add_argument("--until", type=_utc_time, help="运行结束时间上限，不含该时刻，须带时区")
    args = parser.parse_args(argv)
    if args.limit is not None and not 1 <= args.limit <= 1000:
        parser.error("--limit 必须在 1 至 1000 之间")
    if args.trace_id is not None and not re.fullmatch(r"[a-fA-F0-9]{32}", args.trace_id):
        parser.error("追踪 ID 格式不正确")
    if args.correlation_id is not None and not CORRELATION_ID.fullmatch(args.correlation_id):
        parser.error("关联 ID 格式不正确")
    if (args.trace_id or args.correlation_id) and (
        args.protocol or args.by_protocol or args.since or args.until
    ):
        parser.error("协议和时间筛选仅用于汇总，不能与单次运行查询同时使用")
    if args.since and args.until and args.since >= args.until:
        parser.error("--since 必须早于 --until")
    try:
        profile = args.profile or select_profile(os.environ)
        rows = report(
            trace_path(APP_DIR, profile),
            limit=args.limit or 100,
            trace_id=args.trace_id.lower() if args.trace_id else None,
            correlation_id=args.correlation_id,
            protocol=args.protocol,
            by_protocol=args.by_protocol,
            since=args.since,
            until=args.until,
        )
    except (sqlite3.Error, OSError, ValueError, KeyError):
        parser.error("无法查询，请检查环境、追踪库格式和读取权限")
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
