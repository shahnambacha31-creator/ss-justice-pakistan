#!/usr/bin/env python3
"""Build, test, and browse the exact official 21 November 2025 Constitution edition."""
import argparse
from contextlib import closing
import hashlib
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from urllib.parse import parse_qs, urlsplit

SOURCE = "https://www.pakp.gov.pk/wp-content/uploads/2024/07/CoP27thA.pdf"
EDITION = "21 November 2025, through the Twenty-Seventh Amendment"
PUBLISHER = "Pakistan Ministry of Law and Justice"
PDF_HOST = "Provincial Assembly of Khyber Pakhtunkhwa"
DOCUMENT = "The Constitution of the Islamic Republic of Pakistan"
DIGEST = "1a6740ea1af759b4baa5ddf50ef9a242475876eaa5e996f765dff8f0ecd170f1"
NOTICE = "Research only. This is a dated edition, not a check of current law or legal advice. Verify text in the official PDF."
CONTENTS = re.compile(r"^\s*(\d{1,3}[A-Z]*)\.\s+(\S.*?)\s*$")
ARTICLE = re.compile(r"^\s*(?:(?:\d{1,2}\s*)?\[\s*)*(\d{1,3}[A-Z]*)\.(?=\s|$|[—–\d])")
PRINT_HEADER = re.compile(r"^\s*(?:\d+\s+)?CONSTITUTION OF PAKISTAN(?:\d+)?(?:\s+\d+)?\s*$")
FOOT_RULE = re.compile(r"^\s*[-–—_]{20,}\s*$")
BODY_SKIP = re.compile(r"^\s*(?:CHAPTER\s+\d|PART\s+[IVX]+|[—–_* ]{3,}|\d{1,2})\s*")
EXACT = re.compile(r"(?:article\s+|art\.?\s*)?(\d{1,3})[\s-]*([a-z]{0,3})", re.I)


def _extract(pdf, first, last, *flags):
    command = ["pdftotext", "-layout", "-enc", "UTF-8", "-f", str(first),
               "-l", str(last), *flags, str(pdf.resolve()), "-"]
    output = subprocess.run(command, capture_output=True, check=True, timeout=30)
    pages = output.stdout.decode("utf-8").split("\f")
    if pages[-1] != "" or len(pages) != last - first + 2:
        raise ValueError("Unexpected PDF page layout")
    return enumerate(pages[:-1], first)


def _flat(lines):
    return re.sub(r"\s+", " ", re.sub(r"(?<=\w)-\n(?=[a-z])", "", "\n".join(lines))).strip()


def articles_from_pdf(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("PDF differs from the reviewed official edition; refusing to index")
    toc = {}
    for page, data in _extract(pdf, 7, 21):
        current = None
        for line in data.splitlines():
            match = CONTENTS.match(line)
            if match:
                current, title = match.groups()
                if current in toc:
                    raise ValueError("Duplicate article in the table of contents")
                toc[current] = (page, [title])
            elif (current and line.startswith(" " * 8) and line.strip() and
                  not re.match(r"^(?:CHAPTER|PART|ANNEX|SCHEDULES)\b|\(|[-–—_]", line.strip())):
                toc[current][1].append(line.strip())
            else:
                current = None
    if len(toc) != 329 or _flat(toc["270C"][1]) != "[Omitted.]":
        raise ValueError("Table of contents did not match the reviewed edition")
    rows = {}
    current = None
    for page, data in _extract(pdf, 27, 207, "-x", "151", "-W", "311", "-H", "792"):
        for line in data.splitlines():
            if FOOT_RULE.fullmatch(line):
                break
            if not line.strip() or PRINT_HEADER.fullmatch(line):
                continue
            match = ARTICLE.match(line)
            if match:
                current = match[1]
                if current in rows or current not in toc:
                    raise ValueError(f"Unexpected article marker {current} on PDF page {page}")
                rows[current] = [page, page, []]
                line = line[match.end():]
            elif BODY_SKIP.match(line) and (
                    re.fullmatch(r"[\s—–_*\d]+", line) or
                    re.match(r"^\s*(CHAPTER\s+\d|PART\s+[IVX]+\b)", line)):
                continue
            if current and line.strip():
                rows[current][1] = page
                rows[current][2].append(line.strip())
    expected = [number for number in toc if number != "270C"]
    if list(rows) != expected:
        raise ValueError(f"Body article sequence mismatch; missing: {sorted(set(expected) - rows.keys())}")
    for number, (toc_page, title_lines) in toc.items():
        title = _flat(title_lines)
        if number == "270C":
            yield number, title, "", toc_page, toc_page, "omitted (contents entry)"
        else:
            first, last, body_lines = rows[number]
            body = _flat(body_lines)
            # Publisher markers stay in the extraction; the official page controls the wording.
            status = ("omitted" if re.match(r"^\[Omitted\b", title, re.I) else
                      "repealed" if re.match(r"^\[Repealed\b", title, re.I) else "text")
            yield number, title, body, first, last, status


def init_db(db, rows):
    with db:
        db.executescript("""
            CREATE TABLE publication (source TEXT NOT NULL, edition TEXT NOT NULL, pdf_sha256 TEXT NOT NULL);
            CREATE TABLE article (
                id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL, body TEXT NOT NULL,
                first_page INTEGER NOT NULL, last_page INTEGER NOT NULL, status TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE article_fts USING fts5(
                title, body, content='article', content_rowid='id', tokenize='porter unicode61'
            );
        """)
        db.execute("INSERT INTO publication VALUES (?, ?, ?)", (SOURCE, EDITION, DIGEST))
        db.executemany("""INSERT INTO article(number,title,body,first_page,last_page,status)
                          VALUES (?,?,?,?,?,?)""", rows)
        db.execute("INSERT INTO article_fts(article_fts) VALUES ('rebuild')")
        db.execute("PRAGMA user_version=2")


def build(pdf, output):
    rows = list(articles_from_pdf(pdf))
    if str(output) == ":memory:":
        with closing(sqlite3.connect(":memory:")) as db:
            init_db(db, rows)
            smoke_test(db)
        return len(rows)
    import tempfile
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".sqlite3", delete=False) as handle:
        staged = Path(handle.name)
    try:
        with closing(sqlite3.connect(staged)) as db:
            init_db(db, rows)
            smoke_test(db)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)
    return len(rows)


