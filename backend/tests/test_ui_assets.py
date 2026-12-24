"""先在 frontend/ 完成 pnpm install --frozen-lockfile 和 pnpm run build，再从 backend/ 执行本文件。"""

from tests.integration.smoke import workbench_assets

from app.core.config import APP_DIR


async def test_page_and_home_redirect(client):
    assert (
        APP_DIR.parent.parent / "frontend/dist/index.html"
    ).is_file(), "请在 frontend/ 执行 pnpm install --frozen-lockfile 和 pnpm run build"
    redirect = await client.get("/home", follow_redirects=False)
    assert redirect.is_redirect
    assert redirect.headers["location"] == "/home/index.html"
    page = await client.get(redirect.headers["location"])
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    directory = await client.get("/home/", follow_redirects=True)
    assert directory.status_code == 200 and directory.content == page.content
    assets = workbench_assets(page.text)
    assert any(path.startswith("/home/assets/") and path.endswith(".js") for path in assets)
    for resource in sorted(assets):
        response = await client.get(resource)
        assert response.status_code == 200
        expected = "javascript" if resource.endswith(".js") else "text/css"
        assert expected in response.headers["content-type"]
