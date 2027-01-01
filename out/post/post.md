*This is a submission for the [DEV New Year Challenge: Build Your 2026 Archive](https://dev.to/challenges/new-year-2026-12-30)*

## What I Built

I joined DEV on August 11, 2026. In the 142 days since, I published 35 posts, and 26 of them were challenge entries for partners like Sentry, Sanity, Kaggle, Hugging Face, Google Gemma and Presage.

**INSERT COIN** turns that year into an 8-bit arcade run:

- Every partner challenge is a **world**: The Bug Swamp (Sentry Bug Smash), The Content Lake (Sanity), The Data Dungeon (Kaggle), The Gemma Grove (Hugging Face x Gemma), The Checkmate Castle (Sentry), The Pulse Cavern (Presage), plus the Weekend Warp Zone and the Dog Bowl (Dogfood Hackathon).
- Every challenge entry is a **level**, and a **panel of three Google AI judges** scores it on DEV's own judging criteria.
- The 9 posts that weren't challenge entries are **side quests**.
- The HUD keeps a running score, and the year ends on a high score table and a boss fight.

I wanted the archive to answer a question I couldn't answer myself: which of my partner projects actually used the partner's technology well? Rereading my own posts, I'm a biased judge. So I hired three unbiased-ish ones.

**Final high score: 228,833.** The boss level was my Sentry chess agent post ("My chess agent won. Its model played 1 move in 125."): 10,983 points, with a 10/10 for partner tech use from all three judges.

## Demo

The video is attached to this post (2 minutes 26 seconds, sound on: the chiptune and every blip are synced to the screen).

![Rapid-fire judging of the 15 Sentry Bug Smash levels](TEASER_URL)

The boss level, scored by all three judges:

![Boss level card with judge bars and score](BOSS_URL)

There is also an explorable version: a static site with a world map (arrow keys and Enter work), a card for every level with each judge's four scores, the judge comments, the high score table, and a stats screen.

![High score table](HIGHSCORES_URL)

## Code

REPO_URL

## How I Built It

### 1. The data

I pulled all 35 posts with the public DEV API (`/api/articles?username=zkasuran`, then `/api/articles/{id}` for each full markdown body). A post counts as a level if it carries `devchallenge` or a tag ending in `challenge` or `hackathon`. Each level goes to the world of its most specific partner tag, so my bedtime storyteller (tagged both `weekendchallenge` and `hf26challenge`) landed in the Gemma Grove.

### 2. How I used Google AI through GMI Cloud

Every AI step in this project runs on a Google model, and all of them go through a single GMI Cloud API key. GMI exposes Google's chat models through an OpenAI-compatible endpoint (`api.gmi-serving.com/v1/chat/completions`), and Google's image and video models through a request queue (`console.gmicloud.ai/.../requestqueue/apikey/requests`: submit a job, then poll it). My whole client is a 60-line `gmi.py` with `chat()`, `submit()` and `poll()`.

| Job | Google model on GMI | Calls |
|---|---|---|
| Judge 1 | Gemma 4 (`google/gemma-4-26b-a4b-it`) | 26 |
| Judge 2 | Gemini 3.1 Pro (`google/gemini-3.1-pro-preview`) | 26 |
| Judge 3 | Gemini 4 Neon (`google/gemini-4-neon`) | 26 |
| Narrator: every on-screen caption | Gemini 3.1 Pro | 1 |
| 11 pieces of 4K pixel art (title, 8 worlds, side quests, finale) | Gemini 3 Pro Image (`gemini-3-pro-image`) | 13 |
| Intro and outro clips with generated sound | Veo 3.1 (`veo-3.1-generate-001`) | 2 |

**The judge panel.** I picked three different Google models so that one model's taste wouldn't decide everything. Before scoring, I probed six Google models on GMI to see which ones reliably returned clean JSON. Each judge gets the post title, up to 12k characters of the body, the partner's name, and a rubric built from DEV's criteria: creativity, technical execution, writing quality and partner tech use, each 1 to 10. It also writes a one-line arcade-announcer comment that has to mention a concrete detail from the post, and names the post's "power-up" (the key technique). The 78 calls run in a thread pool, and every raw answer is cached on disk, so re-running the pipeline costs nothing.

```text
level score = round(mean of 4 criteria across 3 judges × 1000)
            + reactions × 50 + comments × 100
```

The judges did not flatter me. Six Bug Smash levels scored 1.3 to 3.3 on partner tech use, because those fixes landed in Biome, a Rust CLI, or my own scanner instead of Sentry's SDKs. "Nine green Monad tests hid a .find() parser bug, with zero Sentry tech in sight!" is fair. It is also the most useful thing this archive taught me: the Sentry fixes that scored 9+ were the ones where I instrumented Gemini, LangGraph or the Vercel AI SDK *through* Sentry, not next to it.

**The narrator.** Gemini 3.1 Pro got the scored data and wrote each world's caption (110 characters max, no clichés). It found the line I would have picked for the side quests: "We deleted a server but its tests passed, and made ten AI labs read one photo."

**The art and the clips.** Gemini 3 Pro Image painted every world from a shared style prompt (16-bit pixel art, navy background, DEV indigo plus neon magenta and cyan, no text), which kept 11 images consistent. Veo 3.1 then animated the title art into the intro (the arcade screen flickers on and shows a pixel 2026) and the finale door into the outro, using the generated images as first frames, with Veo's own audio for the coin clink and the fanfare.

### 3. Rendering the video

The middle 130 seconds are an HTML canvas page where every frame is a pure function of time: `renderAt(t)`. A Playwright script steps `t` at 30 fps, pulls each frame as a JPEG and pipes it straight into ffmpeg, so the render is frame-exact and takes about 90 seconds. The renderer also emits a cue list (coin, world entry, level clear, boss alarm, fanfare), and a small NumPy synth turns that list into the soundtrack: a square-wave arpeggio over Am F C G at 128 BPM, a triangle bass, noise drums, and an SFX for every cue. ffmpeg then joins the Veo intro, the main sequence and the Veo outro, and normalizes loudness.

The site is plain HTML, CSS and JavaScript with no build step, reading the same `scores.json`.

## Prize Categories

**Best Use of Google AI.** Gemma 4, Gemini 3.1 Pro and Gemini 4 Neon judge the 26 partner projects; Gemini 3.1 Pro writes the narration; Gemini 3 Pro Image paints the worlds; Veo 3.1 makes the intro and outro. All of it goes through one GMI Cloud key.

Pixel fonts: Press Start 2P and VT323 (SIL Open Font License).
