"""Check local HTML links and unique IDs without making network requests."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "a" and "href" in values:
            self.links.append(values["href"])


def main() -> int:
    parsed = {}
    for path in (ROOT / "docs").rglob("*.html"):
        document = Document()
        document.feed(path.read_text())
        parsed[path.resolve()] = document
    problems, links = [], 0
    for path, document in parsed.items():
        if len(document.ids) != len(set(document.ids)):
            problems.append(str(path.relative_to(ROOT)) + ": duplicate element IDs")
        for href in document.links:
            url = urlsplit(href)
            if url.scheme:
                continue
            links += 1
            target = (path.parent / unquote(url.path)).resolve() if url.path else path
            if not target.is_file():
                problems.append(str(path.relative_to(ROOT)) + ": missing " + href)
            elif (
                url.fragment
                and target in parsed
                and unquote(url.fragment) not in parsed[target].ids
            ):
                problems.append(str(path.relative_to(ROOT)) + ": missing anchor " + href)
    for problem in problems:
        print(problem)
    print(f"Checked {len(parsed)} HTML documents and {links} local links.")
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
