#!/usr/bin/env bash
# Fatiar vídeo longo em pedaços que cabem no Supabase (1 GB no plano gratuito do Supabase).
#
# Cada fatia sai em 720p, ~1 Mbps, pronta para o motor cortar. O motor apaga a
# fatia depois de tirar os cortes, então o espaço não acumula.
#
# Uso: deploy/fatiar_video.sh video.mp4 [pasta_saida] [minutos_por_fatia]
set -euo pipefail

ENTRADA="${1:?uso: deploy/fatiar_video.sh video.mp4 [pasta] [minutos]}"
SAIDA="${2:-fatias}"
MINUTOS="${3:-5}"

[ -f "$ENTRADA" ] || { echo "não achei $ENTRADA" >&2; exit 1; }
mkdir -p "$SAIDA"

ffmpeg -hide_banner -loglevel error -y -i "$ENTRADA" \
    -vf "scale=-2:720" \
    -c:v libx264 -preset veryfast -crf 28 -maxrate 1200k -bufsize 2400k \
    -c:a aac -b:a 96k -ac 2 \
    -force_key_frames "expr:gte(t,n_forced*$((MINUTOS * 60)))" \
    -f segment -segment_time $((MINUTOS * 60)) -reset_timestamps 1 \
    "$SAIDA/fatia-%03d.mp4"

echo "fatias em $SAIDA:"
du -h "$SAIDA"/*.mp4 | sed 's/^/  /'
echo "total: $(du -ch "$SAIDA"/*.mp4 | tail -1 | cut -f1)"
