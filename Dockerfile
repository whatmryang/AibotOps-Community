ARG FRONTEND=web
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/src ./src
COPY frontend/index.html frontend/vite.config.js ./
RUN npm run build
FROM scratch AS prebuilt
COPY frontend/dist /web/dist
FROM ${FRONTEND} AS assets
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/community
COPY backend/requirements.txt .
RUN --mount=type=bind,source=backend,target=/src \
    if [ -d /src/wheels ]; then pip install --no-index --find-links /src/wheels -r requirements.txt; else pip install --no-cache-dir --retries 5 --timeout 90 -r requirements.txt; fi
RUN useradd -u 10001 -M ops && mkdir data security backups && chown ops data security backups
COPY backend/main.py backend/metrics.py backend/guard.py backend/delivery.py backend/recovery.py backend/expert.py backend/registration.py backend/
COPY --from=assets /web/dist frontend/dist/
USER 10001
EXPOSE 8180
HEALTHCHECK --interval=15s --timeout=5s --start-period=8s --retries=3 \
  CMD ["python","-c","import os,urllib.request as u,urllib.parse as p; h={'Host':p.urlsplit(os.environ['CE_ORIGIN']).netloc}; u.build_opener(u.ProxyHandler({})).open(u.Request('http://127.0.0.1:8180/api/health',headers=h),timeout=3)"]
CMD ["python","-m","uvicorn","main:app","--app-dir","backend","--host","0.0.0.0","--port","8180","--no-proxy-headers","--no-access-log","--ws-max-size","65536"]

