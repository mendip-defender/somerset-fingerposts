"""Build the Somerset fingerposts website into _site/. Needs Python 3.10 or later and nothing else.

  python3 build.py            check the records and build the site
  python3 build.py --check    check the records only"""
import collections, csv, html, io, json, math, pathlib, re, shutil, sys, urllib.parse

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
# The condition codes in section 3.6 of the 2017 handbook. A post can have several.
CODES = {"A": ("No defects", "Intact, clean and well painted."),
         "B": ("Dirty", "Dirt or algae that needs cleaning off."),
         "C": ("Overgrown", "Hidden or being covered by a hedge or other plants, so it needs a trim."),
         "D": ("Worn paint", "Loose or flaking paint, or light rust. Needs repainting."),
         "E": ("Heavy rust", "Deep rust. Parts may need treating in a workshop."),
         "F": ("Broken or missing parts", "Something needs repairing or replacing."),
         "G": ("Leaning", "The post needs setting upright. The handbook keeps this code for a dangerous lean, which a photo cannot settle.")}
HANDBOOK = "https://comptondando-pc.gov.uk/wp-content/uploads/2022/01/2017.09.18-Fingerpost-Handbook-pdf-Somerset-Edition-Version-4-PART-1.pdf"
# A pin this many metres or less from a parish border is listed under the parish on the other side too.
BORDER = 100
DISTRICTS = {"Mendip", "Sedgemoor", "South Somerset", "Taunton Deane", "West Somerset", "Bath and North East Somerset", "North Somerset"}
KINDS = {"council", "private", "other"}
esc = lambda s: html.escape(str(s))


def load():
    """Read the data. Each post also gets the parish and old district that its pin is in, or None,
    and a list of the Somerset parishes just over the border from it."""
    read = lambda n: json.loads((HERE / "data" / n).read_text(encoding="utf-8"))
    with open(HERE / "data/photos.csv", newline="", encoding="utf-8-sig") as f:
        photos = list(csv.DictReader(f))
    # Deleting a photo file is enough to take it off the site, so skip rows whose file has gone.
    posts, parishes = read("fingerposts.json"), read("parishes.json")
    for r in posts:
        lat, lon = r["location"]["lat"], r["location"]["lon"]
        home = lat is not None and next((p for p in parishes if inside(lat, lon, p)), None)
        r["parish"], r["district"] = (home["name"], home["district"]) if home else (None, None)
        r["near"] = sorted((p["name"], p["district"]) for p in parishes if lat is not None and p is not home and p["district"] in DISTRICTS and close(lat, lon, p))
    return posts, read("places.json"), read("lost-arms.json"), [p for p in photos if (HERE / "photos" / p["photo"]).exists()]


def check(posts, places, lost, photos):
    """Return a list of problems. An empty list means the records are fit to publish."""
    bad, ids = [], set()
    for r in posts:
        i, l = r["id"], r["location"]
        if i in ids:
            bad.append(f"{i}: used twice")
        ids.add(i)
        if r["condition"]["grade"] not in GRADES:
            bad.append(f"{i}: unknown condition {r['condition']['grade']}")
        codes = r["condition"]["codes"]
        if set(codes) - set(CODES) or ("A" in codes and len(codes) > 1):
            bad.append(f"{i}: condition codes must be letters from A to G, with A only on its own")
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
    ids |= {a["id"] for a in lost}
    for p in photos:
        if p["post"] not in ids:
            bad.append(f"{p['photo']}: no such post {p['post']}")
        if None in p:
            bad.append(f"{p['photo']}: put quotes round any text with a comma in data/photos.csv")
    for f in (HERE / "photos").iterdir():
        if f.name not in {p["photo"] for p in photos}:
            bad.append(f"photos/{f.name}: add a row for it to data/photos.csv")
    return bad


def inside(lat, lon, parish):
    """Is the point in the parish? Counts how many edges a line running east from it crosses."""
    odd = False
    if "box" not in parish:
        xs, ys = zip(*(p for ring in parish["outline"] for p in ring))
        parish["box"] = min(ys), max(ys), min(xs), max(xs)
    s, n, w, e = parish["box"]
    if not (s <= lat <= n and w <= lon <= e):
        return False
    for ring in parish["outline"]:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) / (y2 - y1) * (x2 - x1):
                odd = not odd
    return odd


