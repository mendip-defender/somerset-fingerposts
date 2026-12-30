"""Fetch the outline of any parish that has a fingerpost in it or just over its border, but is not in data/parishes.json yet.

  python3 tools/parishes.py

Run it when build.py says a post has no parish, and after adding or moving posts. Outlines come from OpenStreetMap, and the
district comes from the Office for National Statistics by way of postcodes.io. It asks for one
parish at a time and pauses in between, because OpenStreetMap's server is shared."""
import json, math, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(HERE))
from build import BORDER, inside

FILE = HERE / "data/parishes.json"


def get(url):
    for wait in (6, 12, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fingerpost-map/1.0"}), timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError):
            time.sleep(wait)
    return None


def nearby(lat, lon):
    """The nearest postcodes. Each one says which parish it is in."""
    found = (get(f"https://api.postcodes.io/postcodes?lat={lat}&lon={lon}&radius=2000&limit=100") or {}).get("result") or []
    return list({p["codes"]["parish"]: p for p in reversed(found)}.values())[::-1]


def outline(d):
    """The outline in an OpenStreetMap answer, if it is a parish's."""
    tags, shape = d.get("extratags") or {}, d.get("geojson") or {}
    if "Polygon" not in shape.get("type", "") or tags.get("admin_level") != "10" and tags.get("designation") != "civil_parish":
        return None
    polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
    return {"name": d["name"], "code": tags.get("ref:gss"), "outline": [[[round(x, 5), round(y, 5)] for x, y in thin(ring)] for polygon in polygons for ring in polygon]}


def thin(ring, gap=0.00004):
    """Drop points that move the line by less than about 4 metres."""
    if len(ring) < 5:
        return ring
    if ring[0] == ring[-1]:
        half = len(ring) // 2
        return thin(ring[:half + 1], gap)[:-1] + thin(ring[half:], gap)
    (x1, y1), (x2, y2) = ring[0], ring[-1]
    long = math.hypot((x2 - x1) * .63, y2 - y1) or 1e-9
    off = [abs((x2 - x1) * .63 * (y1 - y) - (x1 - x) * .63 * (y2 - y1)) / long for x, y in ring]
    far = max(range(len(ring)), key=off.__getitem__)
    return [ring[0], ring[-1]] if off[far] < gap else thin(ring[:far + 1], gap)[:-1] + thin(ring[far:], gap)


def find(lat, lon):
    ask = "&format=jsonv2&extratags=1&polygon_geojson=1"
    near = nearby(lat, lon)
    answers = [get(f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&zoom=14{ask}")]
    time.sleep(3)
    for n in range(-1, len(near[:3])):
        for d in answers:
            p = outline(d or {})
            if p and inside(lat, lon, p):
                # The 2011 census area names keep the old district, such as "Mendip 006A".
                area = next((q for q in near if q["codes"]["parish"] == p["code"]), near[0] if near else None)
                p["district"] = area and area["lsoa11"].rsplit(" ", 1)[0]
                return p
        if n + 1 < len(near[:3]):
            q = near[n + 1]
            answers = get("https://nominatim.openstreetmap.org/search?limit=10&countrycodes=gb&q=" + urllib.parse.quote(f"{q['parish']}, {q['admin_district']}") + ask) or []
            time.sleep(3)
    return None


def main():
    posts = json.loads((HERE / "data/fingerposts.json").read_text(encoding="utf-8"))
    parishes = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []
    for r in posts:
        if r["location"]["lat"] is None:
            continue
        for n, (lat, lon) in enumerate(around(r["location"]["lat"], r["location"]["lon"])):
            if any(inside(lat, lon, p) for p in parishes):
                continue
            p = find(lat, lon)
            print(r["id"], r["name"], "-", "next to" if n else "in", f"{p['name']}, {p['district']}" if p else "no parish found", flush=True)
            if p:
                parishes.append(p)
                save(parishes)


def around(lat, lon, points=16):
    """The pin, then a ring of points BORDER metres from it, to find the parishes just over a border."""
    yield lat, lon
    for n in range(points):
        turn = 2 * math.pi * n / points
        yield lat + BORDER * math.sin(turn) / 111320, lon + BORDER * math.cos(turn) / (111320 * math.cos(math.radians(lat)))


def save(parishes):
    rows = sorted(parishes, key=lambda p: (p["name"], p["code"] or ""))
    FILE.write_text("[\n" + ",\n".join(json.dumps({k: v for k, v in p.items() if k != "box"}, ensure_ascii=False, separators=(",", ":")) for p in rows) + "\n]\n", encoding="utf-8")


if __name__ == "__main__":
    main()
