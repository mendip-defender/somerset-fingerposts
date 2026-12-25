"""Build the Somerset fingerposts website into _site/. Needs Python 3.10 or later and nothing else.

  python3 build.py            check the records and build the site
  python3 build.py --check    check the records only"""
import csv, html, io, json, pathlib, shutil, sys, urllib.parse

HERE = pathlib.Path(__file__).parent
OUT = HERE / "_site"
REPO = "https://github.com/mendip-defender/somerset-fingerposts"
GROUP = "https://www.facebook.com/groups/330652920836692/"
GRADES = {"good": "Paint and lettering are sound and every arm is there.",
          "fair": "Paint is worn or dirty, or some lettering is hard to read.",
          "poor": "Heavy rust, flaking paint, or lettering being lost.",
          "damaged": "An arm, the cap or the post itself is broken or missing.",
          "unknown": "Only known from an old photo, so today's condition is not recorded."}
SURE = {"exact": "A mapped junction or a grid reference confirms the spot.",
        "high": "The arms agree, and something else such as a street sign or road number backs up the junction.",
        "medium": "Worked out from the arms and matched to a likely junction.",
        "low": "Worked out from the arms alone, or from a single place name.",
        "unknown": "Nothing in the photo says where it is."}
KINDS = {"council", "private", "other"}
esc = lambda s: html.escape(str(s))


def load():
    read = lambda n: json.loads((HERE / "data" / n).read_text(encoding="utf-8"))
    with open(HERE / "data/photos.csv", newline="", encoding="utf-8-sig") as f:
        photos = list(csv.DictReader(f))
    # Deleting a photo file is enough to take it off the site, so skip rows whose file has gone.
    return read("fingerposts.json"), read("places.json"), [p for p in photos if (HERE / "photos" / p["photo"]).exists()]


def check(posts, places, photos):
    """Return a list of problems. An empty list means the records are fit to publish."""
    bad, ids = [], set()
    for r in posts:
        i, l = r["id"], r["location"]
        if i in ids:
            bad.append(f"{i}: used twice")
        ids.add(i)
        if r["condition"]["grade"] not in GRADES:
            bad.append(f"{i}: unknown condition {r['condition']['grade']}")
        if l["confidence"] not in SURE:
            bad.append(f"{i}: unknown confidence {l['confidence']}")
        if r["kind"] not in KINDS:
            bad.append(f"{i}: unknown kind {r['kind']}")
        if (l["lat"] is None) != (l["confidence"] == "unknown"):
            bad.append(f"{i}: a post has a position or an unknown location, not both")
        if l["lat"] is not None and not (50.7 < l["lat"] < 51.6 and -3.9 < l["lon"] < -2.1):
            bad.append(f"{i}: position is outside Somerset")
        for d in (d for a in r["arms"] for d in a["destinations"]):
            if d["place"] and d["place"] not in places:
                bad.append(f"{i}: {d['place']} is not in places.json")
    for p in photos:
        if p["post"] not in ids:
            bad.append(f"{p['photo']}: no such post {p['post']}")
    for f in (HERE / "photos").iterdir():
        if f.name not in {p["photo"] for p in photos}:
            bad.append(f"photos/{f.name}: add a row for it to data/photos.csv")
    return bad


def miles(m):
    if m is None:
        return ""
    whole, part = int(m), round(m % 1, 2)
    return (str(whole) if whole else "") + {0: "", .25: "¼", .33: "⅓", .5: "½", .75: "¾"}[part]


def arm(a):
    cells = ""
    for d in a["destinations"]:
        q = "" if d["legible"] else ' class="q"'
        far = miles(d["miles"]) or ("" if d["legible"] else "?")
        cells += f"<i{q}>{esc(d['text'])}</i><i{q}>{far}</i>"
    return f'<div class="arm"><span>{cells}</span></div>'


def cap(r):
    if "cap is missing" in r["condition"]["notes"].lower():
        return ""
    t = '<text x="29" y="24" font-size="11">S</text><text x="29" y="37" font-size="11">C C</text>' if r["kind"] == "council" else ""
    return ('<svg class="cap" viewBox="0 0 58 44" aria-hidden="true"><path d="M29 2 55 41H3z" fill="#fff" stroke="#15181a" stroke-width="2.5"/>'
            f'<g fill="#15181a" text-anchor="middle" font-family="Hammersmith One,sans-serif">{t}</g></svg>')


def arms_text(r):
    return " | ".join(", ".join(f"{d['text']} {miles(d['miles'])}".strip() for d in a["destinations"]) for a in r["arms"])


