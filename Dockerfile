FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY playset_hub ./playset_hub
RUN uv sync --frozen --no-dev
RUN useradd --uid 1000 --create-home playset && mkdir /data /themes && chown playset /data /themes
USER playset
# Host networking is expected (see deploy/compose.yaml): the app finds the hub and the
# speaker by multicast, and the speaker fetches clips from the app.
CMD ["/app/.venv/bin/python", "-m", "playset_hub", "--themes", "/themes", "--data", "/data", "--config", "/data/config.json"]
