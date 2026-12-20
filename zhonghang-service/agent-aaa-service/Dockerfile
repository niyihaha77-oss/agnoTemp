FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGNO_TELEMETRY=false \
    AGENT_HOST=127.0.0.1 \
    AGENT_PORT=7777

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default

WORKDIR /app

COPY basic-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check

COPY basic-service/app .
COPY web/app static/
COPY web/nginx/nginx.conf /etc/nginx/conf.d/default.conf
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh && test -f /app/main.py && bash -n entrypoint.sh && nginx -t

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1/api/health', timeout=2).close()"]

ENTRYPOINT ["./entrypoint.sh"]