def close(lat, lon, parish):
    """Is the point within BORDER metres of the parish? Works in metres on a flat map, which is fine this close."""
    up, across = 111320, 111320 * math.cos(math.radians(lat))
    if inside(lat, lon, parish):
        return True
    s, n, w, e = parish["box"]
    if not (s - BORDER / up <= lat <= n + BORDER / up and w - BORDER / across <= lon <= e + BORDER / across):
        return False
    for ring in parish["outline"]:
        line = [((x - lon) * across, (y - lat) * up) for x, y in ring]
        for (x1, y1), (x2, y2) in zip(line, line[1:]):
            dx, dy = x2 - x1, y2 - y1
            along = max(0, min(1, -(x1 * dx + y1 * dy) / (dx * dx + dy * dy or 1)))
            if math.hypot(x1 + along * dx, y1 + along * dy) <= BORDER:
                return True
    return False


def homes(r):
    """Every (district, parish) a post is listed under: the one its pin is in, then any just over the border."""
    return ([(r["district"], r["parish"])] if r["parish"] else []) + [(d, p) for p, d in r["near"]]


def parish_name(p):
    return p.replace(" (no parish)", "") if "(" in p else p + " parish"


def miles(m):
    if m is None:
        return ""
    whole, part = int(m), round(m % 1, 2)
    return (str(whole) if whole else "") + {0: "", .25: "¼", .33: "⅓", .38: "⅜", .5: "½", .75: "¾"}[part]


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
<header><div class="wrap">{site}<nav aria-label="Main"><a href="{root}index.html">Map and list</a><a href="{root}handbook.html">Looking after posts</a><a href="{root}lost-and-unknown.html">Lost and unknown</a><a href="{root}about.html">About</a></nav></div></header>
{body}
<footer><div class="wrap"><p>Recorded from photos shared in a <a href="{GROUP}">Facebook group</a>, with the group owner's agreement.</p>
<p>Map and most place positions © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</p></div></footer>
{js}</body></html>"""


def link(r):
    return f"posts/{r['id'].lower()}.html"


def pin(r, url=None):
    l = r["location"]
    return {"id": r["id"].lower(), "name": r["name"], "lat": l["lat"], "lon": l["lon"], "radius": l["radius_m"], "grade": r["condition"]["grade"], "status": r.get("status"), "url": url}


def needs(r):
    return ", ".join(CODES[k][0] if n == 0 else CODES[k][0].lower() for n, k in enumerate(k for k in r["condition"]["codes"] if k != "A"))


def where(l):
    if l["lat"] is None:
        return "Location not known"
    size = f"{l['radius_m'] / 1000:g} km" if l["radius_m"] >= 1000 else f"{l['radius_m']} m"
    return f"{l['confidence'].capitalize()} confidence, within about {size}"


def index(posts, places, photos):
    rows = ""
    for r in posts:
        g, l = r["condition"]["grade"], r["location"]
        words = [r["id"], r["name"], r["area"], r["condition"]["notes"], needs(r)] + [w for a in r["arms"] for d in a["destinations"] for w in (d["text"], d["place"] or "")]
        pic = next((f'<img src="photos/{esc(p["photo"])}" alt="" loading="lazy">' for p in photos if p["post"] == r["id"]), "")
        tag = {"historic": "Old photo. ", "current": ""}[r["era"]] + ("Private sign. " if r["kind"] == "private" else "") + (f'<b>{esc(r["status"])}.</b> ' if r.get("status") else "")
        rows += (f'<li id="{r["id"].lower()}" data-grade="{g}" data-codes="{"".join(r["condition"]["codes"])}" data-sure="{l["confidence"]}" data-homes="{esc("|".join(f"{d}/{p}" for d, p in homes(r)))}" data-text="{esc(" ".join(words).lower())}">'
                 f'<div class="pic">{pic}</div><div><h2><a href="{link(r)}">{esc(r["name"])}</a></h2><p><span class="g {g}">{g.capitalize()}</span></p>{f"<p>{needs(r)}</p>" if needs(r) else ""}<p>{tag}{where(l)}</p></div>'
                 f'<div class="arms">{"".join(map(arm, r["arms"]))}</div></li>\n')
    count = lambda key, k: sum(key(r) == k for r in posts)
    opts = lambda names, key: "".join(f'<option value="{k}">{k.capitalize()} ({count(key, k)})</option>' for k in names)
    by_parish = collections.Counter(h for r in posts for h in homes(r))
    districts = collections.Counter(d for r in posts for d in {d for d, _ in homes(r)} or {"none"})
    choose = "".join(f'<option value="{esc(d)}">{esc(d)} ({n})</option>' for d, n in sorted(districts.items()) if d != "none")
    choose += f'<option value="none">Not known ({districts["none"]})</option>' if districts["none"] else ""
    parishes = "".join(f'<optgroup label="{esc(d)}">' + "".join(f'<option value="{esc(d)}/{esc(p)}">{esc(p)} ({n})</option>' for (e, p), n in sorted(by_parish.items()) if e == d) + "</optgroup>" for d in sorted({d for d, _ in by_parish}))
    codes = "".join(f'<option value="{k}">{v[0]} ({sum(k in r["condition"]["codes"] for r in posts)})</option>' for k, v in CODES.items())
    body = f"""<div id="map" role="region" aria-label="Map of fingerposts"></div>