def page(title, body, desc, root="", data=None):
    js = ""
    if data:
        js = (f'<script src="{root}leaflet/leaflet.js"></script><script>window.FINGERPOSTS={json.dumps(data, ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>'
              f'<script src="{root}map.js"></script>')
    name = f'<a href="{root}index.html">Somerset fingerposts</a>'
    site = f'<h1 class="site">{name}</h1>' if title == "Somerset fingerposts" else f'<p class="site">{name}</p>'
    return f"""<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{root}leaflet/leaflet.css"><link rel="stylesheet" href="{root}style.css"></head><body>
<header><div class="wrap">{site}<nav aria-label="Main"><a href="{root}index.html">Map and list</a><a href="{root}about.html">About</a></nav></div></header>
{body}
<footer><div class="wrap"><p>Recorded from photos shared in a <a href="{GROUP}">Facebook group</a>, with the group owner's agreement.</p>
<p>Map and most place positions © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</p></div></footer>
{js}</body></html>"""


def link(r):
    return f"posts/{r['id'].lower()}.html"


def pin(r, url=None):
    l = r["location"]
    return {"id": r["id"].lower(), "name": r["name"], "lat": l["lat"], "lon": l["lon"], "radius": l["radius_m"], "grade": r["condition"]["grade"], "url": url}


def where(l):
    if l["lat"] is None:
        return "Location not known"
    size = f"{l['radius_m'] / 1000:g} km" if l["radius_m"] >= 1000 else f"{l['radius_m']} m"
    return f"{l['confidence'].capitalize()} confidence, within about {size}"


def index(posts, places, photos):
    rows = ""
    for r in posts:
        g, l = r["condition"]["grade"], r["location"]
        words = [r["id"], r["name"], r["area"], r["condition"]["notes"]] + [w for a in r["arms"] for d in a["destinations"] for w in (d["text"], d["place"] or "")]
        pic = next((f'<img src="photos/{esc(p["photo"])}" alt="" loading="lazy">' for p in photos if p["post"] == r["id"]), "")
        tag = {"historic": "Old photo. ", "current": ""}[r["era"]] + ("Private sign. " if r["kind"] == "private" else "")
        rows += (f'<li id="{r["id"].lower()}" data-grade="{g}" data-sure="{l["confidence"]}" data-text="{esc(" ".join(words).lower())}">'
                 f'<div class="pic">{pic}</div><div><h2><a href="{link(r)}">{esc(r["name"])}</a></h2><p><span class="g {g}">{g.capitalize()}</span></p><p>{tag}{where(l)}</p></div>'
                 f'<div class="arms">{"".join(map(arm, r["arms"]))}</div></li>\n')
    count = lambda key, k: sum(key(r) == k for r in posts)
    opts = lambda names, key: "".join(f'<option value="{k}">{k.capitalize()} ({count(key, k)})</option>' for k in names)
    body = f"""<div id="map" role="region" aria-label="Map of fingerposts"></div>
<main class="wrap"><p class="lead">{len(posts)} of Somerset's old cast iron road signs: where they stand, what their arms say and what state they are in. Each shaded circle shows the area a post should be in.</p>
<form id="f" hidden><label class="w">Search for a place<input id="q" type="search" autocomplete="off"></label>
<label>Condition<select id="c"><option value="">Any condition</option>{opts(GRADES, lambda r: r["condition"]["grade"])}</select></label>
<label>Location confidence<select id="l"><option value="">Any confidence</option>{opts(SURE, lambda r: r["location"]["confidence"])}</select></label></form>
<p class="count" id="n" role="status">{len(posts)} posts.</p><ul class="posts">{rows}</ul></main>"""
    used = {d["place"] for r in posts for a in r["arms"] for d in a["destinations"] if d["place"]}
    data = {"posts": [pin(r, link(r)) for r in posts if r["location"]["lat"] is not None],
            "names": [{"name": n, "lat": places[n]["lat"], "lon": places[n]["lon"]} for n in sorted(used)]}
    return page("Somerset fingerposts", body, f"A map and record of {len(posts)} Somerset fingerposts: where they stand, what they say and their condition.", data=data)


def credit(p):
    who = f"Photo by {esc(p['photographer'])}, shared in" if p["photographer"].strip() else "Photo shared in"
    return f'{who} the <a href="{GROUP}">Facebook group</a>{", " + esc(p["date"]) if p["date"] else ""}'


