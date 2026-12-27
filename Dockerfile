# 基础镜像与包源可通过 build args 覆盖（国内网络 / 镜像环境见 .env.example）
ARG NODE_IMAGE=node:22-alpine
ARG PYTHON_IMAGE=python:3.12-slim
ARG NPM_REGISTRY=https://registry.npmjs.org
ARG PIP_INDEX_URL=https://pypi.org/simple

# ---------- 1) Build frontend ----------
FROM ${NODE_IMAGE} AS frontend
ARG NPM_REGISTRY
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm config set registry ${NPM_REGISTRY} \
    && npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- 2) Runtime ----------
FROM ${PYTHON_IMAGE} AS runtime
ARG PIP_INDEX_URL
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPSDOCK_DATA_DIR=/data \
    OPSDOCK_PORT=8080
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -i ${PIP_INDEX_URL} -r backend/requirements.txt
COPY backend/ backend/
COPY templates/ templates/
COPY launcher/ launcher/
COPY --from=frontend /build/dist frontend/dist
RUN useradd -m -u 10001 opsdock \
    && mkdir -p /data \
    && chown -R opsdock:opsdock /data /app
USER opsdock
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=3)"
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8080"]
