#!/usr/bin/env python3
"""Generate the app's paid media assets with MiniMax (image-01 + Hailuo 2.3).

Tencent TokenHub is the requested path but the account's key is a **TokenPlan
key**: it reads /v1/models (122 models, 39 of them media) and then 401s with
code 401002 on every /v1/wand/* invocation. A standard TokenHub API key is
needed for Tencent - that is Jay's console click. Until then MiniMax is the
working paid route and it is used here.

Costs: image-01 $0.0035/image, Hailuo 2.3 ~$0.047/s.
"""
import json, os, subprocess, sys, time, urllib.request, urllib.parse

APP = "/Users/jay/Projects/taipei-hokkaido-2027"
KEY = None
for line in open(os.path.expanduser("~/.hermes/.env"), errors="replace"):
    if line.startswith("MINIMAX_API_KEY"):
        KEY = line.split("=", 1)[1].strip().strip('"').strip("'")
        break
if not KEY:
    sys.exit("no MINIMAX_API_KEY")


def api(path, body=None, timeout=120):
    req = urllib.request.Request(
        "https://api.minimax.io" + path,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
        data=(json.dumps(body).encode() if body else None))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def image(prompt, out, w=1024, h=1024, aspect=None):
    payload = {"model": "image-01", "prompt": prompt, "n": 1,
               "response_format": "url", "prompt_optimizer": True,
               "width": w, "height": h}
    if aspect:
        payload["aspect_ratio"] = aspect
    d = api("/v1/image_generation", payload)
    if d.get("base_resp", {}).get("status_code", 0) != 0:
        return False, json.dumps(d.get("base_resp", {}))[:200]
    url = d.get("data", {}).get("image_urls", [None])[0]
    if not url:
        return False, "no url"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "wb").write(data)
    return True, f"{len(data)//1024}KB"


def video(prompt, out, duration=6, resolution="768P", aspect="9:16"):
    d = api("/v1/video_generation", {"model": "MiniMax-Hailuo-2.3", "prompt": prompt,
                                     "duration": duration, "resolution": resolution,
                                     "aspect_ratio": aspect})
    if d.get("base_resp", {}).get("status_code", 0) != 0:
        return False, json.dumps(d.get("base_resp", {}))[:200]
    task = d.get("task_id")
    if not task:
        return False, "no task_id"
    for _ in range(60):
        time.sleep(5)
        p = api("/v1/query/video_generation?task_id=" + task)
        st = p.get("status")
        if st == "Success":
            fid = p.get("file_id")
            r = api("/v1/files/retrieve?file_id=" + fid)
            dl = r.get("file", {}).get("download_url")
            if not dl:
                return False, "no download url"
            req = urllib.request.Request(dl, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=180) as rr:
                data = rr.read()
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, "wb").write(data)
            return True, f"{len(data)//1024}KB"
        if st in ("Fail", "Failed"):
            return False, json.dumps(p)[:200]
    return False, "timeout"


JOBS = [
    # (kind, name, prompt, out, w, h)
    ("img", "icon",
     "Flat vector app icon for a premium travel app. Deep ink navy background #0d1b2e. "
     "One crisp white snow-capped mountain peak, centered, geometric low-poly, "
     "a single thin vermillion orange arc rising behind the peak like a sunrise. "
     "Strictly flat colour, no gradient, no drop shadow, no long shadow, no 3D, no texture, "
     "no text, no letters, no border, perfectly centered, generous margin, "
     "Apple iOS app icon aesthetic, 1024x1024",
     f"{APP}/icons/generated-icon.png", 1024, 1024),
    ("img", "og",
     "Editorial cinematic travel photograph, no text, no people, no letters. "
     "Vast snow-covered Hokkaido mountain range at blue hour, deep snow, "
     "a single warm vermillion orange light streak on the horizon, "
     "moody atmospheric wide shot, dark navy sky, film grain, "
     "magazine cover photography, horizontal composition, 16:9",
     f"{APP}/media/og-bg.png", 1440, 810),
    ("img", "splash",
     "Minimal flat vector illustration, no text, no letters, no people. "
     "Deep ink navy background #0d1b2e. A single thin vermillion orange arc "
     "surrounding a simple white snow peak, geometric, centered, "
     "flat colour only, no gradient, no shadow, no texture, generous negative space, "
     "portrait composition, 9:16",
     f"{APP}/media/splash.png", 810, 1440),
]

if __name__ == "__main__":
    results = {}
    for kind, name, prompt, out, w, h in JOBS:
        ok, info = image(prompt, out, w, h)
        print(f"  {name:8} {'OK ' if ok else 'FAIL'}  {info}", flush=True)
        results[name] = (ok, out)

    # the WhatsApp teaser: 6s vertical cinematic montage
    vp = ("Cinematic vertical travel montage, no people, no text, no letters. "
          "Rain-slick neon night market lanterns in Taipei at night, "
          "cut to vast snow-covered Hokkaido mountains at dawn, "
          "cut to steam rising from an outdoor hot spring in deep snow, "
          "cut to a frozen blue pond reflecting black mountains at night. "
          "Rich colour, shallow depth of field, film grain, editorial travel film.")
    ok, info = video(vp, f"{APP}/media/teaser.mp4")
    print(f"  {'teaser':8} {'OK ' if ok else 'FAIL'}  {info}", flush=True)
