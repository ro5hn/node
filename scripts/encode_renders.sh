#!/usr/bin/env bash
# Turns the JPEG frames from build_render.py into one H.264 MP4 per surface for the upload form
# (MP4, exact resolution, up to 500 MB each). Needs ffmpeg (macOS: brew install ffmpeg).
#   bash scripts/encode_renders.sh [frames folder] [fps]
set -euo pipefail
DIR="${1:-$HOME/Downloads/node_renders}"
FPS="${2:-30}"
LIMIT=$((500 * 1000 * 1000))

for name in wall pool1 pool2; do
  frames="$DIR/$name"
  if ! ls "$frames/${name}_"*.jpg >/dev/null 2>&1; then
    echo "skip $name: no frames in $frames"
    continue
  fi
  out="$DIR/$name.mp4"
  if [ "$name" = wall ]; then rate=60M; else rate=25M; fi
  ffmpeg -y -loglevel error -stats -framerate "$FPS" -i "$frames/${name}_%05d.jpg" \
    -c:v libx264 -preset slow -crf 18 -maxrate "$rate" -bufsize "$rate" \
    -pix_fmt yuv420p -movflags +faststart "$out"
  size=$(wc -c < "$out" | tr -d ' ')
  res=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$out")
  echo "$out: $res, $((size / 1000000)) MB"
  if [ "$size" -gt "$LIMIT" ]; then echo "  WARNING over 500 MB: lower Duration or the rate in this script"; fi
done
