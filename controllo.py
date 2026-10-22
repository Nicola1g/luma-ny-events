from collections import Counter
from math import radians, sin, cos, asin, sqrt
from luma import fetch_events, SLUGS, LAT, LON


def miles(lat1, lon1, lat2, lon2):
    a = (sin(radians(lat2 - lat1) / 2) ** 2
         + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2)
    return 3958.8 * 2 * asin(sqrt(a))


found = {}
for slug in SLUGS:
    for e in fetch_events(slug):
        found[e["api_id"]] = e["event"]

print("Eventi unici:", len(found))

print("\nTipo di luogo:", dict(Counter(ev.get("location_type") for ev in found.values())))

cities = Counter((ev.get("geo_address_info") or {}).get("city_state") or "(nessuna)"
                 for ev in found.values())
print("\nCittà (prime 15):")
for c, n in cities.most_common(15):
    print(f"  {n:4} {c}")

dist, buckets = [], Counter()
for ev in found.values():
    co = ev.get("coordinate")
    if not co:
        buckets["senza coordinate"] += 1
        continue
    d = miles(LAT, LON, co["latitude"], co["longitude"])
    dist.append((d, ev))
    buckets["0-10 mi" if d <= 10 else "10-25 mi" if d <= 25
            else "25-50 mi" if d <= 50 else "oltre 50 mi"] += 1
print("\nDistanza da Manhattan:", dict(buckets))

print("\nI 15 più lontani:")
for d, ev in sorted(dist, key=lambda x: -x[0])[:15]:
    city = (ev.get("geo_address_info") or {}).get("city_state")
    print(f"  {d:6.1f} mi | {city} | {ev['name']}")