#!/usr/bin/env python3
"""Score Asuran's 2026 DEV challenge entries with a panel of Google AI judges (via GMI Cloud).

Usage:  GMI_API_KEY=... python3 scripts/score_projects.py
Writes data/scores.json. Raw judge responses are cached in data/judge_cache/.
"""
import collections, concurrent.futures as cf, hashlib, json, os, re, sys, threading, time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gmi  # noqa: E402

DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "judge_cache")
JUDGES = ["google/gemma-4-26b-a4b-it", "google/gemini-3.1-pro-preview", "google/gemini-4-neon"]
NARRATOR = "google/gemini-3.1-pro-preview"
CRITERIA = ["creativity", "technical_execution", "writing_quality", "partner_tech_use"]
MAX_BODY = 12000
FORMULA = ("level score = round(mean of all 4 criteria (1-10) across all judges * 1000)"
           " + reactions * 50 + comments * 100; world total = sum of its level scores;"
           " high score = sum of all world totals")

# challenge tag -> (partner, arcade world name, what the partner tech is), most specific first
WORLD_DEFS = {
    "bugsmash": ("Sentry Bug Smash", "THE BUG SWAMP",
                 "Sentry's open-source SDKs/tools: finding and fixing real bugs in Sentry repos and showing Sentry-quality debugging"),
    "weekendchallenge": ("Weekend Challenge", "THE WEEKEND WARP ZONE",
                         "the weekend challenge prompt and the tools/APIs chosen (e.g. Gemini) to answer it"),
    "sanitychallenge": ("Sanity", "THE CONTENT LAKE",
                        "Sanity (Content Lake, GROQ, Studio, Sanity agent tooling)"),
    "kagglechallenge": ("Kaggle", "THE DATA DUNGEON",
                        "Kaggle (datasets, notebooks, competitions, benchmarks)"),
    "dogfoodhackathon": ("Dogfood Hackathon", "THE DOG BOWL",
                         "the hackathon's own tooling/platform, dogfooded to build something real"),
    "hf26challenge": ("Hugging Face x Gemma (hf26)", "THE GEMMA GROVE",
                      "Hugging Face hub/tooling and Google's open Gemma models"),
    "sentrychallenge": ("Sentry Challenge", "THE CHECKMATE CASTLE",
                        "Sentry (error monitoring, tracing, AI agent monitoring) applied to the project"),
    "presagechallenge": ("Presage", "THE PULSE CAVERN",
                         "Presage's camera-based vital-sign sensing SDK"),
}
# specificity: generic weekend challenge loses to any partner-specific tag
PRIORITY = ["hf26challenge", "sentrychallenge", "presagechallenge", "sanitychallenge", "kagglechallenge",
            "dogfoodhackathon", "bugsmash", "weekendchallenge"]

_lock = threading.Lock()
usage = collections.Counter()      # live API calls made in this run
used = collections.Counter()       # responses used (live or cached) in final output


def is_level(p):
    return any(t == "devchallenge" or t.endswith("challenge") or t.endswith("hackathon") for t in p["tags"])


def world_tag(p):
    tags = p["tags"]
    for t in PRIORITY:
        if t in tags:
            return t
    for t in tags:  # unknown challenge tag: own world
        if t.endswith("challenge") and t != "devchallenge" or t.endswith("hackathon") and t != "hackathon":
            return t
    if "hackathon" in tags:
        return "hackathon"
    return "devchallenge"


def strip_json(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S).strip()
    if not t.startswith("{"):
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            t = t[a:b + 1]
    return json.loads(t)


def call(model, messages, max_tokens=4000, temperature=0.4):
    with _lock:
        usage[model] += 1
    return gmi.chat(model, messages, max_tokens=max_tokens, temperature=temperature)


def judge_prompt(post, partner, partner_tech):
    body = post["body_markdown"]
    if len(body) > MAX_BODY:
        body = body[:MAX_BODY] + "\n\n[...truncated...]"
    sys_msg = ("You are a strict, experienced judge for DEV (dev.to) community challenges. Score honestly; "
               "reserve 9-10 for genuinely exceptional work and use the full scale. Output strict JSON only.")
    user = f"""Challenge: {partner}
Partner technology to evaluate: {partner_tech}

Rubric (each an integer 1-10, based on DEV's judging criteria):
- creativity: originality of the idea and angle
- technical_execution: correctness, depth and rigor of what was built or fixed
- writing_quality: clarity, structure, and how well the post tells its story
- partner_tech_use: how well and how meaningfully the partner's technology was used

Also give:
- comment: ONE punchy arcade-announcer line, max 90 characters, specific to THIS post (mention a concrete detail from it). No generic hype, no emojis, no em-dashes.
- power_up: a 2-4 word name for the key technique used in the post.

Return ONLY this JSON object:
{{"creativity": int, "technical_execution": int, "writing_quality": int, "partner_tech_use": int, "comment": str, "power_up": str}}

--- POST TITLE ---
{post['title']}

--- POST BODY (markdown) ---
{body}"""
    return [{"role": "system", "content": sys_msg}, {"role": "user", "content": user}]


