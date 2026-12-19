# syntax=docker/dockerfile:1
# Servico de corte: precisa de ffmpeg e de memoria; roda separado.
FROM python:3.12-slim

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core

WORKDIR /app
# Dependencias ANTES do codigo + cache mount do pip: deploy de codigo
# nao baixa wheel de novo.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt
COPY . .

RUN mkdir -p /data
ENV DATA_DIR=/data
ENV PORT=8000
CMD ["python", "-m", "novo", "servidor-motor"]