def search(db, query, limit=10):
    if not (1 <= limit <= 50):
        raise ValueError("Limit must be from 1 to 50")
    query = query.strip()
    if len(query) > 160:
        raise ValueError("Use a query of no more than 160 characters")
    if not query:
        return []
    exact = EXACT.fullmatch(query)
    if exact:
        number = (exact[1] + exact[2]).upper()
        cursor = db.execute("""SELECT number,title,body,first_page,last_page,status
                               FROM article WHERE number=? LIMIT 1""", (number,))
    else:
        terms = re.findall(r"[^\W_]+", query, re.UNICODE)
        if not terms:
            return []
        words = " AND ".join('"' + word + '"' for word in terms[:12])
        cursor = db.execute("""
            SELECT a.number,a.title,a.body,a.first_page,a.last_page,a.status
            FROM article_fts JOIN article a ON a.id=article_fts.rowid
            WHERE article_fts MATCH ? ORDER BY bm25(article_fts, 7.0, 1.0), a.id LIMIT ?
        """, (words, limit))
    return [
        dict(number=n, title=t, excerpt=b[:900], first_pdf_page=f, last_pdf_page=l,
             status=s, source=f"{SOURCE}#page={f}", edition=EDITION)
        for n, t, b, f, l, s in cursor
    ]


def smoke_test(db):
    def expect(value, message):
        if not value:
            raise ValueError(f"Search self-test failed: {message}")
    expect(db.execute("SELECT count(*) FROM article").fetchone()[0] == 329, "article count")
    for term, number, body, page in (
        ("Article 1", "1", "Federal Republic", 27),
        ("article 9-a", "9A", "sustainable environment", 30),
        ("art. 10A", "10A", "due process", 32),
        ("Article 25A", "25A", "sixteen years", None),
        ("Article 280", "280", "Proclamation of Emergency", None),
    ):
        found = search(db, term)
        expect(len(found) == 1 and found[0]["number"] == number, f"exact lookup: {term}")
        expect(body.casefold() in found[0]["excerpt"].casefold(), f"body: {number}")
        if page is not None:
            expect(found[0]["source"] == f"{SOURCE}#page={page}", f"source: {number}")
    expect(search(db, "270C")[0]["status"] == "omitted (contents entry)", "contents-only omission")
    expect(search(db, "184")[0]["status"] == "omitted", "omitted article")
    expect(search(db, "212B")[0]["status"] == "repealed", "repealed article")
    expect(search(db, "264")[0]["status"] == "text", "operative repeal provision")
    for phrase, number in (("fair trial", "10A"), ("right to education", "25A"),
                           ("freedom of speech", "19")):
        expect(search(db, phrase)[0]["number"] == number, f"keyword ranking: {phrase}")
    expect(not search(db, '!"()') and not search(db, "9999nonesuch"), "empty results")
    expect(not search(db, "Article 999"), "missing exact article")


