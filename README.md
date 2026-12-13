# 书架

A static Astro bookshelf for the Retypeset 墨蓝 blog. All catalog entries render as HTML. The reading-status filters work locally in the browser. The palette follows the system color scheme. Each row links to its original book pages.

[Bookshelf](https://flynncao.github.io/bookshelf/) · [Douban / nalutalo](https://www.douban.com/people/flynncao) · [Goodreads / Majimy](https://www.goodreads.com/user/show/165341751-majimy)

## Run

Use Node 24 and npm.

```sh
npm ci
npm run dev
```

`npm run build` checks the catalog and writes the static site to `dist/`. Use `npm run preview` to serve that build locally.

## Catalog

The initial snapshot contains 171 books. Of these, 110 are read, 6 currently reading and 55 to read. Douban contributes 138 publicly visible rows and Goodreads contributes 46. Thirteen editions match across both sources. The three disagreements on reading status are *Demian*, *The Plague* and *Beneath the Wheel*. The display uses the Douban shelf and shows both original statuses next to the source links.

`data/catalog.json` contains the public display fields from the merged snapshot. `data/goodreads.json` contains normalized book records and the curated Douban subject IDs for confirmed matches. A book can carry different titles across its two editions. The collector joins on the reviewed IDs, keeps each original rating and shelf, and records discrepancies in `statusConflict`. An unknown match stays separate until reviewed.

## Refresh Douban

From a Python 3.10+ virtual environment:

```sh
python -m pip install -r requirements.txt
python scripts/refresh.py --check
python scripts/refresh.py
python scripts/cache_covers.py
npm run build
```

The collector makes public GET requests to the three Douban shelves with a pause between pages. It validates page identity, pagination, counts and duplicate IDs before replacing the catalog. Douban counted 105 read books in the initial collection and exposed 104. A one-book discrepancy is accepted only when all previously visible entries from that shelf are still present. A failed request or incomplete set keeps the last snapshot available. The cover cache stores available Douban thumbnails and the display uses a title fallback for missing images.

To rebuild offline, run `python scripts/refresh.py --pages-dir /path/to/saved/pages` with the numbered `collect-0.html`, `do-0.html` and `wish-0.html` pages and their subsequent offsets. A Douban short comment takes precedence in the displayed note. When both sources have a review, the Goodreads source retains its full text.

Review the catalog diff before publishing. Refreshes run locally. The publishing workflow builds from committed data and never signs in to either books service.

## Refresh Goodreads

The full shelves for this profile require a signed-in reader. The checked-in 46-row snapshot supplies Goodreads on every Douban refresh. To update it, use the account's own library export or review the shelves in a private browser session. Update the normalized records in `data/goodreads.json` with the title, author, public book URL, shelf, rating, display date, and any review chosen for publication. Use `read`, `reading` or `to-read` for the shelf and `null` for absent ratings, dates and reviews. Preserve confirmed `doubanId` values when updating existing editions. Then run the Douban refresh and build. Keep original exports, raw HTML and authentication material outside the repository.

Store non-exclusive Goodreads shelves in the record’s optional `tags` array. The catalog keeps tags on each source. On a read record that only has an added date, set `dateKind` to `added` so the badge can identify it correctly.

## Deployment

The Pages workflow publishes `main` to the URL linked above. The blog uses a separate repository and deployment. The Cloudflare Worker in `edge/worker.mjs` fronts this Pages origin for the custom hostnames. It serves the published files on the plural hostname and returns a permanent redirect on the singular hostname, preserving the path and query string.

Use Wrangler with credentials scoped to the personal **flynncao.uk** zone and its owning account. Confirm the personal account in `wrangler whoami`, set `CLOUDFLARE_ACCOUNT_ID` to that account, and run `npx wrangler deploy` from this directory. The two routes in `wrangler.jsonc` cover only the listed hostnames. Configure the following proxied DNS records in the same zone. The Worker requests the Pages origin under its native hostname, so Pages can continue to serve the project URL.

| Name | Type | Target | Proxy |
| --- | --- | --- | --- |
| books | CNAME | flynncao.github.io | Proxied |
| book | CNAME | flynncao.github.io | Proxied |

## License and credits

Application and collector code are MIT-licensed. The layout uses the blog's Retypeset typography and 墨蓝 palette. EarlySummer font files carry their [SIL Open Font License](public/fonts/OFL.txt). Snell and STIX are referenced from the blog's pinned assets. Book covers, reviews and catalog material retain their respective rights.