def post(r, places, photos):
    l, c = r["location"], r["condition"]
    mine = [p for p in photos if p["post"] == r["id"]]
    figs = "".join(f'<figure><img src="../photos/{esc(p["photo"])}" alt="Fingerpost: {esc(r["name"])}" loading="lazy"><figcaption>{credit(p)}</figcaption></figure>' for p in mine)
    grey = any(not d["legible"] for a in r["arms"] for d in a["destinations"])
    drawing = (f'<div class="draw">{cap(r)}{"".join(map(arm, r["arms"]))}</div><p class="note">Drawn from the record, so the arms do not show true directions.'
               + (" Grey lettering was hard to read in the photo." if grey else "") + "</p>")
    issue = f"{REPO}/issues/new?" + urllib.parse.urlencode({"title": f"{r['id']}: {r['name']}"})
    maps = ""
    if l["lat"] is not None:
        at = f"{l['lat']},{l['lon']}"
        maps = (f'<div id="map" role="region" aria-label="Map showing {esc(r["name"])}"></div><div class="links">'
                f'<a href="https://www.openstreetmap.org/?mlat={l["lat"]}&amp;mlon={l["lon"]}#map=15/{l["lat"]}/{l["lon"]}">OpenStreetMap</a>'
                f'<a href="https://www.google.com/maps/search/?api=1&amp;query={at}">Google Maps</a></div>')
    ref = f'<p><a href="{esc(r["reference"])}">Historic environment record</a></p>' if r.get("reference") else ""
    kind = "<p>This is a private sign, not one put up by the council.</p>" if r["kind"] == "private" else ""
    body = f"""<main class="wrap small"><div class="post"><div>{figs or drawing}</div><div>
<h1>{esc(r["name"])}</h1><p class="note">Record {r["id"]}, added {r["added"]}</p>{kind}
<h2>Condition</h2><p><span class="g {c["grade"]}">{c["grade"].capitalize()}</span></p><p>{esc(c["notes"])}</p>
<h2>Location</h2><p><b>{where(l)}.</b> {esc(l["method"])}</p>{ref}{maps}
<h2>Know this post?</h2><p>A correction to the wording, place, condition or photo credit helps. <a href="{esc(issue)}">Send a correction on GitHub</a> or comment in the <a href="{GROUP}">Facebook group</a>.</p>
</div></div></main>"""
    data = None
    if l["lat"] is not None:
        used = dict.fromkeys(d["place"] for a in r["arms"] for d in a["destinations"] if d["place"])
        data = {"posts": [pin(r)], "places": [{"name": n, "lat": places[n]["lat"], "lon": places[n]["lon"]} for n in used]}
    return page(f"{r['name']}, Somerset fingerposts", body, f"Fingerpost record {r['id']}: {arms_text(r)}. Condition: {c['grade']}.", "../", data)


def about(posts):
    li = lambda d: "<ul>" + "".join(f"<li><b>{k.capitalize()}:</b> {v}</li>" for k, v in d.items()) + "</ul>"
    body = f"""<main class="wrap"><div class="text"><h1>About these records</h1>
<p>People share photos of Somerset's fingerposts in a <a href="{GROUP}">Facebook group</a>. This site keeps a lasting record of each one.</p>
<h2>How the locations are worked out</h2><p>Most photos do not say where they were taken, but the arms do. The places and miles on them narrow a post down to a small area, and road numbers, street signs and name plates often settle the junction. Few posts have been checked on the ground, so treat each pin as an estimate.</p>
<p>The post at <a href="posts/som-0088.html">Sminhays Corner</a> carries its own grid reference, which gave us a test. Its arms alone put it 3.7 km away, inside the 4 km circle we would have drawn for it. A large circle means just that: the post could be anywhere in it.</p>{li(SURE)}
<h2>How condition is judged</h2><p>Each grade comes from the photos alone, so it describes the post on the day the photo was taken.</p>{li(GRADES)}
<h2 id="photos">Photos and credits</h2><p>Photos belong to the people who took them and were shared in the group. The photographer is named where we know who it was, and the group is credited otherwise. Number plates are blurred.</p>
<p>If a photo is yours, you can ask for your name to be added or for the photo to be taken down. Comment in the <a href="{GROUP}">group</a> or <a href="{REPO}/issues/new?title=Photo">tell us on GitHub</a>, and give the record number.</p>
<h2>Use the data</h2><p>Download the records as a <a href="fingerposts.csv">spreadsheet (CSV)</a> or as <a href="fingerposts.json">JSON</a>.</p></div></main>"""
    return page("About, Somerset fingerposts", body, "How these fingerpost records are made, and how photos are credited.")


def table(posts):
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow("id name area lat lon accuracy_m confidence condition condition_notes arms kind era added".split())
    for r in posts:
        l, c = r["location"], r["condition"]
        w.writerow([r["id"], r["name"], r["area"], l["lat"], l["lon"], l["radius_m"], l["confidence"], c["grade"], c["notes"], arms_text(r), r["kind"], r["era"], r["added"]])
    return f.getvalue()


def main():
    posts, places, photos = load()
    bad = check(posts, places, photos)
    if bad:
        sys.exit("Not built. Fix these first:\n  " + "\n  ".join(bad))
    if "--check" in sys.argv:
        return print(f"{len(posts)} records are fine.")
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(HERE / "web", OUT)
    (OUT / "posts").mkdir()
    write = lambda n, s: (OUT / n).write_text(s, encoding="utf-8")
    write("index.html", index(posts, places, photos))
    write("about.html", about(posts))
    for r in posts:
        write(link(r), post(r, places, photos))
    (OUT / "fingerposts.csv").write_text(table(posts), encoding="utf-8-sig", newline="")
    shutil.copy(HERE / "data/fingerposts.json", OUT)
    (OUT / "photos").mkdir()
    for p in photos:
        shutil.copy(HERE / "photos" / p["photo"], OUT / "photos")
    print(f"Built {len(posts)} posts with {len(photos)} photos into _site/")


if __name__ == "__main__":
    main()
