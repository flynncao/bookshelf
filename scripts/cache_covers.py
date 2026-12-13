"""Cache public catalog thumbnails for display on the static site."""
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

ROOT = Path(__file__).resolve().parents[1]
COVERS = ROOT / "public/covers"


def main():
    COVERS.mkdir(exist_ok=True, parents=True)
    catalog = json.loads((ROOT / "data/catalog.json").read_text())
    missed = 0
    for book in catalog["books"]:
        url = book["cover"]
        if not url:
            continue
        parsed = urlsplit(url)
        if not re.fullmatch(r"https://img\d+\.doubanio\.com/view/subject/s/public/s\d+\.jpg", url):
            raise ValueError("Unexpected Douban cover URL")
        path = COVERS / Path(parsed.path).name
        if path.exists():
            continue
        try:
            response = requests.get(url, timeout=15, allow_redirects=False,
                                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://book.douban.com/"})
            response.raise_for_status()
            end = response.content.rfind(b"\xff\xd9")
            if not response.content.startswith(b"\xff\xd8\xff") or end < 3:
                raise ValueError("Invalid JPEG")
            temp = path.with_suffix(".tmp")
            temp.write_bytes(response.content[:end + 2])
            temp.replace(path)
        except (requests.RequestException, ValueError):
            missed += 1
        time.sleep(0.2)
    print(f"{len(list(COVERS.glob('*.jpg')))} covers cached, {missed} unavailable.")
    if missed:
        raise SystemExit("Could not cache every referenced Douban cover.")


if __name__ == "__main__":
    main()
