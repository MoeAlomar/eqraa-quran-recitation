FROM python:3.13-slim
RUN pip install --no-cache-dir fastapi==0.170.2 uvicorn==0.58.0
WORKDIR /app
COPY collect/server.py .
COPY fast_test/record_others.html fast_test/volunteer_text.json fast_test/volunteer_ayat.json page/
ENV PAGE_FOLDER=/app/page DATA_FOLDER=/data
USER 10001
# Only Caddy can reach this port, so we trust the address it passes on. One worker, so the limits count everything.
# 400 open connections: a browser keeps its connection for a few seconds, so 50 new visitors a second need about 300. Uploads have their own limit, AT_ONCE.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--limit-concurrency", "400", "--proxy-headers", "--forwarded-allow-ips", "*"]
