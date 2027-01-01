# INSERT COIN: Asuran's 2026 on DEV

My 2026 on DEV, archived as an 8-bit arcade game. Every DEV challenge entry I published is a **level**, grouped into **worlds** by partner challenge (Sentry Bug Smash, Sanity, Kaggle, Hugging Face x Gemma, Presage and others). A panel of three Google AI judges scores every level. Posts outside challenges are **side quests**.

Entry for the [DEV New Year Challenge: Build Your 2026 Archive](https://dev.to/challenges/new-year-2026-12-30), prize category **Best Use of Google AI**.

Live archive: https://dev2026-arcade.vercel.app (arrow keys and Enter work on the world map)

Video, 2:26 with sound: https://dev2026-arcade.vercel.app/insert-coin.mp4

- `out/asuran-2026-insert-coin.mp4`: the 2:26 video (also served from `site/insert-coin.mp4`)
- `site/`: the explorable archive (static, no dependencies; serve with any static host)

## Where Google AI is used (all through one GMI Cloud key)

| Job | Google model | Script |
|---|---|---|
| Judge panel: score 26 challenge entries on creativity, technical execution, writing, partner-tech use, plus a one-line comment and a "power-up" name | `google/gemma-4-26b-a4b-it`, `google/gemini-3.1-pro-preview`, `google/gemini-4-neon` | `scripts/score_projects.py` |
| Narrator: on-screen captions for every world, intro and outro, written from the scored data | `google/gemini-3.1-pro-preview` | `scripts/score_projects.py` |
| Pixel art for the title, 8 worlds, side quests and finale (4K originals not committed; 1920px copies in `render/img/`) | `gemini-3-pro-image` | `scripts/gen_media.py` |
| 8 s intro and outro clips with generated audio, first frame taken from the pixel art | `veo-3.1-generate-001` | `scripts/gen_media.py` |

Chat calls go to GMI's OpenAI-compatible endpoint (`api.gmi-serving.com/v1/chat/completions`). Image and video jobs go through GMI's request queue (`console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests`). See `scripts/gmi.py`.

Scoring formula: `level score = round(mean of 4 criteria across 3 judges * 1000) + reactions * 50 + comments * 100`. Raw judge answers are cached in `data/judge_cache/`.

## Pipeline

```bash
export GMI_API_KEY=...                       # never committed
python3 scripts/score_projects.py            # data/posts.json -> data/scores.json
python3 scripts/gen_media.py                 # assets/art/*.png, assets/veo/*.mp4
python3 -c "..."                             # downscale art to render/img/*.jpg (1920px)
node render/capture.mjs out/main_silent.mp4 30   # deterministic canvas render -> ffmpeg
python3 scripts/make_audio.py                # chiptune + SFX synced to render/timeline.json
scripts/assemble.sh                          # Veo intro + main + Veo outro -> final mp4
```

`render/video.html` draws each frame as a pure function of time (`window.renderAt(t)`), so the capture is frame-exact. Open it with `?play` to watch it live. The soundtrack is synthesized with NumPy (square-wave lead, triangle bass, noise drums) and every SFX is keyed to a cue the renderer emits.

`data/posts.json` came from the public DEV API (`/api/articles?username=zkasuran`).

## Credits

Fonts: Press Start 2P (CodeMan38) and VT323 (Peter Hull), SIL Open Font License, from google/fonts.
