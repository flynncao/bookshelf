"""Refresh the three public Douban shelves and merge the local Goodreads snapshot."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup
import requests

DATA = Path(__file__).resolve().parents[1] / "data"
BASE = "https://book.douban.com/people/flynncao/"
SHELVES = {"collect": ("read", "读过"), "do": ("reading", "在读"), "wish": ("to-read", "想读")}
SUBJECT = re.compile(r"https://book\.douban\.com/subject/(\d+)/")
COVER = re.compile(r"https://img\d+\.doubanio\.com/view/subject/s/public/s\d+\.jpg")


def text_of(row, selector):
    node = row.select_one(selector)
    return node.get_text(" ", strip=True) if node else ""


def parse_row(row, status):
    link = row.select_one("h2 a[href]")
    if link is None or not SUBJECT.fullmatch(link["href"]) or not link.get("title"):
        raise ValueError("Unrecognized book entry")
    image = row.select_one(".pic img[src]")
    cover = image["src"] if image else None
    if cover and not COVER.fullmatch(cover):
        raise ValueError("Unrecognized cover URL")
    rating = row.select_one('[class^="rating"][class$="-t"]')
    stars = re.fullmatch(r"rating([1-5])-t", rating["class"][0]) if rating else None
    date = re.search(r"\d{4}-\d{2}-\d{2}", text_of(row, ".date"))
    comment = text_of(row, "p.comment.comment-item") or text_of(row, ".comment")
    return {
        "url": link["href"], "title": link["title"].strip(),
        "author": text_of(row, ".pub").split(" / ")[0],
        "date": date[0] if date else None, "status": status,
        "rating": int(stars[1]) if stars else None, "cover": cover,
        "comment": comment or None,
        "tags": [tag for anchor in row.select(".tags a") if (tag := anchor.get_text(strip=True))],
    }


def fetch(url):
    for retry_delay in (6, 12, None):
        try:
            response = requests.get(url, timeout=20, allow_redirects=False,
                                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://book.douban.com/"})
        except (requests.Timeout, requests.ConnectionError):
            if retry_delay is None:
                raise
        else:
            if response.status_code == 200:
                time.sleep(1)
                return response.content
            if retry_delay is None or response.status_code not in (302, 403, 429, 500, 502, 503, 504):
                raise ValueError(f"Public Douban shelf returned HTTP {response.status_code}")
        time.sleep(retry_delay)


def collect_shelf(slug, previous, load=fetch):
    status, label = SHELVES[slug]
    start, total = 0, None
    url = BASE + slug
    books = {}
    while True:
        soup = BeautifulSoup(load(url), "html.parser")
        heading = re.fullmatch(r"nalutalo\s*" + label + r"的书\s*[（(](\d+)[)）]", text_of(soup, "h1"))
        if not heading or (total is not None and int(heading[1]) != total):
            raise ValueError(f"Missing or changed shelf heading for {slug}")
        total = int(heading[1])
        rows = soup.select(".interest-list .subject-item")
        if len(rows) > min(15, total - start) or (not rows and (total or previous)):
            raise ValueError(f"Incomplete shelf page for {slug} at {start}")
        for row in rows:
            book = parse_row(row, status)
            if book["url"] in books:
                raise ValueError(f"Repeated book on {slug}")
            books[book["url"]] = book
        following = soup.select_one(".paginator .next a[href]")
        start += 15
        if start >= total:
            if following:
                raise ValueError(f"Unexpected additional page on {slug}")
            break
        if not following:
            raise ValueError(f"Missing next page on {slug}")
        url = urljoin(BASE + slug, following["href"])
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc, parts.path) != ("https", "book.douban.com", f"/people/flynncao/{slug}") or parse_qs(parts.query).get("start") != [str(start)]:
            raise ValueError("Unrecognized Douban pagination link")
    if len(books) != total:
        missing = previous.keys() - books.keys()
        if not previous or total != len(books) + 1 or len(missing) > 1:
            raise ValueError(f"Incomplete public shelf {slug}: {len(books)} of {total}")
        if missing:
            return books, previous[missing.pop()]
    return books, None


def source(book, name):
    result = {
        "name": name,
        **{key: book[key] for key in ("url", "status", "rating", "date")},
        "tags": book.get("tags", []),
    }
    if "dateKind" in book:
        result["dateKind"] = book["dateKind"]
    return result


def merge_book(douban, goodreads):
    primary = douban or goodreads
    gr = goodreads or {}
    db = douban or {}
    sources = []
    if goodreads:
        gr_source = source(gr, "Goodreads")
        if db.get("comment") and gr.get("comment"):
            gr_source["comment"] = gr["comment"]
        sources.append(gr_source)
    if douban:
        sources.append(source(db, "豆瓣"))
    book = {
        "title": primary["title"],
        "titleAlt": gr.get("title") if gr.get("title") != primary["title"] else None,
        "author": primary["author"] or gr.get("author"),
        "status": primary["status"],
        "rating": gr.get("rating") or db.get("rating"),
        "date": db.get("date") or gr.get("date"),
        "comment": db.get("comment") or gr.get("comment"),
        "cover": db.get("cover"), "sources": sources,
    }
    if douban and goodreads and db["status"] != gr["status"]:
        book["statusConflict"] = {"goodreads": gr["status"], "douban": db["status"]}
    return book


def previous_douban_shelves(current, goodreads):
    shelves = {status: {} for status, _ in SHELVES.values()}
    reviews = {row["url"]: row.get("comment") for row in goodreads}
    for book in current:
        sources = {s["name"]: s for s in book["sources"]}
        db = sources.get("豆瓣")
        if not db:
            continue
        comment = book["comment"]
        gr = sources.get("Goodreads")
        # A sole Goodreads review lives on the merged book. Only carry forward
        # a Douban note here (the Goodreads review is merged from the snapshot).
        if gr and not gr.get("comment") and comment == reviews.get(gr["url"]):
            comment = None
        shelves[db["status"]][db["url"]] = {
            **db, "title": book["title"], "author": book["author"],
            "cover": book["cover"], "comment": comment,
        }
    return shelves


def collect(current, goodreads, load=fetch):
    douban = {}
    hidden_candidates = []
    previous = previous_douban_shelves(current, goodreads)
    for slug, (status, _) in SHELVES.items():
        shelf, candidate = collect_shelf(slug, previous[status], load)
        if douban.keys() & shelf.keys():
            raise ValueError("A book moved between shelves during collection")
        douban.update(shelf)
        if candidate:
            hidden_candidates.append(candidate)
    # A known URL missing on one shelf may now be public on another. Restore
    # its last record only if none of the three complete walks found it.
    for candidate in hidden_candidates:
        douban.setdefault(candidate["url"], candidate)
    merged = []
    seen_urls, seen_matches = set(), set()
    for gr in goodreads:
        if not re.fullmatch(r"https://www\.goodreads\.com/book/show/[\w.%-]+", gr["url"]) or gr["url"] in seen_urls:
            raise ValueError("Invalid or duplicate Goodreads URL")
        if not gr["title"].strip() or gr["status"] not in {"read", "reading", "to-read"}:
            raise ValueError("Missing Goodreads title or invalid shelf")
        if gr["rating"] is not None and (type(gr["rating"]) is not int or not 1 <= gr["rating"] <= 5):
            raise ValueError("Invalid Goodreads rating")
        seen_urls.add(gr["url"])
        match = gr.get("doubanId")
        if match and (not re.fullmatch(r"\d+", match) or match in seen_matches):
            raise ValueError("Invalid or duplicate cross-source edition match")
        seen_matches.add(match)
        db = douban.pop(f"https://book.douban.com/subject/{match}/", None) if match else None
        merged.append(merge_book(db, gr))
    return merged + [merge_book(db, None) for db in douban.values()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fetch, validate and report counts without writing.")
    parser.add_argument("--pages-dir", type=Path, help="Read saved Douban shelf pages locally (e.g. collect-0.html).")
    args = parser.parse_args()
    path = DATA / "catalog.json"
    original = path.read_bytes()
    current = json.loads(original)["books"]
    goodreads = json.loads((DATA / "goodreads.json").read_text())

    def load_saved_page(url):
        parts = urlsplit(url)
        slug = parts.path.rsplit("/", 1)[-1]
        offset = parse_qs(parts.query).get("start", ["0"])[0]
        return (args.pages_dir / f"{slug}-{offset}.html").read_bytes()

    books = collect(current, goodreads, load_saved_page if args.pages_dir else fetch)
    for status in ("read", "reading", "to-read"):
        print(status, sum(book["status"] == status for book in books))
    print("total", len(books), "overlaps", sum(len(b["sources"]) == 2 for b in books),
          "conflicts", sum("statusConflict" in b for b in books))
    if args.check or books == current:
        return
    if path.read_bytes() != original:
        raise ValueError("Catalog changed during collection. Run the refresh again.")
    updated = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "books": books}
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=DATA, delete=False) as out:
        json.dump(updated, out, ensure_ascii=False, indent=2)
        out.write("\n")
    Path(out.name).replace(path)


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException:
        raise SystemExit("Could not read the public Douban shelf. Catalog retained.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
