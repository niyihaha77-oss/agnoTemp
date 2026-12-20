"""环境预检与服务启动共用的环境选择规则，只依赖标准库。"""

from collections.abc import Mapping


def select_profile(env: Mapping[str, str]) -> str:
    if "APP_ENV" in env or env.get("_AGNO_APP_ENV_SET") == "1":
        raise ValueError("环境变量冲突，移除 APP_ENV 并使用 SPRING_PROFILES_ACTIVE 选择环境")
    profile = env.get("SPRING_PROFILES_ACTIVE", "dev")
    if profile not in {"dev", "test", "prod"}:
        raise ValueError("SPRING_PROFILES_ACTIVE 只支持 dev、test、prod")
    return profile
