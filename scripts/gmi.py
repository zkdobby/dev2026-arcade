"""Tiny client for GMI Cloud: OpenAI-compatible chat + the media request queue.

Reads the key from the GMI_API_KEY env var (never hard-code it).
"""
import json, os, time, urllib.request

CHAT_URL = "https://api.gmi-serving.com/v1/chat/completions"
QUEUE_URL = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"


def _key():
    k = os.environ.get("GMI_API_KEY")
    if not k:
        raise SystemExit("Set GMI_API_KEY")
    return k


def _req(url, body=None, method=None, timeout=300):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                               headers={"Authorization": f"Bearer {_key()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def chat(model, messages, max_tokens=4000, temperature=0.7, retries=4, **extra):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, **extra}
    for i in range(retries):
        try:
            d = _req(CHAT_URL, body)
            c = d["choices"][0]["message"].get("content")
            if c:
                return c
        except Exception as e:  # network / 5xx / rate limit
            last = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"chat failed for {model}")


def submit(model, payload):
    return _req(QUEUE_URL, {"model": model, "payload": payload})


def poll(request_id, every=10, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = _req(f"{QUEUE_URL}/{request_id}")
        if d.get("status") in ("success", "failed", "cancelled"):
            return d
        time.sleep(every)
    raise TimeoutError(request_id)


def download(url, path):
    urllib.request.urlretrieve(url, path)
    return path
