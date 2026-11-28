#!/usr/bin/env python3
"""Swap the auto-picked lounge photos for better-matched candidates.

The generic "airport lounge interior" search matched a concourse floor, not a
lounge. Pick specific candidates by title instead:
  - HKG Terminal 1 Level 7  -> the exact floor the Centurion Lounge sits on
  - EVA Air Lounge (BKK)    -> an actual EVA Air lounge (Royal Lounge card)
  - Zhuliany airport lounge -> a generic premium lounge (Plaza Premium card)
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_photos as bp

APP = bp.APP
photos = json.load(open(bp.OUT))
cache = json.load(open(bp.CACHE))

# query -> the title fragment of the candidate we want
WANT = {
    "Hong Kong International Airport Terminal 1": "Terminal 1 Level 7 shops",
    "airport lounge interior": "EVA Air Lounge, Suvarnabhumi",
}

EXTRA = {  # extra candidates vendored under their own query keys
    "airport lounge premium seating": "Zhuliany airport lounge",
}

for q, frag in {**WANT, **EXTRA}.items():
    cands = cache.get(q, [])
    if not cands and q in EXTRA:
        # widen the pool for the extra query using the same terms that worked
        cands = bp.search("Zhuliany airport lounge")
        cache[q] = cands
    hit = next((c for c in cands if frag.lower() in c["title"].lower()), None)
    if not hit:
        print(f"  {q!r}: no candidate matching {frag!r}")
        continue
    name = f"{bp.slug(q)}.jpg"
    dest = os.path.join(APP, "img", name)
    if not bp.download(hit["thumb"], dest):
        print(f"  {q!r}: download failed")
        continue
    photos[q] = {"thumb": f"img/{name}", "page": hit.get("page", ""),
                 "artist": hit.get("artist", ""), "license": hit.get("license", "")}
    print(f"  {q!r}: {hit['title'][:70]}")

json.dump(cache, open(bp.CACHE, "w"), ensure_ascii=False, indent=1)
json.dump(photos, open(bp.OUT, "w"), ensure_ascii=False, indent=1)
print("photos.json queries:", len(photos))
