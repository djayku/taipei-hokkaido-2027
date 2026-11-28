#!/usr/bin/env python3
"""Rebuild the photo pipeline: Wikimedia Commons -> verified -> vendored locally.

The app serves photos from img/ rather than hotlinking Wikimedia, because an
<img> pointing at upload.wikimedia.org can fail (browser sandbox, proxy, a
phone on a bad network in Hokkaido) and a family app that shows grey boxes in
the snow is worse than one with smaller images.

Two Commons behaviours drive the shape of this script:
  1. It throttles hard - a burst of ~18 queries then everything comes back
     empty, which looks like "no results" but is really rate limiting.
     So: pace every search, and cache candidates to disk.
  2. upload.wikimedia.org returns HTTP 429 under parallel GETs. So: verify
     SEQUENTIALLY, and treat 429 as "retry later", never as "broken".

Usage:
  python3 scripts/build_photos.py            # full rebuild
  python3 scripts/build_photos.py --verify   # re-verify what is on disk
"""
import json, os, re, subprocess, sys, time, urllib.request, urllib.parse, urllib.error

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(APP, "img")
CACHE = os.path.join(APP, "parts", "photos_candidates.json")
OUT = os.path.join(APP, "parts", "photos.json")
UA = {"User-Agent": "TyranitarTripApp/1.0 (family travel itinerary; operator via Hermes)"}
API = "https://commons.wikimedia.org/w/api.php"
WIDTH = 1400


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def search(query, limit=12):
    """Commons search -> candidate photos, landscape first."""
    url = (f"{API}?action=query&format=json&generator=search"
           f"&gsrsearch={urllib.parse.quote(query)}&gsrnamespace=6&gsrlimit={limit}"
           "&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1600")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode())
            break
        except Exception:
            time.sleep(3 * (attempt + 1))
    else:
        return []
    out = []
    for p in (d.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        thumb = ii.get("thumburl")
        w, h = ii.get("width", 0), ii.get("height", 0)
        if not thumb or not w or w < 900:
            continue
        em = ii.get("extmetadata", {}) or {}
        out.append({
            "title": p.get("title", ""), "thumb": thumb,
            "page": ii.get("descriptionurl", ""),
            "artist": strip_html((em.get("Artist", {}) or {}).get("value", ""))[:90],
            "license": (em.get("LicenseShortName", {}) or {}).get("value", ""),
            "w": w, "h": h, "ratio": round(w / h, 3) if h else 1.5,
        })
    out.sort(key=lambda c: (0 if 1.2 <= c["ratio"] <= 2.2 else 1, -c["w"]))
    return out


def verify(url):
    """True only if it returns a real image. 429 = retry, not broken."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                ct = r.headers.get("Content-Type", "")
                body = r.read(3000)
            return ct.startswith("image/") and len(body) >= 700
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(4 * (attempt + 1))
                continue
            return False
        except Exception:
            return False
    return False


def slug(q):
    return "".join(c if c.isalnum() else "-" for c in q.lower())[:60].strip("-")


def download(url, dest):
    """Fetch + resize with sips. Returns True on success."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read()
            if len(data) < 3000:
                raise ValueError("too small")
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "62",
                            "-Z", str(WIDTH), tmp, "--out", dest],
                           capture_output=True, timeout=90)
            if os.path.exists(tmp):
                os.remove(tmp)
            return os.path.exists(dest) and os.path.getsize(dest) > 3000
        except Exception:
            time.sleep(3 * (attempt + 1))
    return False


def photo_queries():
    doc = json.load(open(os.path.join(APP, "venues.json")))
    qs = []
    for d in doc["days"]:
        for it in d["items"]:
            for q in it.get("photos", []):
                if q not in qs:
                    qs.append(q)
    return qs


def used_files(photos):
    """Which vendored files the app actually requests (first query that resolves)."""
    doc = json.load(open(os.path.join(APP, "venues.json")))
    used = set()
    for d in doc["days"]:
        for it in d["items"]:
            for q in it.get("photos", []):
                if q in photos:
                    used.add(photos[q]["thumb"])
                    break
    return used


def main():
    os.makedirs(IMG, exist_ok=True)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    queries = photo_queries()
    print(f"photo queries in venues.json: {len(queries)}")

    if "--verify" in sys.argv:
        photos = json.load(open(OUT))
        bad = [q for q, v in photos.items()
               if not os.path.exists(os.path.join(APP, v["thumb"]))]
        print(f"vendored: {len(photos)} | missing on disk: {len(bad)}")
        for q in bad:
            print("  MISSING:", q)
        return 0 if not bad else 1

    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE))
        except Exception:
            cache = {}

    print("\n1. widening candidate pools (paced)")
    for i, q in enumerate(queries):
        if len(cache.get(q, [])) < 6:
            have = cache.get(q, [])
            seen = {c["thumb"] for c in have}
            more = search(q)
            cache[q] = have + [c for c in more if c["thumb"] not in seen]
            time.sleep(1.4)          # stay under the Commons throttle
        if (i + 1) % 25 == 0:
            print(f"   {i+1}/{len(queries)}", flush=True)
    json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)

    print("\n2. verifying candidates (sequential - 429 is a retry, not a failure)")
    verified = {}
    for i, q in enumerate(queries):
        for c in cache.get(q, []):
            if verify(c["thumb"]):
                verified[q] = c
                break
            time.sleep(0.35)
        if (i + 1) % 25 == 0:
            print(f"   {i+1}/{len(queries)}  verified={len(verified)}", flush=True)
    print(f"   verified {len(verified)}/{len(queries)}")

    print("\n3. vendoring into img/")
    local = {}
    for i, (q, c) in enumerate(verified.items()):
        name = f"{slug(q)}.jpg"
        dest = os.path.join(IMG, name)
        if not (os.path.exists(dest) and os.path.getsize(dest) > 3000):
            if not download(c["thumb"], dest):
                print("   FAILED:", q)
                continue
        local[q] = {"thumb": f"img/{name}", "page": c.get("page", ""),
                    "artist": c.get("artist", ""), "license": c.get("license", "")}
        if (i + 1) % 20 == 0:
            print(f"   {i+1}/{len(verified)}", flush=True)

    print("\n4. pruning to the files the app actually uses")
    keep = used_files(local)
    removed = 0
    for f in os.listdir(IMG):
        if f"img/{f}" not in keep:
            os.remove(os.path.join(IMG, f))
            removed += 1
    json.dump(local, open(OUT, "w"), ensure_ascii=False, indent=1)

    total = sum(os.path.getsize(os.path.join(IMG, f)) for f in os.listdir(IMG))
    print(f"\ndone: {len(local)} queries | img/ has {len(os.listdir(IMG))} files "
          f"({removed} pruned) | {total/1e6:.1f} MB")

    doc = json.load(open(os.path.join(APP, "venues.json")))
    naked = [it["name"] for d in doc["days"] for it in d["items"]
             if not any(q in local for q in it.get("photos", []))]
    print(f"stops with no photo: {len(naked)}")
    for n in naked:
        print("   ", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
