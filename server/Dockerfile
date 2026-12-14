FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; uv sync --frozen --no-dev --no-cache
COPY app app
COPY data data
COPY alembic alembic
COPY alembic.ini .
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--no-access-log"]
