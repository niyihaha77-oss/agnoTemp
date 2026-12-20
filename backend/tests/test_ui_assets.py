"""先在 frontend/ 完成 npm ci 和 npm run build，再从 backend/ 执行本文件。"""

import re

from app.core.config import APP_DIR


async def test_page_and_home_redirect(client):
    assert (
        APP_DIR.parent.parent / "frontend/dist/index.html"
    ).is_file(), "请在 frontend/ 执行 npm ci 和 npm run build"
    page = await client.get("/home/", follow_redirects=True)
    assert page.status_code == 200
    assert "会议简报助手" in page.text
    for resource in ("index.js", "index.css"):
        assert (await client.get(f"/home/{resource}")).status_code == 200
    assert "工单分诊助手" in page.text
    assets = re.findall(r'href="(/home/assets/[^"]+\.js)"', page.text)
    assert assets
    for resource in assets:
        response = await client.get(resource)
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
