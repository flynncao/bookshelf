import unittest

from refresh import BASE, collect, collect_shelf, merge_book


def subject(number):
    return f"https://book.douban.com/subject/{number}/"


def page(total, numbers, following=None, label="读过"):
    rows = "".join(
        f'<li class="subject-item"><h2><a href="{subject(i)}" title="Book {i}"></a></h2></li>'
        for i in numbers
    )
    pager = (f'<div class="paginator"><span class="next"><a href="?start={following}">Next</a></span></div>'
             if following is not None else "")
    return f'<h1>nalutalo {label}的书 ({total})</h1><ul class="interest-list">{rows}</ul>{pager}'


class HiddenCountTests(unittest.TestCase):
    def test_fused_hidden_book_keeps_its_history(self):
        db = dict(url=subject(16), title="Original", author="Author", status="read", date="2024-01-01",
                  rating=3, cover=None, tags=["old"], comment="Douban note")
        gr = dict(url="https://www.goodreads.com/book/show/99", doubanId="16", title="Edition",
                  author="Author", status="reading", date=None, rating=5, tags=[], comment="Goodreads note")
        pages = {BASE + 'collect': page(17, range(1, 16), 15), BASE + 'collect?start=15': page(17, [17]),
                 BASE + 'do': page(0, [], label="在读"), BASE + 'wish': page(0, [], label="想读")}
        for note in ("Douban note", None):
            with self.subTest(note=note):
                before = merge_book({**db, "comment": note}, gr)
                books = collect([before], [gr], pages.__getitem__)
                self.assertEqual(len(books), 17)
                self.assertEqual(books[0], before)

    def test_visible_move_and_duplicate_are_distinct(self):
        previous = merge_book(dict(url=subject(2), title="Moved", author="Author",
                                   status="read", date=None, rating=4, tags=[]), None)
        pages = {BASE + "collect": page(2, [1]), BASE + "do": page(0, [], label="在读"),
                 BASE + "wish": page(1, [2], label="想读")}
        books = collect([previous], [], pages.__getitem__)
        self.assertEqual([(b["sources"][0]["url"], b["status"]) for b in books],
                         [(subject(1), "read"), (subject(2), "to-read")])
        pages[BASE + "collect"] = page(2, [1, 2])
        with self.assertRaisesRegex(ValueError, "between shelves"):
            collect([previous], [], pages.__getitem__)

    def test_refuses_ambiguous_or_incomplete_shelves(self):
        previous = {subject(i): {} for i in range(1, 18)}
        for name, first, last in (
            ("one counted gap but two known URLs lost", page(17, range(1, 16), 15), page(17, [18])),
            ("two counted gaps", page(18, range(1, 16), 15), page(18, [16])),
            ("missing next link", page(17, range(1, 16)), None),
            ("incorrect offset", page(17, range(1, 16), 14), None),
            ("overfull last page", page(17, range(1, 14), 15), page(17, [14, 15, 16])),
            ("invalid subject URL", page(17, range(1, 16), 15), page(17, ["bad"])),
            ("empty formerly populated shelf", page(0, []), None),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pages = {BASE + "collect": first, BASE + "collect?start=15": last}
                collect_shelf("collect", previous, pages.__getitem__)


if __name__ == "__main__":
    unittest.main()
