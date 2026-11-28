#!/usr/bin/env python3
"""Historical climate normals for the trip window, from Open-Meteo (free, no key).

A 7-day forecast cannot cover March 2027 - the trip is still four months out.
But the ARCHIVE api can give the historical record for the same calendar dates
in previous years, which is the useful number for packing: what it actually
feels like, how much snow falls, and where the packing advice comes from.

Also pulls a live 7-day forecast so the app shows real weather for the days
immediately before departure.
"""
import json, urllib.request, os, time

APP = "/Users/jay/Projects/taipei-hokkaido-2027"
UA = {"User-Agent": "TyranitarTripApp/1.0 (family travel itinerary)"}
PLACES = {
    "otaru":  {"name": "Otaru",  "lat": 43.1907, "lon": 140.9947},
    "furano": {"name": "Furano", "lat": 43.34,   "lon": 142.38},
    "biei":   {"name": "Biei",   "lat": 43.3308, "lon": 142.4437},
    "sapporo": {"name": "Sapporo", "lat": 43.0618, "lon": 141.3545},
}
# the trip window, by city
TRIP = {
    "otaru":   [("2027-03-28", "2027-03-29")],
    "furano":  [("2027-03-29", "2027-04-02")],
    "biei":    [("2027-03-31", "2027-04-01")],
    "sapporo": [("2027-04-02", "2027-04-04")],
}


def fetch(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=35) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if attempt == 3:
                print("   ERR", str(e)[:90])
                return None
            time.sleep(2 * (attempt + 1))


def normals(city, start, end, years=(2022, 2023, 2024, 2025, 2026)):
    """Average the same calendar window across recent years."""
    p = PLACES[city]
    runs = []
    for y in years:
        s = start.replace("2027", str(y))
        e = end.replace("2027", str(y))
        url = (f"https://archive-api.open-meteo.com/v1/archive?latitude={p['lat']}&longitude={p['lon']}"
               f"&start_date={s}&end_date={e}&daily=temperature_2m_max,temperature_2m_min,"
               "precipitation_sum,snowfall_sum&timezone=Asia%2FTokyo")
        d = fetch(url)
        if not d or "error" in d or "daily" not in d:
            continue
        runs.append(d["daily"])
        time.sleep(0.5)
    if not runs:
        return None
    n = min(len(r["time"]) for r in runs)
    out = []
    for i in range(n):
        vals = {k: [r[k][i] for r in runs if r[k][i] is not None]
                for k in ("temperature_2m_max", "temperature_2m_min", "snowfall_sum", "precipitation_sum")}
        if not vals["temperature_2m_max"]:
            continue
        out.append({
            "date": start[:4] + runs[0]["time"][i][4:],   # label with the TRIP year
            "tmax": round(sum(vals["temperature_2m_max"]) / len(vals["temperature_2m_max"]), 1),
            "tmin": round(sum(vals["temperature_2m_min"]) / len(vals["temperature_2m_min"]), 1),
            "snow": round(sum(vals["snowfall_sum"]) / len(vals["snowfall_sum"]), 1),
            "precip": round(sum(vals["precipitation_sum"]) / len(vals["precipitation_sum"]), 1),
            "years": len(runs),
        })
    return out


def main():
    result = {}
    for city, windows in TRIP.items():
        p = PLACES[city]
        for start, end in windows:
            key = f"{city}|{start}"
            n = normals(city, start, end)
            if n:
                result[key] = {"name": p["name"], "days": n}
                print(f"  {p['name']:9} {start} -> {end}: "
                      + ", ".join(f"{d['date'][5:]} {d['tmin']}/{d['tmax']}°C snow{d['snow']}cm" for d in n))

    # live 7-day forecast for the trip locations (useful right before departure)
    fc = {}
    for city, p in PLACES.items():
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={p['lat']}&longitude={p['lon']}"
               "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,snowfall_sum"
               "&timezone=Asia%2FTokyo&forecast_days=7")
        d = fetch(url)
        if d and "daily" in d:
            dd = d["daily"]
            fc[city] = {"name": p["name"], "days": [
                {"date": dd["time"][i], "tmax": dd["temperature_2m_max"][i], "tmin": dd["temperature_2m_min"][i],
                 "pop": dd["precipitation_probability_max"][i], "snow": dd["snowfall_sum"][i]}
                for i in range(len(dd["time"]))]}
            time.sleep(0.4)
    result["_forecast"] = fc
    print(f"\n  live forecast: {len(fc)} locations")

    out = os.path.join(APP, "parts", "climate.json")
    json.dump(result, open(out, "w"), ensure_ascii=False, indent=1)
    print("  wrote", out, os.path.getsize(out) // 1024, "KB")
    return result


if __name__ == "__main__":
    main()