def validate(d):
    out = {}
    for c in CRITERIA:
        v = d[c]
        v = int(round(float(v)))
        if not 1 <= v <= 10:
            raise ValueError(f"{c} out of range: {v}")
        out[c] = v
    com = str(d["comment"]).strip().replace("\u2014", ", ").replace("\u2013", "-")
    if not com:
        raise ValueError("empty comment")
    if len(com) > 90:
        com = com[:89].rsplit(" ", 1)[0].rstrip(",;:") + "."
    pu = str(d["power_up"]).strip()
    if not (1 <= len(pu.split()) <= 5):
        raise ValueError("bad power_up")
    out["comment"], out["power_up"] = com, pu
    return out


def judge(post, model, partner, partner_tech, attempts=4):
    msgs = judge_prompt(post, partner, partner_tech)
    key = hashlib.sha1((model + json.dumps(msgs)).encode()).hexdigest()[:16]
    path = os.path.join(CACHE, f"{post['id']}__{model.replace('/', '_')}__{key}.json")
    if os.path.exists(path):
        try:
            raw = json.load(open(path))["raw"]
            res = validate(strip_json(raw))
            with _lock:
                used[model] += 1
            return res
        except Exception:
            os.remove(path)
    last = None
    for i in range(attempts):
        try:
            raw = call(model, msgs, max_tokens=6000, temperature=0.3 if i == 0 else 0.6)
            res = validate(strip_json(raw))
            json.dump({"post_id": post["id"], "model": model, "raw": raw, "at": time.time()}, open(path, "w"), indent=1)
            with _lock:
                used[model] += 1
            return res
        except Exception as e:
            last = e
            time.sleep(2 * (i + 1))
    print(f"  !! {model} failed on {post['id']}: {last}", file=sys.stderr)
    return None


STOP = set("the a an and or of to in on for with my its it is was that this your you at by from as be but not one".split())


def specificity(comment, post):
    words = re.findall(r"[a-z0-9.']+", comment.lower())
    body = post["title"].lower() + " " + post["body_markdown"].lower()
    hits = sum(1 for w in words if w not in STOP and len(w) > 3 and w in body)
    return hits + 2 * len(re.findall(r"\d", comment)) - (5 if len(comment) > 90 else 0)


def captions(data_summary, attempts=4):
    prompt = f"""You write on-screen captions for a short 8-bit arcade-game style video called
"INSERT COIN: Asuran's 2026 on DEV". Each DEV challenge is a WORLD, each entry a LEVEL, scored by Google AI judges.
Non-challenge posts are SIDE QUESTS. Here is the real data:

{json.dumps(data_summary, indent=1)}

Write captions. Tone: wry, specific, developer humor, grounded in the actual data above (real numbers, titles, bugs).
No cliches, no em-dashes or en-dashes, no emojis, no hashtags. Each caption 1-2 short lines, max 110 characters.
Return ONLY strict JSON:
{{"intro": str, "worlds": {{{", ".join(f'"{w["id"]}": str' for w in data_summary["worlds"])}}}, "side_quests": str, "outro": str}}
The outro should point at 2027 (e.g. continue screen / next stage)."""
    msgs = [{"role": "user", "content": prompt}]
    ids = [w["id"] for w in data_summary["worlds"]]
    last = None
    for i in range(attempts):
        try:
            d = strip_json(call(NARRATOR, msgs, max_tokens=8000, temperature=0.8))
            fix = lambda s: re.sub(r"\s*[\u2014\u2013]\s*", ", ", str(s).strip())
            out = {"intro": fix(d["intro"]), "worlds": {k: fix(d["worlds"][k]) for k in ids},
                   "side_quests": fix(d["side_quests"]), "outro": fix(d["outro"])}
            allc = [out["intro"], out["side_quests"], out["outro"], *out["worlds"].values()]
            too_long = [c for c in allc if len(c) > 110]
            if too_long and i < attempts - 1:
                raise ValueError(f"too long: {too_long}")
            with _lock:
                used[NARRATOR] += 1
            return out
        except Exception as e:
            last = e
            print(f"  captions attempt {i + 1} failed: {e}", file=sys.stderr)
    raise RuntimeError(f"captions failed: {last}")


