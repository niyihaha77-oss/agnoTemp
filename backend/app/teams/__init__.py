"""公开团队定义和工厂，业务直接从 app.teams 导入。"""

from .factory import TeamSpec, ValidatedStreamTeam, ValidatedTeam, build_structured_team

__all__ = ["TeamSpec", "ValidatedStreamTeam", "ValidatedTeam", "build_structured_team"]
