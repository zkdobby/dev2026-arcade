#!/usr/bin/env python3
"""Generate art + Veo clips for "INSERT COIN: Asuran's 2026 on DEV" via GMI Cloud.

Google models only: gemini-3-pro-image (stills), veo-3.1-generate-001 /
veo-3.1-fast-generate-001 (clips). Idempotent: existing files are skipped.

Run:  GMI_API_KEY=... python3 scripts/gen_media.py
Order: title + finale stills first (they are the Veo first frames), then both
Veo jobs are submitted, the remaining stills are generated while Veo renders,
then the Veo jobs are polled and downloaded.
"""
import json, os, re, struct, subprocess, sys, threading, time, urllib.error
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmi  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "assets", "art")
VEO = os.path.join(ROOT, "assets", "veo")
URLS_JSON = os.path.join(ART, "urls.json")
MANIFEST = os.path.join(ROOT, "assets", "manifest.json")
FFMPEG = "/projects/sandbox/.venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2"

IMG_MODEL = "gemini-3-pro-image"
VEO_MODEL = "veo-3.1-generate-001"
VEO_FAST = "veo-3.1-fast-generate-001"

STYLE = ("16-bit pixel art, dark navy background (#0a0f1f), neon accents in DEV indigo (#3b49df) "
         "and arcade magenta/cyan, crisp pixels, no text, no logos, no words")
# Retry 1 and 2 use slightly rephrased style wording (safety filters / flaky outputs).
STYLE_ALT = [
    STYLE,
    "Retro 16-bit video game pixel art scene. Deep navy backdrop (#0a0f1f) with glowing indigo (#3b49df), "
    "magenta and cyan neon highlights. Sharp pixel edges. Absolutely no lettering, logos or writing.",
    "Charming SNES-era pixel art illustration on a dark blue-black background, indigo, pink and teal neon glow, "
    "clean pixel grid, wordless image without any letters or symbols.",
]

IMAGES = {
    "title": "A glowing arcade cabinet in a dark room, the screen casting colorful glow, confetti of pixels floating in the air.",
    "w_bugswamp": "A swamp full of pixel bugs being caught by a tiny debugging robot with a net, fifteen captured bugs in glowing jars.",
    "w_weekend": "A cozy weekend workshop, a dog napping on a rug, a laptop telling a bedtime story to a sleeping child silhouette in a small bed, stars visible through the window.",
    "w_sanity": "A library of floating documents arguing with each other, empty speech bubbles without text between them.",
    "w_kaggle": "A courtroom where code snippets stand on the witness stand and are judged by a robot judge, a wolf crying in the corner.",
    "w_dogfood": "A hackathon trophy with a cryptographic wax seal, surrounded by a chain of glowing verified blocks with check marks.",
    "w_gemma": "A frosty garden with small seedlings sprouting from snow, a street parking sign post, a small glowing gem in the center.",
    "w_chess": "A chessboard where a small robot agent checkmates a glitching, pixel-corrupted AI opponent.",
    "w_presage": "A calm scene with no people: gentle breathing waves of light, a padlock shaped like a closed eye, soft glow.",
    "sidequests": "A top-down fantasy world map with many small winding side paths, treasure chests scattered along them.",
    "finale_2027": "A giant pixel door swinging open onto a bright glowing horizon, a next-level, new-world vibe.",
}

VIDEOS = {
    "intro": {
        "first_frame": "title",
        "prompts": [
            "Cinematic slow dolly-in on a retro arcade cabinet in a dark room. The CRT screen flickers on with pixel-art fireworks and a big glowing number 2026 made of pixels. Coin drops into slot with a satisfying clink, 8-bit power-on jingle, ambient room hum.",
            "Slow cinematic push-in toward a retro arcade machine in a dim room. Its CRT screen powers on with pixel fireworks and a large glowing pixel number 2026. A coin clinks into the slot, an 8-bit start-up jingle plays, soft room hum.",
            "Camera glides slowly toward a vintage arcade cabinet glowing in darkness. Pixel-art fireworks burst on the screen around a big pixel 2026. Sound of a coin dropping, cheerful chiptune power-on melody, quiet ambient hum.",
        ],
    },
    "outro": {
        "first_frame": "finale_2027",
        "prompts": [
            "The arcade screen shows pixel fireworks fading as a giant pixel door opens to a bright horizon; the camera pushes through the door into light. Chiptune victory fanfare, crowd-like 8-bit cheers.",
            "Pixel-art fireworks fade out while a huge pixel door swings open onto a bright horizon; the camera moves forward through the doorway into light. Triumphant chiptune fanfare with 8-bit cheering sounds.",
            "Fading pixel fireworks, then an enormous pixel-art door opens revealing a radiant horizon, and the camera flies through into bright light. Victorious 8-bit music and retro game cheer sound effects.",
        ],
    },
}
VEO_NEG = "people, human faces, text, watermark, blurry, distorted"

_lock = threading.Lock()


