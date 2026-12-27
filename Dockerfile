FROM node:26-slim AS web-app
COPY --from=ghcr.io/pnpm/pnpm:12 /opt/pnpm /opt/pnpm
RUN ln -s /opt/pnpm/pnpm /usr/local/bin/pnpm
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-install-project --no-cache
COPY backend/ ./
RUN uv sync --locked --no-cache
COPY --from=web-app /app/frontend/dist /app/frontend/dist
RUN useradd --system news-feed && install --directory --owner=news-feed data
USER news-feed
CMD [".venv/bin/uvicorn", "news_feed.app:app", "--host", "0.0.0.0", "--port", "8000"]
