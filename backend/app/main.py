"""从 backend 目录执行 uv run --locked python -m app.main。"""

import logging
import sys

import uvicorn

from app.application import create_app
from app.core.config import load_settings
from app.core.observability import configure_agno_logging, log_event

logging.basicConfig(format="%(message)s", stream=sys.stdout)
settings = None
try:
    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    configure_agno_logging(stream=sys.stdout, level=settings.log_level)
    app = create_app(settings)
except Exception as exc:
    log_event(
        "service.start_failed",
        level=logging.ERROR,
        environment=settings.profile if settings else "unknown",
        error_code="INITIALIZATION_FAILED",
        error_type=type(exc).__name__,
    )
    # 解析器和业务工厂抛出的异常可能包含整行配置，不能交给启动器打印。
    raise RuntimeError("服务初始化失败，请检查环境、配置文件和公开入口") from None

if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        # 应用生命周期已由 service.* 事件记录，沿用同一标准输出和脱敏处理。
        log_config=None,
        log_level="error" if settings.log_level == "ERROR" else "warning",
        access_log=False,
    )