def log(*a):
    with _lock:
        print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


manifest = load_json(MANIFEST, {"title": "INSERT COIN: Asuran's 2026 on DEV", "files": {}})
urls = load_json(URLS_JSON, {})


def record(rel, **info):
    with _lock:
        manifest["files"].setdefault(rel, {}).update(info)
        save_json(MANIFEST, manifest)


def save_url(name, url):
    with _lock:
        urls[name] = url
        save_json(URLS_JSON, urls)


def find_urls(obj, exts):
    """Collect http(s) URLs ending in one of exts anywhere in obj (skips base64 blobs)."""
    out = []
    if isinstance(obj, dict):
        for v in obj.values():
            out += find_urls(v, exts)
    elif isinstance(obj, list):
        for v in obj:
            out += find_urls(v, exts)
    elif isinstance(obj, str) and obj.startswith("http") and len(obj) < 2000:
        if re.search(r"\.(%s)(\?|$)" % "|".join(exts), obj, re.I):
            out.append(obj)
    return out


def err_text(e):
    if isinstance(e, urllib.error.HTTPError):
        try:
            body = e.read().decode(errors="replace")[:300]
        except Exception:
            body = ""
        return f"HTTP {e.code}: {body}"
    return f"{type(e).__name__}: {str(e)[:300]}"


def short_outcome(d):
    """Small, safe summary of a failed outcome (never dump base64)."""
    o = d.get("outcome")
    s = json.dumps(o)[:400] if o is not None else ""
    return re.sub(r"[A-Za-z0-9+/=]{200,}", "<blob>", s)


def run_job(model, payload, timeout):
    d = gmi.submit(model, payload)
    rid = d.get("request_id")
    if d.get("status") not in ("success", "failed", "cancelled"):
        d = gmi.poll(rid, every=10, timeout=timeout)
    return rid, d


