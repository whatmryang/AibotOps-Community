ARG FRONTEND=web
FROM node:22-alpine AS web
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY backend/app/enterprise/license/plans.json /build/backend/app/enterprise/license/plans.json
COPY frontend/ ./
RUN npm run build

FROM scratch AS prebuilt
COPY frontend/dist /build/frontend/dist

FROM ${FRONTEND} AS assets
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AIBOTOPS_DATA_DIR=/app/backend/data
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir --retries 5 --timeout 90 -r requirements.txt && \
    useradd -u 10001 -M ops && mkdir -p /app/backend/data && chown 10001:10001 /app/backend/data && chmod 0700 /app/backend/data
COPY backend/app /app/backend/app
COPY backend/assets /app/backend/assets
COPY --from=assets /build/frontend/dist /app/frontend/dist
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python3","-B","-c","import urllib.request,json; d=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)); assert d['status']=='ok'"]
CMD ["python3","-B","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
