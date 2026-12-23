"""对照原生表单声明和 Agno 实际收到的文件，使用离线入口。"""

import pytest
from probe import probe_spec
from test_composition import GROUP, connect

from app.harness.outputs import StructuredRun


@pytest.mark.parametrize("kind,entry", [("agent", "probe"), ("team", "group")])
async def test_native_upload_contract_and_files(settings, monkeypatch, kind, entry):
    received = []
    original = StructuredRun.arun

    def capture(self, *args, **kwargs):
        if self.id == entry:
            received.extend((f.filename, f.content) for f in kwargs.get("files") or [])
        return original(self, *args, **kwargs)

    monkeypatch.setattr(StructuredRun, "arun", capture)
    async with connect(settings, monkeypatch, probe_spec(), GROUP) as client:
        schema = (await client.get("/openapi.json")).json()
        operation = schema["paths"][f"/{kind}s/{{{kind}_id}}/runs"]["post"]
        form = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
        body = schema["components"]["schemas"][form["$ref"].split("/")[-1]]
        assert "message" in body["required"]
        assert "files" not in body["required"]
        variants = body["properties"]["files"]["anyOf"]
        [item] = [v["items"] for v in variants if v.get("type") == "array"]
        assert item["type"] == "string"
        assert (
            item.get("contentMediaType") == "application/octet-stream"
            or item.get("format") == "binary"
        )

        url = f"/{kind}s/{entry}/runs"
        fields = {"message": "离线输入", "stream": "false"}
        files = [("one.txt", b"first"), ("two.txt", "第二份".encode())]
        response = await client.post(
            url, data=fields, files=[("files", (name, data, "text/plain")) for name, data in files]
        )
        assert response.status_code == 200
        assert received == files
        invalid = await client.post(
            url, data=fields, files={"files": ("invalid.bin", b"opaque", "application/x-binary")}
        )
        assert invalid.status_code == 400
        assert received == files
