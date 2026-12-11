#!/bin/bash
# Record ~/video.sh in a 1920x1080 virtual display: raw, unedited, no voiceover.
OUT=${1:-~/tickproof-demo-raw.mp4}
for p in $(pgrep -f qemu-system); do sudo taskset -a -cp 0-2 $p >/dev/null; done
export DISPLAY=:99
pkill Xvfb; sleep 1
taskset -c 3 Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp & XV=$!
sleep 2
taskset -c 3 xterm -xrm "XTerm*allowFontOps: true" -geometry 184x52+0+0 -fa "DejaVu Sans Mono" -fs 12 -bg "#0d1117" -fg "#e6edf3" -bc -T TickProof \
  -e bash -c "sleep 1; ~/video.sh; sleep 2" & XT=$!
sleep 1
taskset -c 3 ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -framerate 15 -draw_mouse 0 -i :99 \
  -c:v libx264 -preset ultrafast -crf 20 -threads 1 -pix_fmt yuv420p -movflags +faststart "$OUT" & FF=$!
wait $XT
kill -INT $FF; wait $FF
kill $XV
ls -la "$OUT"
