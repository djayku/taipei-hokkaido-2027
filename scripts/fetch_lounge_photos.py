#!/usr/bin/env python3
"""Fetch photos ONLY for the new lounge queries, reusing build_photos helpers.

The full rebuild throttles on Commons and takes many minutes. The lounge
queries are new, so this targeted pass widens only those pools, verifies
sequentially (429 = retry, not broken) and vendors into img/.
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_photos as bp

APP = bp.APP
CACHE = bp.CACHE
OUT = bp.OUT

NEW_QUERIES = [
    "Hong Kong International Airport Terminal 1",
    "airport lounge interior",
    "onsen indoor bath",
]

cache = {}
if os.path.exists(CACHE):
    try:
        cache = json.load(open(CACHE))
    except Exception:
        cache = {}

photos = json.load(open(OUT)) if os.path.exists(OUT) else {}

print("1. widening candidate pools for the new lounge queries")
for q in NEW_QUERIES:
    have = cache.get(q, [])
    seen = {c["thumb"] for c in have}
    more = bp.search(q)
    cache[q] = have + [c for c in more if c["thumb"] not in seen]
    print(f"   {q!r}: {len(cache[q])} candidates")
    time.sleep(1.4)

json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)

print("2. verifying (sequential)")
for q in NEW_QUERIES:
    if q in photos and photos[q].get("thumb"):
        print(f"   {q!r}: already have it")
        continue
    for c in cache.get(q, []):
        if bp.verify(c["thumb"]):
            name = f"{bp.slug(q)}.jpg"
            dest = os.path.join(APP, "img", name)
            if not (os.path.exists(dest) and os.path.getsize(dest) > 3000):
                if not bp.download(c["thumb"], dest):
                    print(f"   {q!r}: download failed")
                    break
            photos[q] = {"thumb": f"img/{name}", "page": c.get("page", ""),
                         "artist": c.get("artist", ""), "license": c.get("license", "")}
            print(f"   {q!r}: OK -> {name}")
            break
        time.sleep(0.35)
    else:
        print(f"   {q!r}: NO VERIFIED CANDIDATE")

json.dump(photos, open(OUT, "w"), ensure_ascii=False, indent=1)
print(f"3. photos.json now has {len(photos)} queries")
