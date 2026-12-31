#!/usr/bin/env bash
# Joins Veo intro + rendered main sequence (+ chiptune) + Veo outro into the final video.
set -euo pipefail
FF=${FFMPEG:-ffmpeg}
"$FF" -y -loglevel error \
 -i assets/veo/intro.mp4 -i out/main_silent.mp4 -i out/main_audio.wav -i assets/veo/outro.mp4 \
 -loop 1 -i render/intro_overlay.png -loop 1 -i render/outro_overlay.png -filter_complex "
[0:v]scale=1280:720:flags=lanczos,fps=30,format=yuv420p,setsar=1[iv0];
[4:v]format=rgba,fade=in:st=2:d=0.3:alpha=1[io];
[iv0][io]overlay=shortest=1:enable='between(t,2,8)',fade=out:st=7.6:d=0.4[iv];
[0:a]aformat=sample_rates=44100:channel_layouts=stereo,afade=out:st=7.4:d=0.6[ia];
[1:v]scale=in_range=pc:out_range=tv,format=yuv420p,setsar=1[mv];
[2:a]aformat=sample_rates=44100:channel_layouts=stereo[ma];
[3:v]scale=1280:720:flags=lanczos,fps=30,format=yuv420p,setsar=1,fade=in:st=0:d=0.4[ov0];
[5:v]format=rgba,fade=in:st=3:d=0.6:alpha=1[oo];
[ov0][oo]overlay=shortest=1:enable='gte(t,3)',fade=out:st=7.3:d=0.7[ov];
[3:a]aformat=sample_rates=44100:channel_layouts=stereo,afade=in:st=0:d=0.3,afade=out:st=7.0:d=1.0[oa];
[iv][ia][mv][ma][ov][oa]concat=n=3:v=1:a=1[v][a0];[a0]loudnorm=I=-15:TP=-1.5,aresample=44100[a]" \
 -map "[v]" -map "[a]" -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -color_range tv -c:a aac -b:a 192k -movflags +faststart out/asuran-2026-insert-coin.mp4
