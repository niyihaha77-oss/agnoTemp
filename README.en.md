# Zhonghang Agent starter

This repository includes a Python 3.13 and Agno 2.5.5 service, an AgentOS API, an AG-UI stream and a local test page. The default example extracts explicitly marked action items without an external model or credentials.

From the repository root, run `docker compose up --build` and visit [the workbench](http://127.0.0.1:7777/home/index.html). To run natively, enter `zhonghang-service/agent-aaa-service/basic-service` and run `uv run --locked python app/main.py`.

Read the [technical guide](README.md), [collaboration rules](AGENTS.md) and [repository tree](PROJECT_TREE.md) before extending the template.