def static_export(db):
    """Validate the known edition before exporting a standalone UTF-8 JSON document."""
    smoke_test(db)
    if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise ValueError("Search index failed SQLite integrity check")
    if db.execute("SELECT source,edition,pdf_sha256 FROM publication").fetchall() != [(SOURCE, EDITION, DIGEST)]:
        raise ValueError("Search index lacks the reviewed edition's publication metadata")
    output = []
    seen = set()
    for number, title, body, first, last, status in db.execute(
            "SELECT number,title,body,first_page,last_page,status FROM article ORDER BY id"):
        if (not re.fullmatch(r"[1-9]\d{0,2}[A-Z]{0,3}", number) or number in seen
                or not title.strip() or "\ufffd" in title + body):
            raise ValueError(f"Malformed article metadata or extraction for {number}")
        seen.add(number)
        if number == "270C":
            if body or status != "omitted (contents entry)" or not (7 <= first == last <= 21):
                raise ValueError("Malformed contents-only citation for 270C")
        elif not (27 <= first <= last <= 207) or not body.strip():
            raise ValueError(f"Missing article body or invalid physical PDF pages for {number}")
        if ((status in {"omitted", "omitted (contents entry)"}) != bool(re.match(r"^\[Omitted\b", title, re.I))
                or (status == "repealed") != bool(re.match(r"^\[Repealed\b", title, re.I))):
            raise ValueError(f"Historical article status mismatch for {number}")
        output.append({"id": number, "title": title, "text": body, "pdf_page_start": first,
                       "pdf_page_end": last, "citation_url": f"{SOURCE}#page={first}", "status": status})
    if len(output) != 329 or len({row["citation_url"] for row in output}) < 140:
        raise ValueError("Unexpected citation coverage in export")
    return {
        "schema_version": 1, "jurisdiction": "PK", "language": "en",
        "document_title": DOCUMENT, "edition": EDITION, "edition_date": "2025-11-21",
        "amendment_through": 27, "notice": NOTICE,
        "source": {"url": SOURCE, "sha256": DIGEST, "publisher": PUBLISHER, "host": PDF_HOST,
                   "pdf_page_count": 252, "page_basis": "1-based physical PDF page"},
        "articles": output,
    }


def connect_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def serve(path, port):
    with closing(connect_readonly(path)) as db:
        smoke_test(db)

    class SearchPage(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            query = parse_qs(url.query).get("q", [""])[0]
            esc = html.escape
            try:
                with closing(connect_readonly(path)) as db:
                    results = search(db, query)
                cards = []
                for row in results:
                    pages = str(row["first_pdf_page"])
                    if row["last_pdf_page"] != row["first_pdf_page"]:
                        pages += f'–{row["last_pdf_page"]}'
                    excerpt = esc(row["excerpt"])
                    label = "" if row["status"] == "text" else f'<p><strong>Edition status: {esc(row["status"])}</strong></p>'
                    cards.append(
                        f'<article><h2>Article {esc(row["number"])} · {esc(row["title"])}</h2>'
                        f'{label}<p>{excerpt}</p><a href="{esc(row["source"])}">Official PDF · pages {pages}</a></article>'
                    )
                body = "".join(cards) or ("<p>No matches found.</p>" if query else "")
                status = 200
            except ValueError as error:
                body = f"<p>{esc(str(error))}</p>"
                status = 400
            page = ("""<!doctype html><html lang="en"><meta charset="utf-8">
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <title>SS Justice · Pakistan Constitution Search</title>
                <style>body{font:1rem system-ui;max-width:52rem;margin:auto;padding:1.2rem;color:#152435}
                article{border-top:1px solid #c5ced9;padding-bottom:1rem}input,button{font:inherit;padding:.5rem}
                form{display:flex;flex-wrap:wrap;gap:.4rem}label{flex-basis:100%}input{max-width:100%;min-width:12rem}
                a{color:#174887}</style><main><h1>Pakistan Constitution Search</h1>"""
                f"<p>{esc(EDITION)}. {esc(NOTICE)}</p>"
                f'<form><label for="q">Article number or English keywords</label>'
                f'<input id="q" name="q" maxlength="160" value="{esc(query[:160])}" required>'
                f'<button>Search</button></form><div>{body}</div></main></html>').encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *_):
            pass  # Search queries may be personal; do not log them.

    with ThreadingHTTPServer(("127.0.0.1", port), SearchPage) as server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build")
    make.add_argument("pdf", type=Path)
    make.add_argument("db", type=Path)
    query = commands.add_parser("search")
    query.add_argument("db", type=Path)
    query.add_argument("query")
    query.add_argument("--limit", type=int, default=10)
    check = commands.add_parser("check")
    check.add_argument("db", type=Path)
    export = commands.add_parser("export")
    export.add_argument("db", type=Path)
    browser = commands.add_parser("serve")
    browser.add_argument("db", type=Path)
    browser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        if args.command == "build":
            print(f"Built and tested {build(args.pdf, args.db)} articles and contents entries.")
        elif args.command == "serve":
            serve(args.db, args.port)
        else:
            with closing(connect_readonly(args.db)) as db:
                if args.command == "check":
                    smoke_test(db)
                    print("Constitution search checks passed.")
                elif args.command == "export":
                    import sys
                    payload = json.dumps(static_export(db), ensure_ascii=False, separators=(",", ":"))
                    sys.stdout.buffer.write(payload.encode("utf-8") + b"\n")
                else:
                    print(json.dumps({"notice": NOTICE, "results": search(db, args.query, args.limit)},
                                     ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
