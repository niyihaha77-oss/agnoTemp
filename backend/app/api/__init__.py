"""平台公开接口与健康检查。"""

from .routes import api_router, run_error_response

__all__ = ["api_router", "run_error_response"]
