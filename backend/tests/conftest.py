from shutil import copytree

import httpx
import pytest

from app.application import create_app
from app.core.config import APP_DIR, load_settings


@pytest.fixture(scope="session")
def config_root(tmp_path_factory):
    # 只复制非敏感模板，测试从不读取开发者本机的 .env。
    root = tmp_path_factory.mktemp("isolated_config")
    copytree(APP_DIR / "resources", root / "resources")
    return root


@pytest.fixture
def settings(config_root):
    return load_settings(config_root, {"SPRING_PROFILES_ACTIVE": "test"})


@pytest.fixture
async def client(settings):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client
