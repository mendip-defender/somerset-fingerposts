# Somerset fingerposts

**See the map: https://mendip-defender.github.io/somerset-fingerposts/**

A map and record of Somerset's old fingerposts: where they stand, what their arms say and what condition they are in. A Python script turns the records into a static website, which GitHub Pages hosts.

## Build it

    python3 build.py
    python3 -m http.server -d _site

Then open http://localhost:8000. It needs Python 3.10 or later and no packages. The build stops if a record is wrong or a photo has no row in `data/photos.csv`.

## What is here

- `data/fingerposts.json`: the records, one per post. Edit this one.
- `data/places.json`: positions of the places named on the arms, mostly from OpenStreetMap.
- `data/parishes.json`: outlines of the parishes that have a post in them or just over their border, and the old district each is in. `build.py` uses them to work out each post's parish from its position. A post within 100 metres of a border is listed under both sides. Run `python3 tools/parishes.py` after adding or moving posts, to fetch any outline that is missing.
- `data/lost-arms.json`: arms that are no longer on a post. They show on the "Lost and unknown" page and are not counted as posts. Posts with no position appear there too, automatically.
- `data/photos.csv`: which post each photo shows, who took it and when. Post pages show the newest photo first, so write dates like `posted 7 July 2026` or `taken in August 2025`.
- `web/`: styles, map script, fonts and Leaflet.
- `tools/locate.py`: estimates a position from the arms, for example `python3 tools/locate.py "Hemington=2" "Buckland Dinham=3" "Vobster=1.5"`.

## Photos

`photos/` holds the photos and `data/photos.csv` has one row for each. You can do all of this on GitHub, without installing anything.

- **Add a name:** open `data/photos.csv`, press the pencil and type it in the `photographer` column. Photos without a name are credited to the Facebook group.
- **Take a photo down:** delete its file from `photos/`. It leaves the site at the next update but stays in the repository's history.
- **Add a photo:** put the file in `photos/` and add a row for it. Blur number plates first.

Google Street View images belong to Google, so do not add them.

## Records

`location.confidence` and `condition.grade` use the words explained on the site's About page. `condition.codes` holds the letters A to G from the council's 2017 handbook, listed at the top of `build.py`. C means overgrown, and A goes on its own. `miles` is null when the arm gives no distance or it could not be read, and `legible` is false when the wording or distance is uncertain. `text` keeps the sign's own spelling, and `place` is the modern name in `places.json`. `kind` is council, private or other. `era` is historic when only an old photo is known. `status` is optional and shows as a notice, for example when a post is away for repair. Delete it when the post is back.

## Turn the website on

In Settings, under Pages, set the source to GitHub Actions. Each change to `main` then updates the site.
