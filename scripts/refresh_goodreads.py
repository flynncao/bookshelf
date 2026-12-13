"""Refresh the Goodreads snapshot from the signed-in, single-page all shelf."""
from collections import Counter
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import requests

SNAPSHOT = Path(__file__).resolve().parents[1] / "data/goodreads.json"
SHELF_URL = "https://www.goodreads.com/review/list/165341751?shelf=all&per_page=100"
BOOK_URL = re.compile(r"https://www\.goodreads\.com/book/show/(\d+)(?:[.-][\w.%-]+)?")
EXCLUSIVE = {"read": "read", "currently-reading": "reading", "to-read": "to-read"}


class ShelfError(ValueError):
    """A fixed diagnostic safe to include in the job log."""


def session_cookies(export):
    if not export:
        raise ShelfError("missing session")
    payload = json.loads(export)
    if not isinstance(payload, dict) or not isinstance(payload.get("cookies"), list):
        raise ShelfError("invalid session format")
    jar = requests.cookies.RequestsCookieJar()
    for cookie in payload["cookies"]:
        domain = cookie["domain"]
        if domain.lstrip(".").lower() not in {"goodreads.com", "www.goodreads.com"}:
            continue
        expires = cookie.get("expires", -1)
        if expires != -1 and expires <= time.time():
            continue
        jar.set(cookie["name"], cookie["value"], domain=domain, path=cookie["path"],
                secure=True, expires=None if expires == -1 else int(expires))
    if not jar:
        raise ShelfError("no current Goodreads cookies")
    return jar


def fetch():
    jar = session_cookies(os.environ.get("GOODREADS_COOKIES"))
    with requests.get(SHELF_URL, cookies=jar, timeout=(10, 40), headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }) as response:
        if response.status_code != 200:
            raise ShelfError("unsuccessful HTTP response")
        return response.content, response.url


def text(node):
    return " ".join(node.get_text().split()) if node else ""


def parse_row(row):
    # An empty value is normal. A missing column can silently clear saved data.
    for field in ("author", "rating", "review", "date_read", "date_started", "date_added"):
        if row.select_one(f"td.field.{field}") is None:
            raise ShelfError("missing shelf column")
    link = row.select_one("td.field.title a[href]")
    title = (link.get("title") or text(link)).strip() if link else ""
    author = text(row.select_one("td.field.author .value"))
    if not title or not author:
        raise ShelfError("missing book title or author")
    stars = row.select_one("td.field.rating .stars")
    rating = float(stars["data-rating"]) if stars else 0
    if not rating.is_integer() or not 0 <= rating <= 5:
        raise ShelfError("invalid book rating")
    review = row.select_one('td.field.review span[id^="freeTextreview"]')
    if not text(review):
        review = row.select_one('td.field.review span[id^="freeTextContainerreview"]')
    if review:
        for br in review.select("br"):
            br.replace_with("\n")
    return {
        "url": urljoin(SHELF_URL, link["href"]),
        "title": title,
        "author": author,
        "rating": int(rating) or None,
        "shelves": [text(s) for s in row.select("td.field.shelves a.shelfLink")],
        "review": (review.get_text().strip() or None) if review else None,
        "dateRead": [s for el in row.select("td.field.date_read .date_read_value") if (s := text(el))],
        "dateStarted": [s for el in row.select("td.field.date_started .date_started_value") if (s := text(el))],
        "dateAdded": text(row.select_one("td.field.date_added span")) or None,
    }


def parse_shelf(html, final_url):
    parts = urlsplit(final_url)
    if (parts.scheme, parts.netloc) != ("https", "www.goodreads.com") or not re.fullmatch(
            r"/review/list/165341751(?:-[\w-]+)?/?", parts.path):
        raise ShelfError("redirected away from the shelf")
    soup = BeautifulSoup(html, "html.parser")
    if soup.select_one('input[type="password" i], #ap_email, form[action*="sign_in"]'):
        raise ShelfError("sign-in required")
    body = soup.select_one("table #booksBody")
    if body is None:
        raise ShelfError("missing shelf table")
    heading = re.search(r"\((\d+) books?\)", text(soup.title))
    rows = body.select("tr")
    if not rows or not heading or len(rows) != int(heading[1]):
        raise ShelfError("incomplete shelf count")
    if soup.select_one('.next_page:not(.disabled), a[rel~="next"]'):
        raise ShelfError("shelf has another page")
    return [parse_row(row) for row in rows]


def normalize(rows, previous):
    by_url = {book["url"]: book for book in previous}
    books = {}
    seen_ids = set()
    for row in rows:
        url = row["url"]
        match = BOOK_URL.fullmatch(url)
        if not match or match[1] in seen_ids:
            raise ShelfError("invalid or duplicate book URL")
        seen_ids.add(match[1])
        exclusive = [EXCLUSIVE[s] for s in row["shelves"] if s in EXCLUSIVE]
        if len(exclusive) != 1 or not all(row["shelves"]):
            raise ShelfError("invalid shelf membership")
        status, = exclusive
        tags = [s for s in row["shelves"] if s not in EXCLUSIVE]
        old = by_url.get(url, {})
        book = old.copy() or {"title": row["title"], "author": row["author"].rstrip(" *"),
                              "url": url, "doubanId": None}
        date = row["dateAdded"]
        book.pop("dateKind", None)
        if status == "read":
            if row["dateRead"]:
                date = "; ".join(row["dateRead"])
            elif date:
                book["dateKind"] = "added"
            else:
                raise ShelfError("missing read and added dates")
        elif status == "reading" and row["dateStarted"]:
            date = row["dateStarted"][0]
        comment = row["review"]
        if old.get("comment") and (not comment or comment.split() == old["comment"].split()):
            comment = old["comment"]
        book.update(status=status, rating=row["rating"], date=date, comment=comment)
        if tags:
            book["tags"] = tags
        else:
            book.pop("tags", None)
        books[url] = book
    if by_url.keys() - books.keys():
        raise ShelfError("previously saved books missing")
    # Preserve stored ordering and append new books in shelf order.
    return [books[url] for url in by_url] + [b for url, b in books.items() if url not in by_url]


def refresh(path=SNAPSHOT, load=fetch):
    original = path.read_bytes()
    previous = json.loads(original)
    rows = parse_shelf(*load())
    updated = normalize(rows, previous)
    if updated != previous:
        with TemporaryDirectory(dir=path.parent) as tmp:
            candidate = Path(tmp) / path.name
            candidate.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if original != path.read_bytes():
                raise ShelfError("snapshot changed during collection")
            candidate.replace(path)
    return updated


if __name__ == "__main__":
    try:
        books = refresh()
    except ShelfError as error:
        raise SystemExit(f"Goodreads snapshot retained ({error}).") from None
    except Exception:
        # Request and cookie-library errors may contain header values or URLs.
        raise SystemExit("Goodreads refresh failed. Previous snapshot retained.") from None
    print("goodreads rows", len(books), dict(Counter(b["status"] for b in books)))