def main():
    os.makedirs(CACHE, exist_ok=True)
    posts = sorted(json.load(open(os.path.join(DATA, "posts.json"))), key=lambda p: p["published_at"])
    user = json.load(open(os.path.join(DATA, "user.json")))

    levels = [p for p in posts if is_level(p)]
    sides = [p for p in posts if not is_level(p)]

    groups = collections.OrderedDict()
    for p in levels:
        groups.setdefault(world_tag(p), []).append(p)
    worlds = []
    for i, (tag, ps) in enumerate(groups.items(), 1):
        partner, wname, tech = WORLD_DEFS.get(tag, (tag, f"THE {tag.upper()} ZONE", tag))
        months = sorted({p["published_at"][:7] for p in ps})
        worlds.append({"id": f"w{i}", "name": f"WORLD {i}: {wname}", "partner": partner, "months": months,
                       "_tag": tag, "_tech": tech, "_posts": ps})

    # judge everything concurrently
    jobs = {}
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for w in worlds:
            for p in w["_posts"]:
                for m in JUDGES:
                    jobs[(p["id"], m)] = ex.submit(judge, p, m, w["partner"], w["_tech"])
        results = {k: f.result() for k, f in jobs.items()}
    # last-resort serial retry for failures
    for (pid, m), r in list(results.items()):
        if r is None:
            w = next(w for w in worlds if any(p["id"] == pid for p in w["_posts"]))
            p = next(p for p in w["_posts"] if p["id"] == pid)
            print(f"  retrying {m} on {pid}", file=sys.stderr)
            results[(pid, m)] = judge(p, m, w["partner"], w["_tech"], attempts=4)

    missing = []
    out_worlds = []
    for w in worlds:
        lv = []
        for p in w["_posts"]:
            scores = {m: results[(p["id"], m)] for m in JUDGES if results[(p["id"], m)]}
            for m in JUDGES:
                if not results[(p["id"], m)]:
                    missing.append({"post_id": p["id"], "judge": m})
            avg = {c: round(sum(s[c] for s in scores.values()) / len(scores), 2) for c in CRITERIA}
            allv = [s[c] for s in scores.values() for c in CRITERIA]
            base = round(sum(allv) / len(allv) * 1000)
            score = base + p["public_reactions_count"] * 50 + p["comments_count"] * 100
            best = max(scores.values(), key=lambda s: specificity(s["comment"], p))
            pu = collections.Counter(s["power_up"] for s in scores.values()).most_common(1)[0][0]
            if all(v == 1 for v in collections.Counter(s["power_up"].lower() for s in scores.values()).values()):
                pu = best["power_up"]
            lv.append({"post_id": p["id"], "title": p["title"], "url": p["url"], "date": p["published_at"][:10],
                       "reactions": p["public_reactions_count"], "comments": p["comments_count"],
                       "scores": scores, "avg": avg, "judge_points": base, "score": score,
                       "comment": best["comment"], "power_up": pu})
        out_worlds.append({"id": w["id"], "name": w["name"], "partner": w["partner"], "months": w["months"],
                           "levels": lv, "total": sum(l["score"] for l in lv)})

    all_levels = [l for w in out_worlds for l in w["levels"]]
    boss = max(all_levels, key=lambda l: l["score"])
    tagc = collections.Counter(t for p in posts for t in p["tags"])
    stats = {
        "posts": len(posts), "levels": len(levels), "side_quests": len(sides),
        "reactions": sum(p["public_reactions_count"] for p in posts),
        "comments": sum(p["comments_count"] for p in posts),
        "reading_minutes": sum(p["reading_time_minutes"] for p in posts),
        "words": sum(len(re.findall(r"\S+", p["body_markdown"])) for p in posts),
        "top_tags": [[t, n] for t, n in tagc.most_common(10)],
        "posts_by_month": dict(sorted(collections.Counter(p["published_at"][:7] for p in posts).items())),
    }

    summary = {
        "player": user["name"], "joined_dev": user["joined_at"], "stats": stats,
        "high_score": sum(w["total"] for w in out_worlds),
        "boss_level": {"title": boss["title"], "score": boss["score"]},
        "worlds": [{"id": w["id"], "name": w["name"], "partner": w["partner"], "months": w["months"],
                    "total": w["total"],
                    "levels": [{"title": l["title"], "score": l["score"], "reactions": l["reactions"],
                                "comments": l["comments"], "judge_comment": l["comment"],
                                "power_up": l["power_up"]} for l in w["levels"]]} for w in out_worlds],
        "side_quests": [p["title"] for p in sides],
    }
    caps = captions(summary)

    out = {
        "player": {"name": user["name"], "username": user["username"], "joined": user["joined_at"]},
        "formula": FORMULA,
        "judges": JUDGES,
        "worlds": out_worlds,
        "side_quests": [{"post_id": p["id"], "title": p["title"], "date": p["published_at"][:10],
                         "reactions": p["public_reactions_count"], "comments": p["comments_count"],
                         "url": p["url"]} for p in sides],
        "high_score": summary["high_score"],
        "boss_level": {"post_id": boss["post_id"], "title": boss["title"], "score": boss["score"]},
        "stats": stats,
        "captions": caps,
        "missing_judgements": missing,
        "gemini_usage": {"model_calls": sum(used.values()), "by_model": dict(used),
                         "live_calls_this_run": dict(usage), "narrator": NARRATOR},
    }
    json.dump(out, open(os.path.join(DATA, "scores.json"), "w"), indent=2, ensure_ascii=False)
    print(f"wrote data/scores.json: {len(all_levels)} levels, high score {out['high_score']}, "
          f"boss {boss['title']!r} ({boss['score']}), missing {len(missing)}, live calls {dict(usage)}")


if __name__ == "__main__":
    main()