<main class="wrap"><p class="lead">{len(posts)} of Somerset's old cast iron road signs: where they stand, what their arms say and what state they are in. Each shaded circle shows the area a post should be in. The council estimated in 2017 that about 2,000 survive in the historic county, so there are plenty left to find.</p>
<form id="f" hidden><label class="w">Search for a place<input id="q" type="search" autocomplete="off"></label>
<label>District<select id="d"><option value="">Any district</option>{choose}</select></label>
<label>Parish<select id="h"><option value="">Any parish</option>{parishes}</select></label>
<label>Condition<select id="c"><option value="">Any condition</option>{opts(GRADES, lambda r: r["condition"]["grade"])}</select></label>
<label>Problem<select id="p"><option value="">Any problem</option>{codes}</select></label>
<label>Location confidence<select id="l"><option value="">Any confidence</option>{opts(SURE, lambda r: r["location"]["confidence"])}</select></label></form>
<p class="count" id="n" role="status">{len(posts)} posts.</p><ul class="posts">{rows}</ul></main>"""
    used = {d["place"] for r in posts for a in r["arms"] for d in a["destinations"] if d["place"]}
    data = {"posts": [pin(r, link(r)) for r in posts if r["location"]["lat"] is not None],
            "names": [{"name": n, "lat": places[n]["lat"], "lon": places[n]["lon"]} for n in sorted(used)]}
    return page("Somerset fingerposts", body, f"A map and record of {len(posts)} Somerset fingerposts: where they stand, what they say and their condition.", data=data)


def credit(p):
    who = f"Photo by {esc(p['photographer'])}, shared in" if p["photographer"].strip() else "Photo shared in"
    return f'{who} the <a href="{GROUP}">Facebook group</a>{", " + esc(p["date"]) if p["date"] else ""}'


MONTHS = "January February March April May June July August September October November December".split()


def when(p):
    """Sort key for a photo's date, as year, month, day. Parts that are not known count as 0."""
    year = re.search(r"\b(1[89]|20)\d\ds?\b", p["date"])
    month = next((i for i, m in enumerate(MONTHS, 1) if m in p["date"]), 0)
    day = re.search(r"\b(\d{1,2}) (?=[A-Z])", p["date"])
    return int(year[0][:4]) if year else 0, month, int(day[1]) if day else 0


def dated(p):
    d = p["date"].strip()
    return f"<b>{esc(d[0].upper() + d[1:]) if d else 'Date not known'}</b><br>{credit({**p, 'date': ''})}"