# ---------------------------------------------------------------- checks
def check_png(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return False, "not a PNG"
    w, h = struct.unpack(">II", head[16:24])
    return True, {"width": w, "height": h, "bytes": os.path.getsize(path)}


def check_mp4(path):
    size = os.path.getsize(path)
    info = {"bytes": size}
    try:
        p = subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True, timeout=60)
        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", p.stderr)
        if m:
            info["duration_s"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        m = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", p.stderr)
        if m:
            info["width"], info["height"] = int(m[1]), int(m[2])
        info["has_audio"] = "Audio:" in p.stderr
    except Exception as e:
        info["probe_error"] = str(e)[:200]
    return size > 100_000, info


# ---------------------------------------------------------------- images
def image_urls(outcome):
    """(final, preview). gemini-3-pro-image returns a 1K preview first (also the
    thumbnail) and the full-resolution final image last in media_urls."""
    media = [m.get("url") for m in (outcome or {}).get("media_urls", []) if m.get("url")]
    if not media:
        media = find_urls(outcome, ["png", "jpg", "jpeg", "webp"])
    if not media:
        return None, None
    return media[-1], media[0]


MIN_WIDTH = 2000  # 4K 16:9 final is 5504x3072; the 1K preview is 1376x768


def _finish_image(name, rel, path, rid, d, prompt, attempt):
    final, preview = image_urls(d.get("outcome"))
    if d.get("status") != "success" or not final:
        return f"{d.get('status')}: {short_outcome(d)}"
    gmi.download(final, path)
    ok, info = check_png(path)
    if not ok:
        os.remove(path)
        return f"bad file: {info}"
    save_url(name, final)
    save_url(name + "_preview", preview)
    record(rel, model=IMG_MODEL, prompt=prompt, request_id=rid, status="success", attempts=attempt + 1,
           source_url=final, preview_url=preview, aspect_ratio="16:9", image_size="4K", check=info)
    log(f"OK {rel} {info['width']}x{info['height']} {info['bytes']//1024}KB (attempt {attempt+1})")
    return None


def gen_image(name):
    rel = f"assets/art/{name}.png"
    path = os.path.join(ROOT, rel)
    if os.path.exists(path):
        ok, info = check_png(path)
        if ok and info["width"] >= MIN_WIDTH:
            log(f"skip {rel} (exists)")
            return True
    # Resume: a previous successful request exists, re-fetch its outcome instead of re-generating.
    prev = manifest["files"].get(rel, {})
    if prev.get("request_id") and prev.get("status") == "success":
        try:
            d = gmi._req(f"{gmi.QUEUE_URL}/{prev['request_id']}")
            if _finish_image(name, rel, path, prev["request_id"], d, prev.get("prompt"),
                             prev.get("attempts", 1) - 1) is None:
                return True
        except Exception as e:
            log(f"{rel}: re-fetch failed ({err_text(e)}), regenerating")
    for attempt in range(3):
        prompt = f"{IMAGES[name]} Style: {STYLE_ALT[attempt]}"
        payload = {"prompt": prompt, "aspect_ratio": "16:9", "image_size": "4K", "image_output_format": "png"}
        rid, status = None, "error"
        try:
            rid, d = run_job(IMG_MODEL, payload, timeout=600)
            status = _finish_image(name, rel, path, rid, d, prompt, attempt)
            if status is None:
                return True
        except Exception as e:
            status = err_text(e)
        log(f"FAIL {rel} attempt {attempt+1}: {status}")
        record(rel, model=IMG_MODEL, prompt=prompt, request_id=rid, status=f"failed: {status}",
               attempts=attempt + 1)
        time.sleep(5)
    return False


# ---------------------------------------------------------------- videos
def gen_video(name):
    spec = VIDEOS[name]
    rel = f"assets/veo/{name}.mp4"
    path = os.path.join(ROOT, rel)
    if os.path.exists(path) and check_mp4(path)[0]:
        log(f"skip {rel} (exists)")
        return True
    frame_url = urls.get(spec["first_frame"] + "_preview") or urls.get(spec["first_frame"])
    # (model, resolution, use_first_frame) per attempt; prompts rephrase on each retry.
    prev = manifest["files"].get(rel, {})
    if prev.get("status") == "submitted" and prev.get("request_id"):
        log(f"{rel}: resuming in-flight request {prev['request_id']}")
        try:
            d = gmi.poll(prev["request_id"], every=15, timeout=1500)
            found = find_urls(d.get("outcome"), ["mp4"])
            if d.get("status") == "success" and found:
                gmi.download(found[0], path)
                ok, info = check_mp4(path)
                if ok:
                    record(rel, status="success", source_url=found[0], check=info)
                    log(f"OK {rel} {info}")
                    return True
        except Exception as e:
            log(f"{rel}: resume failed ({err_text(e)})")
    plan = [(VEO_MODEL, "1080p", True), (VEO_FAST, "1080p", True), (VEO_FAST, "720p", False)]
    for attempt, (model, res, use_frame) in enumerate(plan):
        prompt = spec["prompts"][attempt]
        payload = {"prompt": prompt, "durationSeconds": 8, "aspectRatio": "16:9", "generateAudio": True,
                   "personGeneration": "disallow", "resolution": res, "negativePrompt": VEO_NEG}
        if use_frame and frame_url:
            payload["image"] = frame_url
        rid, status = None, "error"
        try:
            try:
                d = gmi.submit(model, payload)
            except urllib.error.HTTPError as e:
                if res != "720p":  # resolution may be rejected for this mode; drop to 720p
                    log(f"{rel}: submit {model} {res} rejected ({err_text(e)[:120]}), retrying at 720p")
                    res = payload["resolution"] = "720p"
                    d = gmi.submit(model, payload)
                else:
                    raise
            rid = d.get("request_id")
            log(f"{rel}: submitted {model} {res} first_frame={'image' in payload} rid={rid}")
            record(rel, model=model, prompt=prompt, request_id=rid, status="submitted", attempts=attempt + 1,
                   resolution=res, first_frame=payload.get("image"))
            if d.get("status") not in ("success", "failed", "cancelled"):
                d = gmi.poll(rid, every=15, timeout=1500)
            status = d.get("status")
            found = find_urls(d.get("outcome"), ["mp4"])
            if status == "success" and found:
                gmi.download(found[0], path)
                ok, info = check_mp4(path)
                if ok:
                    record(rel, status="success", source_url=found[0], check=info)
                    log(f"OK {rel} {info}")
                    return True
                os.remove(path)
                status = f"bad file: {info}"
            else:
                status = f"{status}: {short_outcome(d)}"
        except Exception as e:
            status = err_text(e)
        log(f"FAIL {rel} attempt {attempt+1}: {status}")
        record(rel, model=model, prompt=prompt, request_id=rid, status=f"failed: {status}",
               attempts=attempt + 1, resolution=res)
        time.sleep(5)
    return False


def main():
    os.makedirs(ART, exist_ok=True)
    os.makedirs(VEO, exist_ok=True)
    results = {}
    # 1) first-frame stills (needed as Veo input image URLs)
    with ThreadPoolExecutor(2) as ex:
        for n, r in zip(["title", "finale_2027"], ex.map(gen_image, ["title", "finale_2027"])):
            results[n] = r
    # 2) submit both Veo jobs (each thread submits, polls, retries)
    vex = ThreadPoolExecutor(2)
    vfut = {n: vex.submit(gen_video, n) for n in VIDEOS}
    # 3) remaining stills while Veo renders
    rest = [n for n in IMAGES if n not in results]
    with ThreadPoolExecutor(4) as ex:
        for n, r in zip(rest, ex.map(gen_image, rest)):
            results[n] = r
    # 4) wait for videos
    for n, f in vfut.items():
        results[n] = f.result()
    vex.shutdown()
    failed = [n for n, ok in results.items() if not ok]
    log("DONE", f"{len(results) - len(failed)}/{len(results)} ok", "failed:", failed or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
