"""Estimate where a fingerpost stands from the places and miles on its arms.

  python3 tools/locate.py "Hemington=2" "Buckland Dinham=3" "Vobster=1.5"

Places come from data/places.json. Road miles are longer than straight-line
miles, so the search expects about 1.2 road miles per straight mile.
Three or more places give a usable answer. No extra packages needed."""
import json, math, pathlib, sys

ROAD, SPREAD = 1.2, 0.2
places = json.loads((pathlib.Path(__file__).parent.parent / "data/places.json").read_text())

def miles(a, b, c, d):
    return math.hypot((a - c) * 69.1, (b - d) * 69.1 * math.cos(math.radians(a)))

def locate(arms):
    missing = [p for p in arms if p not in places]
    if missing:
        sys.exit("Not in data/places.json yet: " + ", ".join(missing))
    pts = [(places[p]["lat"], places[p]["lon"], m) for p, m in arms.items()]
    lat0, lon0, reach = min(pts, key=lambda p: p[2])
    k = reach / 69 + 0.01
    tried = []
    for i in range(-150, 151):
        for j in range(-150, 151):
            lat, lon = lat0 + k * i / 150, lon0 + 1.6 * k * j / 150
            cost = 0
            for a, b, m in pts:
                s = max(miles(lat, lon, a, b), 0.05)
                cost += (math.log(m / s / ROAD) / SPREAD) ** 2
            tried.append((cost, lat, lon))
    best = min(tried)
    near = [t for t in tried if t[0] < best[0] + 2.3]
    radius = max(miles(best[1], best[2], t[1], t[2]) for t in near) * 1609
    return best, radius

if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    arms = {a.rsplit("=", 1)[0]: float(a.rsplit("=", 1)[1]) for a in sys.argv[1:]}
    (cost, lat, lon), radius = locate(arms)
    print(f"{lat:.5f}, {lon:.5f}  within about {radius:.0f} m  (misfit {cost:.1f}, lower is better)")
