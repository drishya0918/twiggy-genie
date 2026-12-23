# syntax=docker/dockerfile:1.7
# Twiggy Commerce API + MCP server. Built in GitHub Actions, pushed to ECR, run on Lightsail.

FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY apps/api/src apps/api/src
COPY apps/agent/src apps/agent/src
COPY packages/evals/src packages/evals/src
RUN python -m venv /venv && /venv/bin/pip install --upgrade pip && /venv/bin/pip install '.[agent]'

FROM python:3.12-slim AS runtime
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
RUN useradd --create-home --uid 10001 twiggy
WORKDIR /app
COPY --from=build /venv /venv
COPY alembic.ini ./
COPY apps/api/migrations apps/api/migrations
COPY data/twiggy_genie_v1 data/twiggy_genie_v1
COPY deploy/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
USER twiggy
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)" || exit 1
ENTRYPOINT ["/entrypoint.sh"]