def post(r, places, photos):
    l, c = r["location"], r["condition"]
    mine = sorted((p for p in photos if p["post"] == r["id"]), key=when, reverse=True)
    figs = [f'<figure><a href="../photos/{esc(p["photo"])}"><img src="../photos/{esc(p["photo"])}" alt="Fingerpost: {esc(r["name"])}" loading="lazy"></a><figcaption>{dated(p)}</figcaption></figure>' for p in mine]
    more = f'<section class="more"><h2>{"Other photos" if len(figs) > 2 else "Another photo"} of this post</h2>{"<p>Newest first.</p>" if len(figs) > 2 else ""}<div>{"".join(figs[1:])}</div></section>' if figs[1:] else ""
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
    near = " and ".join(f'{esc(parish_name(p))}{", " + esc(d) if d != r["district"] else ""}' for p, d in r["near"])
    home = f'<p>The pin is in {esc(parish_name(r["parish"]))}, {esc(r["district"])}.{f" It is within {BORDER} metres of {near}, so it is listed there too." if near else ""}</p>' if r["parish"] else ""
    status = f'<p class="away">{esc(r["status"])}. The post is not standing at the moment.</p>' if r.get("status") else ""
    kind = "<p>This is a private sign, not one put up by the council.</p>" if r["kind"] == "private" else ""
    body = f"""<main class="wrap small"><div class="post"><div>{figs[0] if figs else drawing}</div><div>
<h1>{esc(r["name"])}</h1><p class="note">Record {r["id"]}, added {r["added"]}</p>{kind}
{status}<h2>Condition</h2><p><span class="g {c["grade"]}">{c["grade"].capitalize()}</span></p><p>{esc(c["notes"])}</p>{f'<p>{needs(r)}. <a href="../handbook.html#codes">What this means</a></p>' if needs(r) else ""}
<h2>Location</h2><p><b>{where(l)}.</b> {esc(l["method"])}</p>{home}{ref}{maps}
<h2>Know this post?</h2><p>A correction to the wording, place, condition or photo credit helps. <a href="{esc(issue)}">Send a correction on GitHub</a> or comment in the <a href="{GROUP}">Facebook group</a>.</p>
</div></div>{more}</main>"""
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
<h2>Parishes and districts</h2><p>These come from where the pin is, so a post with a large circle may really be in the parish next door. A post within {BORDER} metres of a border is listed under the parishes and districts on both sides, so the numbers beside them add up to more than the total. Mendip, Sedgemoor, South Somerset, Taunton Deane and West Somerset are the old districts, which Somerset Council has since replaced. They are kept here because people still use the names. Parish outlines are from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>. District names come from the Office for National Statistics under the <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">Open Government Licence v3.0</a>, and contain OS data © Crown copyright and database right.</p>
<h2>How condition is judged</h2><p>Each grade comes from the photos alone, so it describes the post on the day the photo was taken.</p>{li(GRADES)}
<p>Each post is also marked with the <a href="handbook.html#codes">problems it has</a>, using the council's own codes.</p>
<h2 id="photos">Photos and credits</h2><p>Photos belong to the people who took them and were shared in the group. The photographer is named where we know who it was, and the group is credited otherwise. Number plates are blurred.</p><p>The date is usually the day the photo was posted in the group, which can be later than the day it was taken. A date that starts with "about" is worked out from the order of the posts in the group.</p>
<p>If a photo is yours, you can ask for your name to be added or for the photo to be taken down. Comment in the <a href="{GROUP}">group</a> or <a href="{REPO}/issues/new?title=Photo">tell us on GitHub</a>, and give the record number.</p>
<h2>Use the data</h2><p>Download the records as a <a href="fingerposts.csv">spreadsheet (CSV)</a> or as <a href="fingerposts.json">JSON</a>.</p></div></main>"""
    return page("About, Somerset fingerposts", body, "How these fingerpost records are made, and how photos are credited.")


def handbook(posts):
    name = {r["id"]: r["name"] for r in posts}
    to = lambda i, t: f'<a href="posts/{i.lower()}.html">{t}</a>' if i in name else t
    codes = "".join(f"<li><b>{k}, {v[0].lower()}:</b> {v[1]}</li>" for k, v in CODES.items())
    body = f"""<main class="wrap"><div class="text"><h1>Looking after fingerposts</h1>
