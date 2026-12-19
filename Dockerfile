# syntax=docker/dockerfile:1
# Servico de corte: precisa de ffmpeg e de memoria; roda separado.
FROM python:3.12-slim

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends ffmpeg

WORKDIR /app
# Dependencias ANTES do codigo + cache mount do pip: deploy de codigo
# nao baixa wheel de novo.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt
COPY . .

ENV PORT=8000
CMD ["sh", "-c", "uvicorn worker_cortes:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 20"]
