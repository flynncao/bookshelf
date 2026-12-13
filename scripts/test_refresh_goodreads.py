import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from refresh_goodreads import SHELF_URL, ShelfError, refresh


ROW = """
<tr>
  <td class="field title"><a href="/book/show/12.Example" title="Example">Title</a></td>
  <td class="field author"><span class="value">Writer *</span></td>
  <td class="field rating"><div class="stars" data-rating="4"></div></td>
  <td class="field shelves"><a class="shelfLink">read</a><a class="shelfLink">fiction</a></td>
  <td class="field review"><span id="freeTextContainerreview1">Short…</span>
    <span id="freeTextreview1">First<br>second</span></td>
  <td class="field date_read"><span class="date_read_value">Dec 1, 2026</span></td>
  <td class="field date_started"><span class="date_started_value">Nov 1, 2026</span></td>
  <td class="field date_added"><span>Oct 1, 2026</span></td>
</tr>"""


def page(rows=ROW, count=1):
    return f'<title>My books ({count} books)</title><table><tbody id="booksBody">{rows}</tbody></table>'


class GoodreadsRefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "goodreads.json"
        self.old = {"url": "https://www.goodreads.com/book/show/12.Example",
                    "author": "Stored author", "title": "Stored title", "doubanId": "34",
                    "status": "read", "date": "Dec 1, 2026", "rating": 4,
                    "tags": ["fiction"], "comment": "First\n\nsecond"}
        self.original = json.dumps([self.old]).encode()
        self.path.write_bytes(self.original)

    def collect(self, html, url=SHELF_URL):
        return refresh(self.path, lambda: (html, url))

    def test_unchanged_capture_preserves_file(self):
        self.assertEqual(self.collect(page()), [self.old])
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_updates_and_appends_in_stable_order(self):
        new = ROW.replace("12.Example", "56.New").replace(">read<", ">currently-reading<")
        old = ROW.replace("Dec 1, 2026", "").replace('class="stars" data-rating="4"', 'class="stars" data-rating="0"')
        records = self.collect(page(new + old, 2))
        self.assertEqual(records, json.loads(self.path.read_bytes()))
        self.assertEqual(records[0], {**self.old, "date": "Oct 1, 2026", "dateKind": "added", "rating": None})
        self.assertEqual(records[1], {
            "url": "https://www.goodreads.com/book/show/56.New", "title": "Example", "author": "Writer",
            "rating": 4, "tags": ["fiction"], "status": "reading", "date": "Nov 1, 2026",
            "comment": "First\nsecond", "doubanId": None,
        })

    def test_rejects_sign_in_or_incomplete_capture_without_writing(self):
        for label, html, url in (
            ("password", page() + '<form><input type="password"></form>', SHELF_URL),
            ("sign-in URL", page(), "https://www.goodreads.com/user/sign_in"),
            ("missing table", "<title>My books (1 book)</title>", SHELF_URL),
            ("count", page(count=2), SHELF_URL),
            ("next page", page() + '<a class="next_page" href="?page=2">next</a>', SHELF_URL),
            ("duplicate", page(ROW * 2, 2), SHELF_URL),
            ("invalid URL", page(ROW.replace("/book/show/12.Example", "https://example.org/")), SHELF_URL),
            ("lost book", page(ROW.replace("12.Example", "56.New")), SHELF_URL),
            ("two exclusive shelves", page(ROW.replace(">fiction<", ">to-read<")), SHELF_URL),
            ("no exclusive shelf", page(ROW.replace(">read<", ">history<")), SHELF_URL),
            ("missing column", page(ROW.replace("field rating", "field unknown")), SHELF_URL),
        ):
            with self.subTest(label=label):
                with self.assertRaises(ShelfError):
                    self.collect(html, url)
                self.assertEqual(self.path.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