<p>In 2017 Somerset County Council and the South West Heritage Trust published a guide to surveying, cleaning, painting and repairing the county's fingerposts. Its full title is Somerset Traditional Fingerposts: Maintenance, Repair &amp; Restoration Handbook, Version 4, September 2017.</p>
<p><a href="{HANDBOOK}">Read the handbook (PDF, 57 pages)</a></p><p class="note">This copy is on Compton Dando Parish Council's website.</p>
<p class="away">The handbook is from 2017. Somerset Council replaced the county council in 2023, so contacts, forms and procedures may have changed.</p>
<h2>Before you touch a post</h2><p>The posts belong to the highway authority. The handbook says any work, even cleaning or painting, has to be agreed with the council first, and that hedges need the landowner's permission. It also covers how to work safely near traffic. Ask your parish council or Somerset Council what applies now. Posts in North Somerset or Bath and North East Somerset come under those councils.</p>
<h2 id="codes">Condition codes</h2><p>The handbook sorts condition into seven codes, and a post can have more than one. We use them here, judged from photos alone, so they are provisional.</p><ul>{codes}</ul>
<h2>What the paint can tell you</h2><p>The colours changed with national rules, so old paint can hint at a post's age.</p>
<ul><li><b>1921 to 1933:</b> white all over with black lettering.</li><li><b>1933 to 1964:</b> black and white bands on the post.</li><li><b>1964 to the early 2000s:</b> a grey post with white arms.</li><li><b>Recent repaints:</b> a very dark grey post with white arms.</li></ul>
<p>A few posts are painted red. The handbook says nobody is sure why, and pictures one near Wambrook and one near Triscombe. Those are probably our {to("SOM-0066", "red post near Wambrook")} and {to("SOM-0110", "Red Post")}.</p>
<h2>Who made them</h2><p>The Sheldon foundry in Wells made most of the posts that survive, in the years after the Second World War. You can read its name on the column at {to("SOM-0089", "West Buckland")}.</p>
<h2>How many are left</h2><p>The handbook estimates about 2,000 in the historic county, from guide posts marked on Ordnance Survey maps. About 1,700 of those are in the area Somerset Council covers. This site has {len(posts)} records so far.</p></div></main>"""
    return page("Looking after fingerposts, Somerset fingerposts", body, "The 2017 Somerset fingerpost handbook, its condition codes and what paint colours say about a post's age.")


def lost_and_unknown(posts, lost, photos):
    figs = lambda i, alt: "".join(f'<figure><img src="photos/{esc(p["photo"])}" alt="{esc(alt)}" loading="lazy"><figcaption>{credit(p)}</figcaption></figure>' for p in photos if p["post"] == i)
    unknown = [r for r in posts if r["location"]["lat"] is None]
    places = "".join(f'<h3 id="{r["id"].lower()}">{esc(r["name"])}</h3>{figs(r["id"], "Fingerpost: " + r["name"])}<p>{esc(r["location"]["method"])}</p>'
                     f'<p>{esc(r["condition"]["notes"])} <a href="{link(r)}">See record {r["id"]}</a></p>' for r in unknown)
    show = lambda items: "".join(f'<h3 id="{a["id"].lower()}">{esc(a["text"])}</h3>{figs(a["id"], "Fingerpost arm: " + a["text"])}<p>{esc(a["notes"])}</p><p>{esc(a["origin"])}</p>' for a in items)
    arms = show(a for a in lost if not a.get("old"))
    old = show(a for a in lost if a.get("old"))
    old = f"<h2>Known only from old photos</h2><p>These posts have gone, or we aren't sure where they stood, so they are not counted either.</p>{old}" if old else ""
    body = f"""<main class="wrap"><div class="text"><h1>Lost and unknown</h1>
<p>Can you help place these? If you recognise a post, or know where an arm came from, comment in the <a href="{GROUP}">Facebook group</a> or <a href="{REPO}/issues/new?title=Lost+and+unknown">tell us on GitHub</a>.</p>
<h2>Posts we can't place</h2><p>These posts are in the list but not on the map, because nothing in the photo settles where they are.</p>{places}
<h2>Taken down or found loose</h2><p>These are not standing at the roadside, so they are not counted with the posts.</p>{arms}{old}</div></main>"""
    return page("Lost and unknown, Somerset fingerposts", body, "Somerset fingerposts we can't place, and arms no longer standing at the roadside.")


def table(posts):
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow("id name area parish district near_parishes lat lon accuracy_m confidence condition condition_codes condition_notes arms kind era status added".split())
    for r in posts:
        l, c = r["location"], r["condition"]
        w.writerow([r["id"], r["name"], r["area"], r["parish"], r["district"], "; ".join(f"{p}, {d}" for p, d in r["near"]), l["lat"], l["lon"], l["radius_m"], l["confidence"], c["grade"], "".join(c["codes"]), c["notes"], arms_text(r), r["kind"], r["era"], r.get("status", ""), r["added"]])
    return f.getvalue()


def main():
    posts, places, lost, photos = load()
    bad = check(posts, places, lost, photos)
    if bad:
        sys.exit("Not built. Fix these first:\n  " + "\n  ".join(bad))
    lone = [r["id"] for r in posts if r["location"]["lat"] is not None and not r["parish"]]
    if lone:
        print(f"No parish for {', '.join(lone)}. Run python3 tools/parishes.py to look them up.")
    if "--check" in sys.argv:
        return print(f"{len(posts)} records are fine.")
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(HERE / "web", OUT)
    (OUT / "posts").mkdir()
    write = lambda n, s: (OUT / n).write_text(s, encoding="utf-8")
    write("index.html", index(posts, places, photos))
    write("handbook.html", handbook(posts))
    write("lost-and-unknown.html", lost_and_unknown(posts, lost, photos))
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
